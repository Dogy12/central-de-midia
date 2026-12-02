import os
import re
import subprocess

from backend.services.ffmpeg_service import get_ffmpeg_path

ACTIVE_KARAOKE_PROCS: dict[str, subprocess.Popen] = {}
CANCELLED_KARAOKE_JOBS: set[str] = set()

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm"}


class KaraokeCancelledError(Exception):
    """Disparada quando o usuário cancela a renderização do vídeo karaokê."""


def cancel_karaoke_job(job_id: str) -> bool:
    proc = ACTIVE_KARAOKE_PROCS.get(job_id)
    if not proc:
        return False
    CANCELLED_KARAOKE_JOBS.add(job_id)
    try:
        proc.terminate()
    except Exception:
        pass
    return True


def get_audio_duration(audio_path: str) -> float:
    """Lê a duração do áudio em segundos usando apenas o FFmpeg."""
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise FileNotFoundError("FFmpeg não encontrado na pasta 'bin/' do projeto.")

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.run(
        [ffmpeg, "-i", audio_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if not match:
        return 0.0
    h, m, s = int(match.group(1)), int(match.group(2)), float(match.group(3))
    return h * 3600 + m * 60 + s


def _hex_to_ass_color(hex_color: str, alpha: str = "00") -> str:
    """Converte #RRGGBB para formato ASS (&HAABBGGRR)."""
    clean = (hex_color or "#ffffff").strip().lstrip("#")
    if len(clean) != 6:
        clean = "ffffff"
    r, g, b = clean[0:2], clean[2:4], clean[4:6]
    return f"&H{alpha}{b}{g}{r}".upper()


def _format_ass_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return (
        (text or "")
        .replace("\\", r"\\")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("\n", r"\N")
        .strip()
    )


def _build_kf_text(line: dict) -> str:
    """Monta o texto com tags \\kf (preenchimento progressivo) usando palavras da IA ou varredura suave."""
    start = float(line["start"])
    end = float(line["end"])
    words = line.get("words") or []

    if words:
        parts: list[str] = []
        cursor = start
        for idx, w in enumerate(words):
            w_text = _escape_ass_text(w.get("word", ""))
            if not w_text:
                continue
            w_start = max(cursor, float(w.get("start", cursor)))
            w_end = max(w_start + 0.05, float(w.get("end", w_start + 0.2)))

            gap_cs = int(round((w_start - cursor) * 100))
            if gap_cs > 0:
                parts.append(f"{{\\k{gap_cs}}}")

            dur_cs = max(5, int(round((w_end - w_start) * 100)))
            prefix = " " if idx > 0 else ""
            parts.append(f"{{\\kf{dur_cs}}}{prefix}{w_text}")
            cursor = w_end

        if parts:
            return "".join(parts)

    # Fallback para linhas marcadas no Espaço ou LRC simples: varredura suave na frase toda
    total_cs = max(10, int(round((end - start) * 100)))
    return f"{{\\kf{total_cs}}}{line['text']}"


def build_ass_subtitles(
    lines: list[dict],
    ass_path: str,
    width: int = 1280,
    height: int = 720,
    font_size: int = 48,
    text_color: str = "#ffffff",
    pos_y: float = 50.0,
    karaoke_effect: bool = True,
    highlight_color: str = "#ffd54f",
) -> str:
    """Gera o arquivo .ass com preenchimento palavra por palavra (\\kf) e próxima frase abaixo."""
    scale = height / 720.0
    main_size = max(24, int(round(font_size * scale)))
    next_size = max(18, int(round(main_size * 0.68)))

    # No ASS com \kf: SecondaryColour = cor antes de cantar, PrimaryColour = cor preenchida ao cantar
    if karaoke_effect:
        primary = _hex_to_ass_color(highlight_color, "00")
        secondary = _hex_to_ass_color(text_color, "00")
    else:
        primary = _hex_to_ass_color(text_color, "00")
        secondary = primary

    next_color = _hex_to_ass_color("#d6d9e6", "55")
    outline = "&H00000000"
    back = "&H80000000"

    # Converte altura (12% topo -> 88% rodapé) para margem inferior do ASS
    clamped_y = max(12.0, min(88.0, float(pos_y)))
    gap = int(round(main_size * 1.25))
    center_from_bottom = int(round(height * (1.0 - clamped_y / 100.0)))
    margin_v_main = max(gap + 14, min(height - main_size - 14, center_from_bottom))
    margin_v_next = max(12, margin_v_main - gap)
    margin_lr = int(round(width * 0.07))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Arial,{main_size},{primary},{secondary},{outline},{back},-1,0,0,0,100,100,0,0,1,3,2,2,{margin_lr},{margin_lr},{margin_v_main},1
Style: Next,Arial,{next_size},{next_color},{next_color},{outline},{back},0,0,0,0,100,100,0,0,1,2,1,2,{margin_lr},{margin_lr},{margin_v_next},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events: list[str] = []
    valid_lines = [
        {
            "text": _escape_ass_text(item.get("text", "")),
            "start": float(item.get("start", 0.0)),
            "end": float(item.get("end", 0.0)),
            "words": item.get("words") or [],
        }
        for item in lines
        if (item.get("text") or "").strip() and float(item.get("end", 0.0)) > float(item.get("start", 0.0))
    ]
    valid_lines.sort(key=lambda x: x["start"])

    # Prévia da primeira linha 2s antes dela começar
    if valid_lines and valid_lines[0]["start"] > 0.4:
        lead_start = max(0.0, valid_lines[0]["start"] - 2.0)
        events.append(
            f"Dialogue: 0,{_format_ass_time(lead_start)},{_format_ass_time(valid_lines[0]['start'])},Next,,0,0,0,,{valid_lines[0]['text']}"
        )

    for idx, line in enumerate(valid_lines):
        st = _format_ass_time(line["start"])
        en = _format_ass_time(line["end"])
        main_text = _build_kf_text(line) if karaoke_effect else line["text"]
        events.append(f"Dialogue: 1,{st},{en},Main,,0,0,0,,{main_text}")

        if idx + 1 < len(valid_lines):
            nxt = valid_lines[idx + 1]
            events.append(f"Dialogue: 0,{st},{en},Next,,0,0,0,,{nxt['text']}")

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")

    return ass_path


def render_karaoke_video(
    playback_path: str,
    bg_path: str | None,
    lines: list[dict],
    job_dir: str,
    output_path: str,
    resolution: str = "720p",
    overlay_opacity: float = 0.45,
    font_size: int = 48,
    text_color: str = "#ffffff",
    pos_y: float = 50.0,
    karaoke_effect: bool = True,
    highlight_color: str = "#ffd54f",
    job_id: str = "",
    progress_callback=None,
) -> str:
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        raise FileNotFoundError("FFmpeg não encontrado na pasta 'bin/' do projeto.")

    def report(status: str, percent: int, message: str):
        if progress_callback:
            progress_callback(status, percent, message)

    width, height = (1920, 1080) if resolution == "1080p" else (1280, 720)
    opacity = max(0.0, min(0.85, float(overlay_opacity)))

    report("processing", 5, "Lendo duração do áudio e gerando legendas...")
    duration = get_audio_duration(playback_path)
    if duration <= 0:
        raise RuntimeError("Não foi possível identificar a duração do áudio de playback.")

    ass_filename = "karaoke.ass"
    ass_path = os.path.join(job_dir, ass_filename)
    build_ass_subtitles(
        lines=lines,
        ass_path=ass_path,
        width=width,
        height=height,
        font_size=font_size,
        text_color=text_color,
        pos_y=pos_y,
        karaoke_effect=karaoke_effect,
        highlight_color=highlight_color,
    )

    bg_ext = os.path.splitext(bg_path)[1].lower() if bg_path and os.path.isfile(bg_path) else ""
    is_video_bg = bg_ext in VIDEO_EXTS
    is_image_bg = bg_ext in IMAGE_EXTS

    fps = "30" if is_video_bg else ("20" if karaoke_effect else "15")
    crf = "23" if is_video_bg else "26"
    audio_bitrate = "160k" if is_video_bg else "128k"

    cmd = [ffmpeg, "-y"]
    if is_image_bg:
        cmd.extend(["-loop", "1", "-framerate", fps, "-i", bg_path])
    elif is_video_bg:
        cmd.extend(["-stream_loop", "-1", "-i", bg_path])
    else:
        cmd.extend(["-f", "lavfi", "-i", f"color=c=#11131a:s={width}x{height}:r={fps}"])

    cmd.extend(["-i", playback_path])

    # Força RGB24 antes de escurecer com lutrgb para manter 100% das cores originais
    vf_parts = [
        f"scale={width}:{height}:force_original_aspect_ratio=increase",
        f"crop={width}:{height}",
        "format=rgb24",
    ]
    if opacity > 0:
        factor = max(0.15, 1.0 - opacity)
        vf_parts.append(f"lutrgb=r=val*{factor:.3f}:g=val*{factor:.3f}:b=val*{factor:.3f}")
    vf_parts.append(f"ass={ass_filename}")
    vf_parts.append("format=yuv420p")
    vf_str = ",".join(vf_parts)

    cmd.extend([
        "-vf", vf_str,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-t", f"{duration:.2f}",
        "-r", fps,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", crf,
        "-pix_fmt", "yuv420p",
    ])
    if not is_video_bg:
        cmd.extend(["-tune", "stillimage"])

    cmd.extend([
        "-c:a", "aac",
        "-b:a", audio_bitrate,
        "-movflags", "+faststart",
        output_path,
    ])

    report("processing", 10, f"Renderizando vídeo {resolution} com FFmpeg...")
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(
        cmd,
        cwd=job_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    ACTIVE_KARAOKE_PROCS[job_id] = proc

    time_regex = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")
    last_lines: list[str] = []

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
                    if len(last_lines) > 10:
                        last_lines.pop(0)
                    match = time_regex.search(line)
                    if match and duration > 0:
                        cur = int(match.group(1)) * 3600 + int(match.group(2)) * 60 + float(match.group(3))
                        pct = min(98, 10 + int((cur / duration) * 88))
                        report("processing", pct, f"Renderizando vídeo {resolution}... {pct}%")
            else:
                buf += ch
        proc.wait()
    finally:
        ACTIVE_KARAOKE_PROCS.pop(job_id, None)

    if job_id in CANCELLED_KARAOKE_JOBS:
        CANCELLED_KARAOKE_JOBS.discard(job_id)
        if os.path.exists(output_path):
            try:
                os.remove(output_path)
            except Exception:
                pass
        raise KaraokeCancelledError("Renderização cancelada pelo usuário.")

    if proc.returncode != 0:
        err_msg = " | ".join(last_lines[-4:]) or "Erro ao renderizar vídeo no FFmpeg."
        raise RuntimeError(err_msg)

    return output_path