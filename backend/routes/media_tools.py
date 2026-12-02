import os
import re
import uuid
from datetime import datetime
from flask import Blueprint, jsonify, request, send_from_directory

from backend.database import TEMP_DIR, get_connection
from backend.services.ffmpeg_service import (
    MediaCancelledError,
    cancel_media_job,
    get_ffmpeg_path,
    process_media,
)
from backend.services.file_utils import get_unique_path

media_tools_bp = Blueprint("media_tools", __name__, url_prefix="/api/media-tools")

AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".wmv", ".m4v"}
ALLOWED_EXTS = AUDIO_EXTS | VIDEO_EXTS


def sanitize_filename(name: str, fallback: str = "midia") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", (name or "")).strip()
    return cleaned or fallback


@media_tools_bp.route("/status", methods=["GET"])
def route_status():
    path = get_ffmpeg_path()
    return jsonify({"available": bool(path), "path": path})


@media_tools_bp.route("/upload", methods=["POST"])
def route_upload():
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "Nenhum arquivo enviado."}), 400

    base_name, ext = os.path.splitext(file.filename)
    ext = ext.lower()
    if ext not in ALLOWED_EXTS:
        return jsonify({"error": f"Formato '{ext}' não suportado."}), 400

    job_id = f"media_{uuid.uuid4().hex[:8]}"
    job_dir = os.path.join(TEMP_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    saved_name = f"source{ext}"
    source_path = os.path.join(job_dir, saved_name)
    file.save(source_path)

    return jsonify({
        "job_id": job_id,
        "original_name": file.filename,
        "suggested_name": sanitize_filename(base_name),
        "source_ext": ext,
        "is_audio": ext in AUDIO_EXTS,
        "media_url": f"/api/media-tools/preview/{job_id}/{saved_name}",
    })


@media_tools_bp.route("/preview/<job_id>/<filename>", methods=["GET"])
def route_preview(job_id, filename):
    job_dir = os.path.join(TEMP_DIR, job_id)
    return send_from_directory(job_dir, filename)


@media_tools_bp.route("/cancel/<job_id>", methods=["POST"])
def route_cancel(job_id):
    stopped = cancel_media_job(job_id)
    return jsonify({"status": "cancelled" if stopped else "not_running"})


@media_tools_bp.route("/process", methods=["POST"])
def route_process():
    data = request.get_json(silent=True) or {}
    job_id = data.get("job_id")
    source_ext = data.get("source_ext", "")
    original_name = data.get("original_name", "midia")
    action = data.get("action", "mp4_hd")
    start_time = (data.get("start_time") or "").strip()
    end_time = (data.get("end_time") or "").strip()
    output_name = sanitize_filename(data.get("output_name", ""), "midia_convertida")
    output_folder = (data.get("output_folder") or "").strip()

    if not output_folder or not os.path.isdir(output_folder):
        return jsonify({"error": "Selecione uma pasta de destino válida."}), 400

    job_dir = os.path.join(TEMP_DIR, job_id or "")
    source_path = os.path.join(job_dir, f"source{source_ext}")
    if not os.path.exists(source_path):
        return jsonify({"error": "Arquivo expirado. Envie novamente."}), 404

    ext_map = {
        "mp4_hd": ".mp4",
        "mp3": ".mp3",
        "wav": ".wav",
        "trim_fast": source_ext,
    }
    target_ext = ext_map.get(action, ".mp4")
    if not output_name.lower().endswith(target_ext):
        output_name += target_ext

    output_path = get_unique_path(output_folder, output_name)
    final_name = os.path.basename(output_path)

    try:
        process_media(
            source_path,
            output_path,
            action=action,
            start_time=start_time,
            end_time=end_time,
            job_id=job_id or "",
        )

        now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
        conn = get_connection()
        conn.execute(
            """
            INSERT INTO history (tool, action, source_name, output_name, output_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("media_tools", f"Mídia ({action})", original_name, final_name, output_path, now_str),
        )
        conn.commit()
        conn.close()

        return jsonify({"status": "ok", "output_path": output_path})
    except MediaCancelledError:
        return jsonify({"status": "cancelled", "error": "Processamento cancelado pelo usuário."}), 499
    except Exception as exc:
        return jsonify({"error": f"Erro ao processar mídia: {exc}"}), 500