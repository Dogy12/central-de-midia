import os
import shutil
import subprocess

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BIN_DIR = os.path.join(BASE_DIR, "bin")

# Guarda processos ativos do FFmpeg por job_id para permitir cancelamento real
ACTIVE_PROCS: dict[str, subprocess.Popen] = {}
CANCELLED_JOBS: set[str] = set()


class MediaCancelledError(Exception):
    """Disparada quando o usuário cancela o processamento no FFmpeg."""


def get_ffmpeg_path() -> str | None:
    """Procura o ffmpeg.exe na pasta bin/ do projeto ou no PATH do Windows."""
    local_exe = os.path.join(BIN_DIR, "ffmpeg.exe")
    if os.path.isfile(local_exe):
        return local_exe
    return shutil.which("ffmpeg")


def cancel_media_job(job_id: str) -> bool:
    """Encerra o processo FFmpeg em execução para o job_id informado."""
    proc = ACTIVE_PROCS.get(job_id)
    if not proc:
        return False

    CANCELLED_JOBS.add(job_id)
    try:
        proc.terminate()
    except Exception:
        pass
    return True


def process_media(
    input_path: str,
    output_path: str,
    action: str = "mp4_hd",
    start_time: str = "",
    end_time: str = "",
    job_id: str = "",
) -> str:
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise FileNotFoundError(
            "FFmpeg não encontrado. Coloque o ffmpeg.exe dentro da pasta 'bin/' do projeto."
        )

    cmd = [ffmpeg, "-y", "-i", input_path]

    if start_time:
        cmd.extend(["-ss", start_time])
    if end_time:
        cmd.extend(["-to", end_time])

    if action == "mp4_hd":
        cmd.extend([
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-movflags", "+faststart",
        ])
    elif action == "mp3":
        cmd.extend(["-vn", "-c:a", "libmp3lame", "-b:a", "192k"])
    elif action == "wav":
        cmd.extend(["-vn", "-c:a", "pcm_s16le"])
    elif action == "trim_fast":
        cmd.extend(["-c", "copy"])
    else:
        raise ValueError("Ação de conversão inválida.")

    cmd.append(output_path)

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=creationflags,
    )

    if job_id:
        ACTIVE_PROCS[job_id] = proc

    try:
        _, stderr = proc.communicate()
    finally:
        if job_id:
            ACTIVE_PROCS.pop(job_id, None)

    if job_id and job_id in CANCELLED_JOBS:
        CANCELLED_JOBS.discard(job_id)
        if os.path.exists(output_path):
            try:
                os.remove(output_path)
            except Exception:
                pass
        raise MediaCancelledError("Processamento cancelado pelo usuário.")

    if proc.returncode != 0:
        err_lines = (stderr or "").strip().splitlines()[-4:]
        raise RuntimeError(" | ".join(err_lines) or "Erro desconhecido no FFmpeg.")

    return output_path