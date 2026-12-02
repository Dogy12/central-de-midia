import os
import re
import shutil
import threading
import uuid
from datetime import datetime
from flask import Blueprint, jsonify, request, send_file

from backend.database import TEMP_DIR, get_connection
from backend.services.file_utils import get_unique_path
from backend.services.karaoke_ai_service import (
    KaraokeAlignCancelledError,
    align_lyrics_with_ai,
    cancel_karaoke_align,
    get_karaoke_ai_status,
    install_or_update_karaoke_ai,
)
from backend.services.karaoke_service import (
    IMAGE_EXTS,
    VIDEO_EXTS,
    KaraokeCancelledError,
    cancel_karaoke_job,
    render_karaoke_video,
)

karaoke_bp = Blueprint("karaoke", __name__, url_prefix="/api/karaoke")

AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}
BG_EXTS = IMAGE_EXTS | VIDEO_EXTS

KARAOKE_JOBS: dict[str, dict] = {}
AI_INSTALL_STATE: dict = {"status": "idle", "message": "", "version": None}
AI_ALIGN_JOBS: dict[str, dict] = {}


def _sanitize_name(name: str, fallback: str = "Video_Karaoke") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", (name or "")).strip()
    return cleaned or fallback


def _find_job_file(job_dir: str, prefix: str) -> str | None:
    if not os.path.isdir(job_dir):
        return None
    for fname in os.listdir(job_dir):
        if fname.startswith(prefix + "."):
            return os.path.join(job_dir, fname)
    return None


def _fmt_lrc_ts(sec: float) -> str:
    sec = max(0.0, float(sec))
    m = int(sec // 60)
    s = sec % 60
    return f"{m:02d}:{s:05.2f}"


@karaoke_bp.route("/upload", methods=["POST"])
def route_upload():
    file = request.files.get("file")
    kind = (request.form.get("kind") or "").strip().lower()
    job_id = (request.form.get("job_id") or "").strip()

    if not file or not file.filename:
        return jsonify({"error": "Nenhum arquivo enviado."}), 400
    if kind not in ("playback", "vocal", "bg"):
        return jsonify({"error": "Tipo de arquivo inválido."}), 400

    base_name, ext = os.path.splitext(file.filename)
    ext = ext.lower()

    if kind in ("playback", "vocal") and ext not in AUDIO_EXTS:
        return jsonify({"error": f"Formato de áudio '{ext}' não suportado."}), 400
    if kind == "bg" and ext not in BG_EXTS:
        return jsonify({"error": f"Formato de fundo '{ext}' não suportado."}), 400

    if not job_id or not re.match(r"^kar_[a-f0-9]{8}$", job_id):
        job_id = f"kar_{uuid.uuid4().hex[:8]}"

    job_dir = os.path.join(TEMP_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    old = _find_job_file(job_dir, kind)
    if old and os.path.isfile(old):
        try:
            os.remove(old)
        except Exception:
            pass

    dest_path = os.path.join(job_dir, f"{kind}{ext}")
    file.save(dest_path)

    return jsonify({
        "job_id": job_id,
        "kind": kind,
        "original_name": file.filename,
        "suggested_name": _sanitize_name(base_name),
        "is_video": ext in VIDEO_EXTS,
        "media_url": f"/api/karaoke/media/{job_id}/{kind}?t={uuid.uuid4().hex[:6]}",
    })


@karaoke_bp.route("/media/<job_id>/<kind>", methods=["GET"])
def route_media(job_id, kind):
    if not re.match(r"^kar_[a-f0-9]{8}$", job_id) or kind not in ("playback", "vocal", "bg"):
        return jsonify({"error": "Recurso inválido."}), 400
    job_dir = os.path.join(TEMP_DIR, job_id)
    path = _find_job_file(job_dir, kind)
    if not path:
        return jsonify({"error": "Arquivo não encontrado."}), 404
    return send_file(path, conditional=True)


@karaoke_bp.route("/export", methods=["POST"])
def route_export():
    data = request.get_json(silent=True) or {}
    job_id = (data.get("job_id") or "").strip()
    output_folder = (data.get("output_folder") or "").strip()
    output_name = _sanitize_name(data.get("output_name", ""), "Video_Karaoke")
    source_name = (data.get("source_name") or output_name).strip()
    resolution = (data.get("resolution") or "720p").strip()
    overlay_opacity = float(data.get("overlay_opacity", 0.45))
    font_size = int(data.get("font_size", 48))
    text_color = (data.get("text_color") or "#ffffff").strip()
    pos_y = float(data.get("pos_y", 50))
    karaoke_effect = bool(data.get("karaoke_effect", True))
    highlight_color = (data.get("highlight_color") or "#ffd54f").strip()
    lines = data.get("lines") or []

    if not re.match(r"^kar_[a-f0-9]{8}$", job_id):
        return jsonify({"error": "Carregue o áudio de playback primeiro."}), 400
    if not output_folder or not os.path.isdir(output_folder):
        return jsonify({"error": "Selecione uma pasta de destino válida."}), 400
    if not lines:
        return jsonify({"error": "Adicione e marque pelo menos uma linha da letra."}), 400

    job_dir = os.path.join(TEMP_DIR, job_id)
    playback_path = _find_job_file(job_dir, "playback")
    if not playback_path:
        return jsonify({"error": "Áudio de playback não encontrado. Envie novamente."}), 404

    bg_path = _find_job_file(job_dir, "bg")

    if not output_name.lower().endswith(".mp4"):
        output_name += ".mp4"
    output_path = get_unique_path(output_folder, output_name)
    final_name = os.path.basename(output_path)

    KARAOKE_JOBS[job_id] = {
        "status": "processing",
        "percent": 2,
        "message": "Iniciando renderização do vídeo karaokê...",
        "output_path": "",
    }

    def worker():
        def on_progress(status, percent, message):
            KARAOKE_JOBS[job_id].update({
                "status": status,
                "percent": percent,
                "message": message,
            })

        try:
            render_karaoke_video(
                playback_path=playback_path,
                bg_path=bg_path,
                lines=lines,
                job_dir=job_dir,
                output_path=output_path,
                resolution=resolution,
                overlay_opacity=overlay_opacity,
                font_size=font_size,
                text_color=text_color,
                pos_y=pos_y,
                karaoke_effect=karaoke_effect,
                highlight_color=highlight_color,
                job_id=job_id,
                progress_callback=on_progress,
            )

            now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO history (tool, action, source_name, output_name, output_path, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("karaoke", f"Karaokê {resolution}", source_name, final_name, output_path, now_str),
            )
            conn.commit()
            conn.close()

            KARAOKE_JOBS[job_id].update({
                "status": "done",
                "percent": 100,
                "message": f"Pronto! Vídeo karaokê salvo em: {output_path}",
                "output_path": output_path,
            })
        except KaraokeCancelledError:
            KARAOKE_JOBS[job_id].update({
                "status": "cancelled",
                "message": "Renderização cancelada pelo usuário.",
            })
        except Exception as exc:
            KARAOKE_JOBS[job_id].update({
                "status": "error",
                "message": f"Erro ao gerar vídeo: {exc}",
            })

    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"job_id": job_id})


@karaoke_bp.route("/export-lrc", methods=["POST"])
def route_export_lrc():
    """Salva a sincronização atual em arquivo .lrc (Enhanced LRC se houver tempos por palavra)."""
    data = request.get_json(silent=True) or {}
    output_folder = (data.get("output_folder") or "").strip()
    output_name = _sanitize_name(data.get("output_name") or "Letra_Sincronizada", "Letra_Sincronizada")
    lines = data.get("lines") or []

    if not output_folder or not os.path.isdir(output_folder):
        return jsonify({"error": "Selecione uma pasta de destino válida antes de salvar o .LRC."}), 400
    if not lines:
        return jsonify({"error": "Não há linhas carregadas para exportar."}), 400

    lrc_rows = ["[re:Central de Midia]", "[ve:3.0]"]
    for item in sorted(lines, key=lambda x: float(x.get("start", 0.0))):
        text = (item.get("text") or "").strip()
        if not text:
            continue
        start_tag = f"[{_fmt_lrc_ts(item.get('start', 0.0))}]"
        words = item.get("words") or []
        if words:
            w_str = " ".join(
                f"<{_fmt_lrc_ts(w.get('start', 0.0))}>{(w.get('word') or '').strip()}"
                for w in words
                if (w.get("word") or "").strip()
            )
            lrc_rows.append(f"{start_tag}{w_str}")
        else:
            lrc_rows.append(f"{start_tag}{text}")

    output_path = get_unique_path(output_folder, f"{output_name}.lrc")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lrc_rows) + "\n")

    return jsonify({"output_path": output_path, "output_name": os.path.basename(output_path)})


@karaoke_bp.route("/progress/<job_id>", methods=["GET"])
def route_progress(job_id):
    job = KARAOKE_JOBS.get(job_id)
    if not job:
        return jsonify({"error": "Processo não encontrado."}), 404
    return jsonify(job)


@karaoke_bp.route("/cancel/<job_id>", methods=["POST"])
def route_cancel(job_id):
    stopped = cancel_karaoke_job(job_id)
    return jsonify({"status": "cancelling" if stopped else "not_running"})


@karaoke_bp.route("/import-local", methods=["POST"])
def route_import_local():
    """Importa um Playback (e automaticamente o Vocal Guia da mesma pasta) vindos da Aba 5."""
    data = request.get_json(silent=True) or {}
    playback_path = (data.get("playback_path") or "").strip()
    job_id = (data.get("job_id") or "").strip()

    if not playback_path or not os.path.isfile(playback_path):
        return jsonify({"error": "Arquivo de playback não encontrado no disco."}), 404

    pb_name = os.path.basename(playback_path)
    pb_base, pb_ext = os.path.splitext(pb_name)
    pb_ext = pb_ext.lower()
    if pb_ext not in AUDIO_EXTS:
        return jsonify({"error": f"Formato '{pb_ext}' não suportado."}), 400

    if not job_id or not re.match(r"^kar_[a-f0-9]{8}$", job_id):
        job_id = f"kar_{uuid.uuid4().hex[:8]}"

    job_dir = os.path.join(TEMP_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    # Limpa playback e vocal anteriores deste job para não misturar músicas
    for kind in ("playback", "vocal"):
        old = _find_job_file(job_dir, kind)
        if old and os.path.isfile(old):
            try:
                os.remove(old)
            except Exception:
                pass

    shutil.copy2(playback_path, os.path.join(job_dir, f"playback{pb_ext}"))

    # Procura automaticamente o 01_Vocais na mesma pasta do Mix
    folder = os.path.dirname(playback_path)
    vocal_info = None
    if os.path.isdir(folder):
        for fname in sorted(os.listdir(folder)):
            full = os.path.join(folder, fname)
            if not os.path.isfile(full) or os.path.abspath(full) == os.path.abspath(playback_path):
                continue
            lower = fname.lower()
            v_ext = os.path.splitext(fname)[1].lower()
            if v_ext in AUDIO_EXTS and not lower.startswith("mix_") and ("vocais" in lower or "vocal" in lower):
                shutil.copy2(full, os.path.join(job_dir, f"vocal{v_ext}"))
                vocal_info = {
                    "original_name": fname,
                    "media_url": f"/api/karaoke/media/{job_id}/vocal?t={uuid.uuid4().hex[:6]}",
                }
                break

    # Sugere um nome limpo baseado na pasta da música (se o mix for genérico tipo Mix_Karaoke)
    folder_label = _sanitize_name(os.path.basename(folder), pb_base)
    suggested_base = folder_label if pb_base.lower().startswith("mix_") else _sanitize_name(pb_base)

    return jsonify({
        "job_id": job_id,
        "playback": {
            "original_name": pb_name,
            "suggested_name": suggested_base,
            "media_url": f"/api/karaoke/media/{job_id}/playback?t={uuid.uuid4().hex[:6]}",
        },
        "vocal": vocal_info,
    })


@karaoke_bp.route("/ai-status", methods=["GET"])
def route_ai_status():
    st = get_karaoke_ai_status()
    return jsonify({**st, "install_status": AI_INSTALL_STATE["status"]})


@karaoke_bp.route("/ai-install", methods=["POST"])
def route_ai_install():
    if AI_INSTALL_STATE["status"] == "running":
        return jsonify({"status": "running", "message": AI_INSTALL_STATE["message"]})

    AI_INSTALL_STATE.update({
        "status": "running",
        "message": "Instalando stable-ts + faster-whisper (CPU Turbo)... Isso pode levar alguns instantes.",
    })

    def worker():
        try:
            result = install_or_update_karaoke_ai()
            AI_INSTALL_STATE.update({
                "status": "done",
                "message": result["message"],
                "version": result["version"],
            })
        except Exception as exc:
            AI_INSTALL_STATE.update({
                "status": "error",
                "message": f"Erro ao instalar IA de sincronização: {exc}",
            })

    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"status": "running", "message": AI_INSTALL_STATE["message"]})


@karaoke_bp.route("/ai-install-status", methods=["GET"])
def route_ai_install_status():
    return jsonify(AI_INSTALL_STATE)


@karaoke_bp.route("/ai-align", methods=["POST"])
def route_ai_align():
    data = request.get_json(silent=True) or {}
    job_id = (data.get("job_id") or "").strip()
    lines = [str(l).strip() for l in (data.get("lines") or []) if str(l).strip()]
    language = (data.get("language") or "pt").strip().lower()
    model_size = (data.get("model_size") or "base").strip().lower()

    if not re.match(r"^kar_[a-f0-9]{8}$", job_id):
        return jsonify({"error": "Carregue o áudio (Playback ou Vocal Guia) primeiro."}), 400
    if not lines:
        return jsonify({"error": "Cole a letra e carregue na lista antes de sincronizar."}), 400

    job_dir = os.path.join(TEMP_DIR, job_id)
    vocal_path = _find_job_file(job_dir, "vocal")
    playback_path = _find_job_file(job_dir, "playback")
    audio_path = vocal_path or playback_path
    if not audio_path:
        return jsonify({"error": "Nenhum áudio encontrado para sincronizar."}), 404

    source_label = "Vocal Guia" if vocal_path else "Playback"
    AI_ALIGN_JOBS[job_id] = {
        "status": "processing",
        "percent": 3,
        "message": f"Preparando sincronização com IA usando {source_label}...",
        "lines": [],
    }

    def worker():
        def on_progress(status, percent, message):
            AI_ALIGN_JOBS[job_id].update({
                "status": status,
                "percent": percent,
                "message": message,
            })

        try:
            synced = align_lyrics_with_ai(
                audio_path=audio_path,
                lines=lines,
                job_dir=job_dir,
                language=language,
                model_size=model_size,
                job_id=job_id,
                progress_callback=on_progress,
            )
            AI_ALIGN_JOBS[job_id].update({
                "status": "done",
                "percent": 100,
                "message": f"Sincronização concluída ({source_label})! Dê play na prévia para conferir ou ajustar.",
                "lines": synced,
            })
        except KaraokeAlignCancelledError:
            AI_ALIGN_JOBS[job_id].update({
                "status": "cancelled",
                "message": "Sincronização com IA cancelada pelo usuário.",
            })
        except Exception as exc:
            AI_ALIGN_JOBS[job_id].update({
                "status": "error",
                "message": f"Erro na sincronização com IA: {exc}",
            })

    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"job_id": job_id, "used_source": source_label})


@karaoke_bp.route("/ai-align-progress/<job_id>", methods=["GET"])
def route_ai_align_progress(job_id):
    job = AI_ALIGN_JOBS.get(job_id)
    if not job:
        return jsonify({"error": "Processo de sincronização não encontrado."}), 404
    return jsonify(job)


@karaoke_bp.route("/ai-align-cancel/<job_id>", methods=["POST"])
def route_ai_align_cancel(job_id):
    stopped = cancel_karaoke_align(job_id)
    return jsonify({"status": "cancelling" if stopped else "not_running"})