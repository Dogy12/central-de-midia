import os
import re
import shutil
import threading
import uuid
from datetime import datetime
from flask import Blueprint, jsonify, request

from backend.database import TEMP_DIR, get_connection
from backend.services.demucs_service import (
    StemCancelledError,
    cancel_stem_job,
    get_audio_export_spec,
    get_demucs_status,
    install_or_update_demucs,
    mix_stems,
    separate_audio_stems,
)
from backend.services.ffmpeg_service import get_ffmpeg_path
from backend.services.file_utils import get_unique_path

stems_bp = Blueprint("stems", __name__, url_prefix="/api/stems")

ALLOWED_EXTS = {
    ".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac",
    ".mp4", ".mov", ".mkv", ".avi", ".webm",
}

STEM_JOBS: dict[str, dict] = {}
INSTALL_STATE: dict = {"status": "idle", "message": "", "version": None}


def sanitize_name(name: str, fallback: str = "faixas_separadas") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", (name or "")).strip()
    return cleaned or fallback


@stems_bp.route("/status", methods=["GET"])
def route_status():
    st = get_demucs_status()
    return jsonify({
        **st,
        "ffmpeg_available": bool(get_ffmpeg_path()),
        "install_status": INSTALL_STATE["status"],
    })


@stems_bp.route("/install", methods=["POST"])
def route_install():
    if INSTALL_STATE["status"] == "running":
        return jsonify({"status": "running", "message": INSTALL_STATE["message"]})

    INSTALL_STATE.update({
        "status": "running",
        "message": "Baixando e instalando Demucs + PyTorch... Isso pode levar alguns minutos na primeira vez.",
    })

    def worker():
        try:
            result = install_or_update_demucs()
            INSTALL_STATE.update({
                "status": "done",
                "message": result["message"],
                "version": result["version"],
            })
        except Exception as exc:
            INSTALL_STATE.update({
                "status": "error",
                "message": f"Erro ao instalar/atualizar: {exc}",
            })

    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"status": "running", "message": INSTALL_STATE["message"]})


@stems_bp.route("/install-status", methods=["GET"])
def route_install_status():
    return jsonify(INSTALL_STATE)


@stems_bp.route("/upload", methods=["POST"])
def route_upload():
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "Nenhum arquivo enviado."}), 400

    base_name, ext = os.path.splitext(file.filename)
    ext = ext.lower()
    if ext not in ALLOWED_EXTS:
        return jsonify({"error": f"Formato '{ext}' não suportado."}), 400

    job_id = f"stem_{uuid.uuid4().hex[:8]}"
    job_dir = os.path.join(TEMP_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    source_path = os.path.join(job_dir, f"source{ext}")
    file.save(source_path)

    return jsonify({
        "job_id": job_id,
        "original_name": file.filename,
        "suggested_name": sanitize_name(base_name),
        "source_ext": ext,
    })


@stems_bp.route("/separate", methods=["POST"])
def route_separate():
    data = request.get_json(silent=True) or {}
    job_id = (data.get("job_id") or "").strip()
    source_ext = (data.get("source_ext") or "").lower()
    original_name = (data.get("original_name") or "musica").strip()
    subfolder_name = sanitize_name(data.get("subfolder_name", ""), "faixas_separadas")
    output_folder = (data.get("output_folder") or "").strip()
    output_format = (data.get("output_format") or "mp3_vbr").lower()
    model_name = (data.get("model") or "htdemucs_6s").strip()
    quality = (data.get("quality") or "standard").strip()

    if not output_folder or not os.path.isdir(output_folder):
        return jsonify({"error": "Selecione uma pasta de destino válida."}), 400

    job_dir = os.path.join(TEMP_DIR, job_id)
    source_path = os.path.join(job_dir, f"source{source_ext}")
    if not os.path.exists(source_path):
        return jsonify({"error": "Arquivo temporário expirado. Envie novamente."}), 404

    stems_count = 4 if model_name == "htdemucs_ft" else 6
    STEM_JOBS[job_id] = {
        "status": "processing",
        "percent": 2,
        "message": f"Iniciando separação em {stems_count} faixas...",
        "output_path": "",
        "silent_files": [],
    }

    def worker():
        def on_progress(status, percent, message):
            STEM_JOBS[job_id].update({
                "status": status,
                "percent": percent,
                "message": message,
            })

        try:
            result = separate_audio_stems(
                input_path=source_path,
                job_dir=job_dir,
                output_folder=output_folder,
                subfolder_name=subfolder_name,
                model_name=model_name,
                quality=quality,
                output_format=output_format,
                job_id=job_id,
                progress_callback=on_progress,
            )

            target_dir = result["output_dir"]
            total_stems = result["total_stems"]
            silent_files = result["silent_files"]

            now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
            _, _, fmt_label = get_audio_export_spec(output_format)
            q_label = "Alta" if quality == "high" else "Padrão"
            action = f"{total_stems} Faixas • {q_label} ({fmt_label})"
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO history (tool, action, source_name, output_name, output_path, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("stems", action, original_name, os.path.basename(target_dir), target_dir, now_str),
            )
            conn.commit()
            conn.close()

            STEM_JOBS[job_id].update({
                "status": "done",
                "percent": 100,
                "message": f"Pronto! {total_stems} faixas salvas em: {target_dir}",
                "output_path": target_dir,
                "silent_files": silent_files,
            })
        except StemCancelledError:
            STEM_JOBS[job_id].update({
                "status": "cancelled",
                "message": "Separação cancelada pelo usuário.",
            })
        except Exception as exc:
            STEM_JOBS[job_id].update({
                "status": "error",
                "message": f"Erro ao separar faixas: {exc}",
            })
        finally:
            shutil.rmtree(job_dir, ignore_errors=True)

    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"job_id": job_id})


@stems_bp.route("/progress/<job_id>", methods=["GET"])
def route_progress(job_id):
    job = STEM_JOBS.get(job_id)
    if not job:
        return jsonify({"error": "Processo não encontrado."}), 404
    return jsonify(job)


@stems_bp.route("/cancel/<job_id>", methods=["POST"])
def route_cancel(job_id):
    stopped = cancel_stem_job(job_id)
    return jsonify({"status": "cancelling" if stopped else "not_running"})


@stems_bp.route("/delete-files", methods=["POST"])
def route_delete_files():
    """Apaga apenas os arquivos quase mudos confirmados pelo usuário dentro da pasta gerada."""
    data = request.get_json(silent=True) or {}
    output_dir = os.path.abspath((data.get("output_dir") or "").strip())
    files = data.get("files") or []

    if not output_dir or not os.path.isdir(output_dir):
        return jsonify({"error": "Pasta não encontrada."}), 400

    deleted = []
    for raw_path in files:
        abs_path = os.path.abspath(str(raw_path))
        ext = os.path.splitext(abs_path)[1].lower()
        if os.path.dirname(abs_path) == output_dir and ext in (".mp3", ".wav") and os.path.isfile(abs_path):
            try:
                os.remove(abs_path)
                deleted.append(os.path.basename(abs_path))
            except Exception:
                pass

    return jsonify({"status": "ok", "deleted": deleted})


@stems_bp.route("/list-folder", methods=["POST"])
def route_list_folder():
    """Lista os arquivos de áudio (.mp3/.wav) dentro de uma pasta de faixas separadas."""
    data = request.get_json(silent=True) or {}
    folder = (data.get("folder") or "").strip()

    if not folder or not os.path.isdir(folder):
        return jsonify({"error": "Pasta não encontrada no disco."}), 404

    files = sorted(
        f for f in os.listdir(folder)
        if os.path.isfile(os.path.join(folder, f))
        and os.path.splitext(f)[1].lower() in (".mp3", ".wav")
    )
    return jsonify({
        "folder": folder,
        "folder_name": os.path.basename(folder),
        "files": files,
    })


@stems_bp.route("/mix", methods=["POST"])
def route_mix():
    """Junta as faixas selecionadas em um único áudio dentro da mesma pasta."""
    data = request.get_json(silent=True) or {}
    folder = (data.get("folder") or "").strip()
    files = data.get("files") or []
    output_name = sanitize_name(data.get("output_name", ""), "Mix_Personalizado")
    output_format = (data.get("output_format") or "mp3_vbr").lower()

    if not folder or not os.path.isdir(folder):
        return jsonify({"error": "Pasta das faixas não encontrada."}), 404
    if len(files) < 2:
        return jsonify({"error": "Marque pelo menos 2 faixas para combinar."}), 400

    ext_name, _, fmt_label = get_audio_export_spec(output_format)
    ext = f".{ext_name}"
    if not output_name.lower().endswith(ext):
        output_name += ext

    output_path = get_unique_path(folder, output_name)
    final_name = os.path.basename(output_path)

    try:
        mix_stems(folder, files, output_path, output_format=output_format)

        now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
        conn = get_connection()
        conn.execute(
            """
            INSERT INTO history (tool, action, source_name, output_name, output_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "stems",
                f"Mix {len(files)} faixas ({fmt_label})",
                os.path.basename(folder),
                final_name,
                output_path,
                now_str,
            ),
        )
        conn.commit()
        conn.close()

        return jsonify({"status": "ok", "output_path": output_path, "output_name": final_name})
    except Exception as exc:
        return jsonify({"error": f"Erro ao combinar faixas: {exc}"}), 500