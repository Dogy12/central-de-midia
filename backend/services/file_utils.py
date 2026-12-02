import os
import shutil


def cleanup_temp_dir(temp_dir: str) -> None:
    """Remove todos os arquivos e subpastas antigas dentro de data/temp/."""
    if not os.path.isdir(temp_dir):
        os.makedirs(temp_dir, exist_ok=True)
        return

    for entry in os.listdir(temp_dir):
        full_path = os.path.join(temp_dir, entry)
        try:
            if os.path.isdir(full_path):
                shutil.rmtree(full_path, ignore_errors=True)
            else:
                os.remove(full_path)
        except Exception:
            pass


def get_unique_path(folder: str, filename: str) -> str:
    """Retorna um caminho único na pasta, numerando como 'nome (1).ext' se já existir."""
    candidate = os.path.join(folder, filename)
    if not os.path.exists(candidate):
        return candidate

    base, ext = os.path.splitext(filename)
    counter = 1
    while True:
        candidate = os.path.join(folder, f"{base} ({counter}){ext}")
        if not os.path.exists(candidate):
            return candidate
        counter += 1