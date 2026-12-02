import os
import re
import subprocess
import sys
import yt_dlp

from backend.services.ffmpeg_service import get_ffmpeg_path


class DownloadCancelledError(Exception):
    """Disparada quando o usuário cancela um download em andamento."""


def sanitize_filename(name: str, fallback: str = "video_baixado") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", (name or "")).strip()
    return cleaned[:120] or fallback


def get_ytdlp_version() -> str:
    return getattr(yt_dlp.version, "__version__", "desconhecida")


def update_ytdlp() -> dict:
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        creationflags=creationflags,
    )

    if result.returncode != 0:
        err = result.stderr.strip().splitlines()[-3:]
        raise RuntimeError(" | ".join(err) or "Não foi possível atualizar o yt-dlp.")

    output = result.stdout
    already_latest = (
        "Requirement already satisfied" in output
        and "Successfully installed" not in output
    )
    return {
        "already_latest": already_latest,
        "message": (
            f"O yt-dlp já está na versão mais recente ({get_ytdlp_version()})."
            if already_latest
            else "yt-dlp atualizado com sucesso! Reinicie o aplicativo para aplicar a nova versão."
        ),
    }


def format_duration(seconds) -> str:
    if not seconds:
        return "--:--"
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def fetch_video_info(url: str) -> dict:
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "ignoreerrors": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if not info:
        raise ValueError("Não foi possível obter informações deste link.")

    if info.get("_type") == "playlist" or "entries" in info:
        raw_entries = list(info.get("entries") or [])
        entries = []
        for idx, entry in enumerate(raw_entries, start=1):
            if not entry:
                continue
            entry_url = entry.get("url") or entry.get("webpage_url") or ""
            entry_id = entry.get("id") or ""
            if entry_url and not entry_url.startswith("http"):
                entry_url = f"https://www.youtube.com/watch?v={entry_url}"
            elif not entry_url and entry_id:
                entry_url = f"https://www.youtube.com/watch?v={entry_id}"

            if not entry_url:
                continue

            entry_title = entry.get("title") or f"Vídeo {idx}"
            entries.append({
                "index": len(entries) + 1,
                "title": entry_title,
                "suggested_name": sanitize_filename(entry_title, f"video_{idx}"),
                "duration": format_duration(entry.get("duration")),
                "url": entry_url,
            })

        if not entries:
            raise ValueError("A playlist está vazia ou privada.")

        pl_title = info.get("title") or "Playlist"
        return {
            "is_playlist": True,
            "title": pl_title,
            "suggested_name": sanitize_filename(pl_title, "playlist"),
            "uploader": info.get("uploader") or info.get("channel") or "Desconhecido",
            "count": len(entries),
            "entries": entries,
        }

    title = info.get("title") or "Sem título"
    return {
        "is_playlist": False,
        "title": title,
        "suggested_name": sanitize_filename(title),
        "uploader": info.get("uploader") or info.get("channel") or "Desconhecido",
        "duration": format_duration(info.get("duration")),
        "thumbnail": info.get("thumbnail") or "",
    }


def download_media(
    url: str,
    output_folder: str,
    output_name: str,
    media_type: str = "video",
    quality: str = "best",
    progress_callback=None,
    cancel_event=None,
) -> str:
    safe_name = sanitize_filename(output_name)
    out_template = os.path.join(output_folder, f"{safe_name}.%(ext)s")

    ffmpeg_path = get_ffmpeg_path()
    ffmpeg_dir = os.path.dirname(ffmpeg_path) if ffmpeg_path else None

    def hook(d):
        if cancel_event and cancel_event.is_set():
            raise DownloadCancelledError("Download cancelado pelo usuário.")
        if not progress_callback:
            return
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            pct = int((downloaded / total) * 100) if total else 0
            speed = d.get("_speed_str", "").strip()
            progress_callback(
                "downloading", min(pct, 99), f"Baixando... {pct}% {speed}".strip()
            )
        elif status == "finished":
            progress_callback("processing", 99, "Finalizando arquivo com FFmpeg...")

    ydl_opts = {
        "outtmpl": out_template,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [hook],
    }

    if ffmpeg_dir:
        ydl_opts["ffmpeg_location"] = ffmpeg_dir

    if media_type == "audio":
        if not ffmpeg_dir:
            raise FileNotFoundError(
                "FFmpeg não encontrado na pasta 'bin/'. Ele é necessário para converter o áudio em MP3."
            )
        ydl_opts["format"] = "bestaudio/best"
        ydl_opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ]
        expected_path = os.path.join(output_folder, f"{safe_name}.mp3")
    else:
        if quality in ("1080", "720", "480"):
            h = quality
            ydl_opts["format"] = (
                f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/"
                f"bestvideo[height<={h}]+bestaudio/best[height<={h}]/best"
            )
        else:
            ydl_opts["format"] = (
                "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"
            )

        if ffmpeg_dir:
            ydl_opts["merge_output_format"] = "mp4"
        expected_path = os.path.join(output_folder, f"{safe_name}.mp4")

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    return expected_path


def download_playlist_items(
    items: list[dict],
    output_folder: str,
    subfolder_name: str = "",
    media_type: str = "video",
    quality: str = "best",
    progress_callback=None,
    cancel_event=None,
) -> dict:
    target_folder = output_folder
    if subfolder_name:
        target_folder = os.path.join(
            output_folder, sanitize_filename(subfolder_name, "playlist")
        )
        os.makedirs(target_folder, exist_ok=True)

    total = len(items)
    downloaded_count = 0
    failed = []

    for idx, item in enumerate(items):
        if cancel_event and cancel_event.is_set():
            raise DownloadCancelledError("Download da playlist cancelado pelo usuário.")

        item_url = item.get("url", "")
        item_title = item.get("title") or f"Vídeo {idx + 1}"
        short_title = item_title[:40] + ("..." if len(item_title) > 40 else "")
        numbered_name = f"{idx + 1:02d} - {item_title}"

        def item_progress(status, pct, msg):
            if progress_callback:
                overall = int(((idx + (pct / 100.0)) / total) * 100)
                progress_callback(
                    status,
                    min(overall, 99),
                    f"[{idx + 1}/{total}] {short_title} — {msg}",
                )

        try:
            if progress_callback:
                overall = int((idx / total) * 100)
                progress_callback(
                    "downloading", overall, f"[{idx + 1}/{total}] Preparando: {short_title}"
                )
            download_media(
                url=item_url,
                output_folder=target_folder,
                output_name=numbered_name,
                media_type=media_type,
                quality=quality,
                progress_callback=item_progress,
                cancel_event=cancel_event,
            )
            downloaded_count += 1
        except DownloadCancelledError:
            raise
        except Exception as exc:
            failed.append(f"{item_title}: {exc}")

    return {
        "target_folder": target_folder,
        "downloaded": downloaded_count,
        "total": total,
        "failed": failed,
    }