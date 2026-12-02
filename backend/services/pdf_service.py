import os
import pymupdf as fitz


def render_pdf_previews(pdf_path: str, output_dir: str, zoom: float = 0.6) -> list[str]:
    """Gera imagens PNG de cada página do PDF para pré-visualização."""
    os.makedirs(output_dir, exist_ok=True)
    filenames = []

    with fitz.open(pdf_path) as doc:
        matrix = fitz.Matrix(zoom, zoom)
        for index, page in enumerate(doc, start=1):
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            filename = f"page_{index}.png"
            pix.save(os.path.join(output_dir, filename))
            filenames.append(filename)

    return filenames


def merge_pdfs(pdf_paths: list[str], output_path: str) -> str:
    """Junta vários arquivos PDF na ordem informada."""
    out_doc = fitz.open()
    try:
        for path in pdf_paths:
            with fitz.open(path) as src_doc:
                out_doc.insert_pdf(src_doc)
        out_doc.save(output_path, garbage=4, deflate=True)
    finally:
        out_doc.close()
    return output_path


def organize_pdf(pdf_path: str, pages_spec: list[dict], output_path: str) -> str:
    """Cria um novo PDF com as páginas selecionadas, reordenadas e rotacionadas."""
    if not pages_spec:
        raise ValueError("Selecione pelo menos uma página para salvar.")

    out_doc = fitz.open()
    try:
        with fitz.open(pdf_path) as src_doc:
            for spec in pages_spec:
                page_idx = int(spec["page"]) - 1
                rotation = int(spec.get("rotation", 0)) % 360
                if 0 <= page_idx < len(src_doc):
                    out_doc.insert_pdf(src_doc, from_page=page_idx, to_page=page_idx)
                    if rotation:
                        new_page = out_doc[-1]
                        new_page.set_rotation((new_page.rotation + rotation) % 360)
        out_doc.save(output_path, garbage=4, deflate=True)
    finally:
        out_doc.close()
    return output_path


def compress_pdf(pdf_path: str, output_path: str, level: str = "medium") -> dict:
    """Comprime um PDF nos níveis 'light', 'medium' ou 'strong'."""
    original_size = os.path.getsize(pdf_path)

    if level == "light":
        with fitz.open(pdf_path) as doc:
            doc.save(output_path, garbage=4, deflate=True, clean=True)
    else:
        dpi = 150 if level == "medium" else 100
        quality = 75 if level == "medium" else 60
        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)

        out_doc = fitz.open()
        try:
            with fitz.open(pdf_path) as doc:
                for page in doc:
                    pix = page.get_pixmap(matrix=matrix, alpha=False)
                    img_bytes = pix.tobytes("jpg", jpg_quality=quality)
                    new_page = out_doc.new_page(
                        width=page.rect.width, height=page.rect.height
                    )
                    new_page.insert_image(page.rect, stream=img_bytes)
            out_doc.save(output_path, garbage=4, deflate=True)
        finally:
            out_doc.close()

    final_size = os.path.getsize(output_path)
    return {
        "original_size": original_size,
        "final_size": final_size,
    }


def pdf_to_images(
    pdf_path: str,
    output_folder: str,
    prefix: str = "pagina",
    img_format: str = "png",
    dpi: int = 180,
) -> list[str]:
    """Exporta todas as páginas de um PDF como imagens individuais."""
    os.makedirs(output_folder, exist_ok=True)
    ext = "jpg" if img_format.lower() in ("jpg", "jpeg") else "png"
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    saved_files = []

    with fitz.open(pdf_path) as doc:
        for index, page in enumerate(doc, start=1):
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            filename = f"{prefix}_{index:02d}.{ext}"
            full_path = os.path.join(output_folder, filename)
            if ext == "jpg":
                pix.save(full_path, jpg_quality=90)
            else:
                pix.save(full_path)
            saved_files.append(full_path)

    return saved_files