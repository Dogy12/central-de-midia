import os
import threading
import uuid
from datetime import datetime
from flask import Blueprint, jsonify, request

from backend.database import get_connection
from backend.services.ffmpeg_service import get_ffmpeg_path
from backend.services.ytdlp_service import (
    DownloadCancelledError,
    download_media,
    download_playlist_items,
    fetch_video_info,
    get_ytdlp_version,
    update_ytdlp,
)

downloader_bp = Blueprint("downloader", __name__, url_prefix="/api/downloader")

DOWNLOAD_JOBS: dict[str, dict] = {}
DOWNLOAD_CANCEL_EVENTS: dict[str, threading.Event] = {}


@downloader_bp.route("/status", methods=["GET"])
def route_status():
    return jsonify({
        "version": get_ytdlp_version(),
        "ffmpeg_available": bool(get_ffmpeg_path()),
    })


@downloader_bp.route("/update", methods=["POST"])
def route_update():
    try:
        result = update_ytdlp()
        return jsonify({"status": "ok", **result})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@downloader_bp.route("/info", methods=["POST"])
def route_info():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url:
        return jsonify({"error": "Cole um link válido antes de carregar."}), 400

    try:
        info = fetch_video_info(url)
        return jsonify(info)
    except Exception as exc:
        return jsonify({"error": f"Não foi possível ler o link: {exc}"}), 400


@downloader_bp.route("/download", methods=["POST"])
def route_download():
    data = request.get_json(silent=True) or {}
    is_playlist = bool(data.get("is_playlist", False))
    output_folder = (data.get("output_folder") or "").strip()
    media_type = data.get("media_type", "video")
    quality = data.get("quality", "best")

    if not output_folder or not os.path.isdir(output_folder):
        return jsonify({"error": "Selecione uma pasta de destino válida."}), 400

    if is_playlist:
        items = data.get("items") or []
        if not items:
            return jsonify({"error": "Selecione pelo menos 1 vídeo da playlist."}), 400
    else:
        url = (data.get("url") or "").strip()
        if not url:
            return jsonify({"error": "Informe o link do vídeo."}), 400

    job_id = f"dl_{uuid.uuid4().hex[:8]}"
    cancel_event = threading.Event()
    DOWNLOAD_CANCEL_EVENTS[job_id] = cancel_event
    DOWNLOAD_JOBS[job_id] = {
        "status": "downloading",
        "percent": 0,
        "message": "Iniciando download...",
        "output_path": "",
    }

    def worker():
        def on_progress(status, percent, message):
            DOWNLOAD_JOBS[job_id].update({
                "status": status,
                "percent": percent,
                "message": message,
            })

        try:
            now_str = datetime.now().strftime("%d/%m/%Y %H:%M")

            if is_playlist:
                playlist_title = (data.get("playlist_title") or "Playlist").strip()
                create_subfolder = bool(data.get("create_subfolder", True))
                subfolder_name = (
                    (data.get("subfolder_name") or playlist_title).strip()
                    if create_subfolder
                    else ""
                )

                result = download_playlist_items(
                    items=data.get("items") or [],
                    output_folder=output_folder,
                    subfolder_name=subfolder_name,
                    media_type=media_type,
                    quality=quality,
                    progress_callback=on_progress,
                    cancel_event=cancel_event,
                )

                action = (
                    f"Playlist MP3 ({result['downloaded']}/{result['total']})"
                    if media_type == "audio"
                    else f"Playlist MP4 ({result['downloaded']}/{result['total']})"
                )
                target_folder = result["target_folder"]

                conn = get_connection()
                conn.execute(
                    """
                    INSERT INTO history (tool, action, source_name, output_name, output_path, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "downloader",
                        action,
                        playlist_title,
                        os.path.basename(target_folder),
                        target_folder,
                        now_str,
                    ),
                )
                conn.commit()
                conn.close()

                extra = f" ({len(result['failed'])} falharam)" if result["failed"] else ""
                DOWNLOAD_JOBS[job_id].update({
                    "status": "done",
                    "percent": 100,
                    "message": f"Concluído! {result['downloaded']} de {result['total']} baixados{extra}. Pasta: {target_folder}",
                    "output_path": target_folder,
                })
            else:
                url = (data.get("url") or "").strip()
                title = (data.get("title") or url).strip()
                output_name = (data.get("output_name") or "").strip()

                final_path = download_media(
                    url=url,
                    output_folder=output_folder,
                    output_name=output_name or "video",
                    media_type=media_type,
                    quality=quality,
                    progress_callback=on_progress,
                    cancel_event=cancel_event,
                )

                action = "Áudio MP3" if media_type == "audio" else f"Vídeo MP4 ({quality})"
                conn = get_connection()
                conn.execute(
                    """
                    INSERT INTO history (tool, action, source_name, output_name, output_path, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "downloader",
                        action,
                        title,
                        os.path.basename(final_path),
                        final_path,
                        now_str,
                    ),
                )
                conn.commit()
                conn.close()

                DOWNLOAD_JOBS[job_id].update({
                    "status": "done",
                    "percent": 100,
                    "message": f"Download concluído! Salvo em: {final_path}",
                    "output_path": final_path,
                })
        except DownloadCancelledError:
            DOWNLOAD_JOBS[job_id].update({
                "status": "cancelled",
                "message": "Download cancelado pelo usuário.",
            })
        except Exception as exc:
            DOWNLOAD_JOBS[job_id].update({
                "status": "error",
                "message": f"Erro no download: {exc}",
            })
        finally:
            DOWNLOAD_CANCEL_EVENTS.pop(job_id, None)

    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"job_id": job_id})


@downloader_bp.route("/cancel/<job_id>", methods=["POST"])
def route_cancel(job_id):
    ev = DOWNLOAD_CANCEL_EVENTS.get(job_id)
    if ev:
        ev.set()
        return jsonify({"status": "cancelling"})
    return jsonify({"status": "not_running"})


@downloader_bp.route("/progress/<job_id>", methods=["GET"])
def route_progress(job_id):
    job = DOWNLOAD_JOBS.get(job_id)
    if not job:
        return jsonify({"error": "Download não encontrado."}), 404
    return jsonify(job)