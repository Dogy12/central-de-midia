import importlib.metadata
import json
import os
import re
import subprocess
import sys

ACTIVE_ALIGN_PROCS: dict[str, subprocess.Popen] = {}
CANCELLED_ALIGN_JOBS: set[str] = set()


class KaraokeAlignCancelledError(Exception):
    """Disparada quando o usuário cancela a sincronização automática com IA."""


def get_karaoke_ai_status() -> dict:
    try:
        version = importlib.metadata.version("stable-ts")
        installed = True
    except importlib.metadata.PackageNotFoundError:
        version = None
        installed = False

    try:
        faster_version = importlib.metadata.version("faster-whisper")
        faster_installed = True
    except importlib.metadata.PackageNotFoundError:
        faster_version = None
        faster_installed = False

    return {
        "installed": installed,
        "version": version,
        "faster_installed": faster_installed,
        "faster_version": faster_version,
    }


def install_or_update_karaoke_ai() -> dict:
    """Instala ou atualiza o stable-ts + faster-whisper (CPU Turbo int8) sob demanda."""
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--upgrade",
        "stable-ts",
        "faster-whisper",
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    if proc.returncode != 0:
        err_lines = (proc.stderr or proc.stdout or "").strip().splitlines()[-5:]
        raise RuntimeError(" | ".join(err_lines) or "Falha ao instalar o stable-ts / faster-whisper.")

    st = get_karaoke_ai_status()
    ver = st["version"] or "instalado"
    turbo_tag = f" + faster-whisper v{st['faster_version']} (CPU Turbo)" if st["faster_installed"] else ""
    return {
        "version": ver,
        "message": f"IA de sincronização pronta! stable-ts v{ver}{turbo_tag}.",
    }


def cancel_karaoke_align(job_id: str) -> bool:
    proc = ACTIVE_ALIGN_PROCS.get(job_id)
    if not proc:
        return False
    CANCELLED_ALIGN_JOBS.add(job_id)
    try:
        proc.terminate()
    except Exception:
        pass
    return True


def align_lyrics_with_ai(
    audio_path: str,
    lines: list[str],
    job_dir: str,
    language: str = "pt",
    model_size: str = "base",
    job_id: str = "",
    progress_callback=None,
) -> list[dict]:
    """Executa o alinhamento forçado em subprocesso isolado (permite cancelar e libera RAM ao terminar)."""
    from backend.services.ffmpeg_service import BIN_DIR

    if not get_karaoke_ai_status()["installed"]:
        raise RuntimeError(
            "IA de sincronização não instalada. Clique em 'Instalar IA' no topo da Aba 6 primeiro."
        )

    def report(status: str, percent: int, message: str):
        if progress_callback:
            progress_callback(status, percent, message)

    if model_size not in ("base", "small"):
        model_size = "base"
    if language not in ("pt", "en", "es"):
        language = "pt"

    input_json = os.path.join(job_dir, "align_input.json")
    output_json = os.path.join(job_dir, "align_output.json")

    with open(input_json, "w", encoding="utf-8") as f:
        json.dump(
            {
                "audio_path": audio_path,
                "lines": lines,
                "language": language,
                "model_size": model_size,
            },
            f,
            ensure_ascii=False,
        )

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    env["TOKENIZERS_PARALLELISM"] = "false"
    if os.path.isdir(BIN_DIR):
        env["PATH"] = BIN_DIR + os.pathsep + env.get("PATH", "")

    cmd = [sys.executable, os.path.abspath(__file__), "--align", input_json, output_json]
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    report("processing", 8, "Iniciando motor de sincronização por IA...")
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        creationflags=creationflags,
    )
    ACTIVE_ALIGN_PROCS[job_id] = proc

    last_lines: list[str] = []
    try:
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("PROGRESS:"):
                parts = line.split(":", 2)
                if len(parts) == 3 and parts[1].isdigit():
                    report("processing", int(parts[1]), parts[2])
            else:
                last_lines.append(line)
                if len(last_lines) > 12:
                    last_lines.pop(0)
        proc.wait()
    finally:
        ACTIVE_ALIGN_PROCS.pop(job_id, None)

    if job_id in CANCELLED_ALIGN_JOBS:
        CANCELLED_ALIGN_JOBS.discard(job_id)
        raise KaraokeAlignCancelledError("Sincronização cancelada pelo usuário.")

    if proc.returncode != 0 or not os.path.isfile(output_json):
        err_lines = last_lines[-4:]
        raise RuntimeError(" | ".join(err_lines) or "Erro ao alinhar letra com IA.")

    with open(output_json, "r", encoding="utf-8") as f:
        return json.load(f)


def _norm_chars(text: str) -> str:
    return re.sub(r"[^\w]+", "", (text or "").lower(), flags=re.UNICODE)


def _normalize_line_timings(result: list[dict]) -> list[dict]:
    """Garante ordem crescente limpa e tempos válidos em todas as linhas e palavras."""
    last_end = 0.0
    for item in result:
        if item["start"] is None:
            item["start"] = round(last_end + 0.2, 2)
        if item["end"] is None or item["end"] <= item["start"]:
            item["end"] = round(item["start"] + 3.0, 2)
        if item["start"] < last_end:
            item["start"] = round(last_end, 2)
        if item["end"] <= item["start"]:
            item["end"] = round(item["start"] + 0.8, 2)

        # Ajusta palavras para ficarem dentro do intervalo da linha
        for w in item.get("words") or []:
            if w["start"] < item["start"]:
                w["start"] = item["start"]
            if w["end"] <= w["start"]:
                w["end"] = round(w["start"] + 0.1, 2)

        last_end = item["end"]

    return result


def _map_segments_to_lines(lines: list[str], segments) -> list[dict] | None:
    """Usa os segmentos diretos do original_split=True quando batem 1:1 com as linhas."""
    clean_lines = [l for l in lines if l.strip()]
    if not segments or len(segments) != len(clean_lines):
        return None

    result: list[dict] = []
    for raw_line, seg in zip(clean_lines, segments):
        line_words: list[dict] = []
        for w in getattr(seg, "words", []) or []:
            w_text = (getattr(w, "word", "") or "").strip()
            if not w_text:
                continue
            w_start = round(float(w.start), 2)
            w_end = round(float(w.end), 2)
            if w_end <= w_start:
                w_end = round(w_start + 0.12, 2)
            line_words.append({"word": w_text, "start": w_start, "end": w_end})

        start_t = line_words[0]["start"] if line_words else round(float(seg.start), 2)
        end_t = line_words[-1]["end"] if line_words else round(float(seg.end), 2)

        result.append({
            "text": raw_line,
            "start": start_t,
            "end": end_t,
            "words": line_words,
        })

    return _normalize_line_timings(result)


def _map_words_to_lines(lines: list[str], words: list[dict]) -> list[dict]:
    """Fallback: mapeia os tempos palavra-por-palavra de volta para cada linha original."""
    result: list[dict] = []
    w_idx = 0
    total_words = len(words)

    for raw_line in lines:
        target_len = len(_norm_chars(raw_line))
        start_t = None
        end_t = None
        consumed = 0
        line_words: list[dict] = []

        if target_len == 0:
            continue

        while w_idx < total_words and consumed < target_len:
            w = words[w_idx]
            w_text = (w["word"] or "").strip()
            w_len = len(_norm_chars(w_text))
            w_start = round(float(w["start"]), 2)
            w_end = round(float(w["end"]), 2)
            if w_end <= w_start:
                w_end = round(w_start + 0.12, 2)

            if start_t is None:
                start_t = w_start
            end_t = w_end

            if w_text:
                line_words.append({"word": w_text, "start": w_start, "end": w_end})

            consumed += w_len
            w_idx += 1

        result.append({
            "text": raw_line,
            "start": round(start_t, 2) if start_t is not None else None,
            "end": round(end_t, 2) if end_t is not None else None,
            "words": line_words,
        })

    return _normalize_line_timings(result)


def _run_align_cli(input_json: str, output_json: str):
    if os.name == "nt":
        _orig_popen_init = subprocess.Popen.__init__

        def _silent_popen_init(self, *args, **kwargs):
            kwargs["creationflags"] = kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
            return _orig_popen_init(self, *args, **kwargs)

        subprocess.Popen.__init__ = _silent_popen_init

    with open(input_json, "r", encoding="utf-8") as f:
        payload = json.load(f)

    audio_path = payload["audio_path"]
    lines = payload["lines"]
    language = payload.get("language", "pt")
    model_size = payload.get("model_size", "base")

    print("PROGRESS:15:Carregando bibliotecas de IA (stable-ts)...", flush=True)
    import stable_whisper

    use_faster = False
    try:
        import faster_whisper  # noqa: F401
        use_faster = True
    except ImportError:
        use_faster = False

    hint = "~145 MB" if model_size == "base" else "~480 MB"
    model = None
    engine_label = "Whisper Padrão"

    if use_faster:
        try:
            cpu_threads = max(2, (os.cpu_count() or 4) - 1)
            print(
                f"PROGRESS:30:Carregando Faster-Whisper '{model_size}' (CPU int8 Turbo) — na 1ª vez baixa {hint}...",
                flush=True,
            )
            model = stable_whisper.load_faster_whisper(
                model_size,
                device="cpu",
                compute_type="int8",
                cpu_threads=cpu_threads,
            )
            engine_label = "Faster-Whisper (CPU int8)"
        except Exception:
            model = None

    if model is None:
        import torch

        device = "cuda" if torch.cuda.is_available() else "cpu"
        print(
            f"PROGRESS:30:Carregando modelo Whisper '{model_size}' ({device.upper()}) — na 1ª vez baixa {hint}...",
            flush=True,
        )
        model = stable_whisper.load_model(model_size, device=device)
        engine_label = f"Whisper ({device.upper()})"

    print(f"PROGRESS:55:Alinhando letra com {engine_label} (modo canto)...", flush=True)
    full_text = "\n".join(lines)
    try:
        aligned = model.align(
            audio_path,
            full_text,
            language=language,
            vad=False,
            original_split=True,
            max_word_dur=None,
            nonspeech_skip=None,
            token_step=250,
        )
    except TypeError:
        aligned = model.align(
            audio_path,
            full_text,
            language=language,
            vad=False,
            original_split=True,
        )

    if aligned is None:
        raise RuntimeError("A IA não conseguiu detectar voz suficiente neste áudio para alinhar a letra.")

    print("PROGRESS:88:Mapeando tempos exatos para cada frase...", flush=True)
    mapped = _map_segments_to_lines(lines, getattr(aligned, "segments", None))
    if mapped is None:
        words = [
            {"word": w.word, "start": float(w.start), "end": float(w.end)}
            for w in aligned.all_words()
        ]
        mapped = _map_words_to_lines(lines, words)

    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(mapped, f, ensure_ascii=False)

    print("PROGRESS:98:Finalizando sincronização...", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--align":
        _run_align_cli(sys.argv[2], sys.argv[3])