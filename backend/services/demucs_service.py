import importlib.metadata
import os
import re
import shutil
import subprocess
import sys

from backend.services.ffmpeg_service import BIN_DIR, get_ffmpeg_path

ACTIVE_STEM_PROCS: dict[str, subprocess.Popen] = {}
CANCELLED_STEM_JOBS: set[str] = set()

STEM_LABELS_BY_MODEL = {
    "htdemucs_6s": {
        "vocals": "01_Vocais",
        "drums": "02_Bateria",
        "bass": "03_Baixo",
        "guitar": "04_Guitarra_Violao",
        "piano": "05_Piano_Teclado",
        "other": "06_Outros_Sons",
    },
    "htdemucs_ft": {
        "vocals": "01_Vocais",
        "drums": "02_Bateria",
        "bass": "03_Baixo",
        "other": "04_Outros_Instrumentos",
    },
}


def get_audio_export_spec(output_format: str) -> tuple[str, list[str], str]:
    """Retorna (extensão, argumentos_ffmpeg, rótulo_histórico) para o formato escolhido."""
    fmt = (output_format or "mp3_vbr").lower()
    if fmt == "wav":
        return "wav", ["-c:a", "pcm_s16le"], "WAV"
    if fmt == "mp3_320":
        return "mp3", ["-c:a", "libmp3lame", "-b:a", "320k"], "MP3 320k"
    if fmt == "mp3_128":
        return "mp3", ["-c:a", "libmp3lame", "-b:a", "128k"], "MP3 128k"
    # Padrão: VBR (-q:a 3) — reduz bastante o peso nas partes silenciosas dos stems
    return "mp3", ["-c:a", "libmp3lame", "-q:a", "3"], "MP3 VBR"


class StemCancelledError(Exception):
    """Disparada quando o usuário cancela a separação de faixas."""


def get_demucs_status() -> dict:
    try:
        version = importlib.metadata.version("demucs")
        return {"installed": True, "version": version}
    except importlib.metadata.PackageNotFoundError:
        return {"installed": False, "version": None}


def install_or_update_demucs() -> dict:
    """Instala ou atualiza o Demucs + soundfile sob demanda dentro do venv atual."""
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--upgrade",
        "demucs",
        "soundfile",
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        creationflags=creationflags,
    )
    if proc.returncode != 0:
        err_lines = (proc.stderr or proc.stdout or "").strip().splitlines()[-5:]
        raise RuntimeError(" | ".join(err_lines) or "Falha ao instalar o Demucs.")

    status = get_demucs_status()
    ver = status["version"] or "instalado"
    return {
        "version": ver,
        "message": f"Motor de IA pronto! Demucs v{ver} instalado/atualizado com sucesso.",
    }


def cancel_stem_job(job_id: str) -> bool:
    proc = ACTIVE_STEM_PROCS.get(job_id)
    if not proc:
        return False
    CANCELLED_STEM_JOBS.add(job_id)
    try:
        proc.terminate()
    except Exception:
        pass
    return True


def _get_unique_dir(parent_folder: str, folder_name: str) -> str:
    candidate = os.path.join(parent_folder, folder_name)
    if not os.path.exists(candidate):
        return candidate
    counter = 1
    while True:
        candidate = os.path.join(parent_folder, f"{folder_name} ({counter})")
        if not os.path.exists(candidate):
            return candidate
        counter += 1


def _run_ffmpeg(args: list[str], job_id: str):
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise FileNotFoundError(
            "FFmpeg não encontrado na pasta 'bin/' do projeto."
        )
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(
        [ffmpeg, "-y", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=creationflags,
    )
    ACTIVE_STEM_PROCS[job_id] = proc
    try:
        _, stderr = proc.communicate()
    finally:
        ACTIVE_STEM_PROCS.pop(job_id, None)

    if job_id in CANCELLED_STEM_JOBS:
        CANCELLED_STEM_JOBS.discard(job_id)
        raise StemCancelledError("Separação cancelada pelo usuário.")

    if proc.returncode != 0:
        err_lines = (stderr or "").strip().splitlines()[-4:]
        raise RuntimeError(" | ".join(err_lines) or "Erro ao converter áudio com FFmpeg.")


def _detect_audio_levels(file_path: str) -> tuple[float | None, float | None]:
    """Mede volume de pico (max_volume) e médio (mean_volume) em dB usando FFmpeg."""
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg or not os.path.isfile(file_path):
        return None, None

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.run(
        [ffmpeg, "-i", file_path, "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    stderr = proc.stderr or ""
    max_match = re.search(r"max_volume:\s*(-?[\d\.]+)\s*dB", stderr)
    mean_match = re.search(r"mean_volume:\s*(-?[\d\.]+)\s*dB", stderr)

    max_db = float(max_match.group(1)) if max_match else None
    mean_db = float(mean_match.group(1)) if mean_match else None
    return max_db, mean_db


def _is_near_silent(max_db: float | None, mean_db: float | None) -> bool:
    """Considera quase muda a faixa com pico muito baixo ou média praticamente silenciosa."""
    if max_db is not None and max_db <= -35.0:
        return True
    if mean_db is not None and mean_db <= -65.0:
        return True
    return False


def separate_audio_stems(
    input_path: str,
    job_dir: str,
    output_folder: str,
    subfolder_name: str,
    model_name: str = "htdemucs_6s",
    quality: str = "standard",
    output_format: str = "mp3_vbr",
    job_id: str = "",
    progress_callback=None,
) -> dict:
    if not get_demucs_status()["installed"]:
        raise RuntimeError(
            "Motor de IA (Demucs) ainda não está instalado. Clique em 'Instalar IA' primeiro."
        )

    if model_name not in STEM_LABELS_BY_MODEL:
        model_name = "htdemucs_6s"
    if quality not in ("standard", "high"):
        quality = "standard"

    stem_labels = STEM_LABELS_BY_MODEL[model_name]
    total_stems = len(stem_labels)

    def report(status: str, percent: int, message: str):
        if progress_callback:
            progress_callback(status, percent, message)

    # 1. Prepara WAV limpo com FFmpeg
    report("processing", 5, "Preparando áudio para a IA...")
    prepared_wav = os.path.join(job_dir, "track.wav")
    _run_ffmpeg(
        ["-i", input_path, "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", prepared_wav],
        job_id,
    )

    # 2. Executa o Demucs com o modelo e qualidade escolhidos
    model_hint = "~320 MB" if model_name == "htdemucs_ft" else "~80 MB"
    quality_hint = " (Alta Estabilidade)" if quality == "high" else ""
    report(
        "processing",
        10,
        f"Separando em {total_stems} faixas{quality_hint} — na 1ª vez baixa o modelo ({model_hint})...",
    )

    demucs_out = os.path.join(job_dir, "demucs_out")
    os.makedirs(demucs_out, exist_ok=True)

    env = os.environ.copy()
    if os.path.isdir(BIN_DIR):
        env["PATH"] = BIN_DIR + os.pathsep + env.get("PATH", "")

    cmd = [
        sys.executable,
        "-m",
        "demucs",
        "-n",
        model_name,
    ]
    if quality == "high":
        cmd.extend(["--shifts", "2", "--overlap", "0.5"])

    cmd.extend(["-o", demucs_out, prepared_wav])

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        creationflags=creationflags,
    )
    ACTIVE_STEM_PROCS[job_id] = proc

    last_lines: list[str] = []
    pct_regex = re.compile(r"(\d{1,3})%")

    try:
        buf = ""
        while True:
            ch = proc.stderr.read(1)
            if not ch and proc.poll() is not None:
                break
            if ch in ("\r", "\n"):
                line = buf.strip()
                buf = ""
                if line:
                    last_lines.append(line)
                    if len(last_lines) > 12:
                        last_lines.pop(0)
                    match = pct_regex.search(line)
                    if match:
                        raw_pct = min(100, int(match.group(1)))
                        mapped_pct = 10 + int(raw_pct * 0.72)  # 10% -> 82%
                        report("processing", mapped_pct, f"Separando faixas com IA... {raw_pct}%")
            else:
                buf += ch
        proc.wait()
    finally:
        ACTIVE_STEM_PROCS.pop(job_id, None)

    if job_id in CANCELLED_STEM_JOBS:
        CANCELLED_STEM_JOBS.discard(job_id)
        raise StemCancelledError("Separação cancelada pelo usuário.")

    if proc.returncode != 0:
        err_msg = " | ".join(last_lines[-4:]) or "Erro ao executar o Demucs."
        raise RuntimeError(err_msg)

    # 3. Exporta as faixas e analisa quais vieram praticamente mudas
    stems_dir = os.path.join(demucs_out, model_name, "track")
    if not os.path.isdir(stems_dir):
        raise RuntimeError("As faixas separadas não foram encontradas após o processamento.")

    target_dir = _get_unique_dir(output_folder, subfolder_name)
    os.makedirs(target_dir, exist_ok=True)

    ext, codec_args, _ = get_audio_export_spec(output_format)
    stem_items = list(stem_labels.items())
    silent_files: list[dict] = []

    try:
        for idx, (stem_key, nice_name) in enumerate(stem_items, start=1):
            src_wav = os.path.join(stems_dir, f"{stem_key}.wav")
            if not os.path.isfile(src_wav):
                continue

            pct = 82 + int((idx / len(stem_items)) * 16)
            report("processing", pct, f"Salvando e analisando faixa {idx}/{total_stems}: {nice_name}.{ext}...")

            final_filename = f"{nice_name}.{ext}"
            dest_file = os.path.join(target_dir, final_filename)

            if ext == "wav":
                shutil.copy2(src_wav, dest_file)
            else:
                _run_ffmpeg(["-i", src_wav, *codec_args, dest_file], job_id)

            max_db, mean_db = _detect_audio_levels(dest_file)
            if _is_near_silent(max_db, mean_db):
                silent_files.append({
                    "name": final_filename,
                    "path": dest_file,
                    "max_db": round(max_db, 1) if max_db is not None else None,
                })
    except StemCancelledError:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise

    return {
        "output_dir": target_dir,
        "total_stems": total_stems,
        "silent_files": silent_files,
    }


def mix_stems(
    folder: str,
    filenames: list[str],
    output_path: str,
    output_format: str = "mp3_vbr",
) -> str:
    """Combina as faixas escolhidas em um único arquivo usando o FFmpeg."""
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise FileNotFoundError(
            "FFmpeg não encontrado na pasta 'bin/' do projeto."
        )

    if len(filenames) < 2:
        raise ValueError("Selecione pelo menos 2 faixas para combinar.")

    cmd = [ffmpeg, "-y"]
    for name in filenames:
        full_path = os.path.join(folder, os.path.basename(name))
        if not os.path.isfile(full_path):
            raise FileNotFoundError(f"Faixa não encontrada: {name}")
        cmd.extend(["-i", full_path])

    n = len(filenames)
    inputs_str = "".join(f"[{i}:a]" for i in range(n))
    # normalize=0 mantém o volume original fiel; alimiter evita distorção (clipping)
    filter_complex = (
        f"{inputs_str}amix=inputs={n}:duration=longest:"
        f"dropout_transition=0:normalize=0,alimiter=limit=0.98[out]"
    )

    _, codec_args, _ = get_audio_export_spec(output_format)
    cmd.extend(["-filter_complex", filter_complex, "-map", "[out]", *codec_args, output_path])

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    if proc.returncode != 0:
        err_lines = (proc.stderr or "").strip().splitlines()[-4:]
        raise RuntimeError(" | ".join(err_lines) or "Erro ao combinar faixas no FFmpeg.")

    return output_path