import io
import os
import re
import shutil
import uuid
from datetime import datetime
from backend.services.file_utils import get_unique_path

import fitz  # PyMuPDF
from flask import Blueprint, jsonify, request, send_from_directory
from pptx import Presentation
from pptx.util import Inches, Pt

from backend.database import TEMP_DIR, get_connection
from backend.services.office_service import pptx_to_pdf

converter_bp = Blueprint("converter", __name__, url_prefix="/api/converter")


def sanitize_filename(name: str, fallback: str = "convertido") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", (name or "")).strip()
    return cleaned or fallback


def render_pdf_previews(pdf_path: str, out_dir: str, max_pages: int = 40) -> tuple[int, list[str]]:
    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    filenames = []
    limit = min(total_pages, max_pages)

    for i in range(limit):
        page = doc.load_page(i)
        pix = page.get_pixmap(dpi=90)
        fname = f"preview_{i + 1}.png"
        pix.save(os.path.join(out_dir, fname))
        filenames.append(fname)

    doc.close()
    return total_pages, filenames


def pdf_to_pptx(pdf_path: str, output_path: str, mode: str = "visual") -> str:
    doc = fitz.open(pdf_path)
    prs = Presentation()
    blank_layout = prs.slide_layouts[6]

    if len(doc) > 0:
        first_rect = doc[0].rect
        prs.slide_width = Inches(first_rect.width / 72.0)
        prs.slide_height = Inches(first_rect.height / 72.0)

    for page in doc:
        slide = prs.slides.add_slide(blank_layout)

        if mode == "editable":
            rect = page.rect
            blocks = page.get_text("blocks")
            for b in blocks:
                x0, y0, x1, y1, text, _block_no, block_type = b
                if block_type != 0 or not text.strip():
                    continue
                left = Inches(max(0, x0) / 72.0)
                top = Inches(max(0, y0) / 72.0)
                width = Inches(max(0.5, (x1 - x0) / 72.0))
                height = Inches(max(0.3, (y1 - y0) / 72.0))
                tb = slide.shapes.add_textbox(left, top, width, height)
                tf = tb.text_frame
                tf.word_wrap = True
                tf.text = text.strip()
                for p in tf.paragraphs:
                    p.font.size = Pt(14)

            for img_info in page.get_images(full=True):
                xref = img_info[0]
                try:
                    base_img = doc.extract_image(xref)
                    img_bytes = io.BytesIO(base_img["image"])
                    rects = page.get_image_rects(xref)
                    if rects:
                        r = rects[0]
                        slide.shapes.add_picture(
                            img_bytes,
                            Inches(max(0, r.x0) / 72.0),
                            Inches(max(0, r.y0) / 72.0),
                            width=Inches(max(0.2, r.width / 72.0)),
                            height=Inches(max(0.2, r.height / 72.0)),
                        )
                    else:
                        slide.shapes.add_picture(
                            img_bytes, Inches(0.5), Inches(0.5), width=Inches(rect.width / 144.0)
                        )
                except Exception:
                    continue
        else:
            pix = page.get_pixmap(dpi=180)
            img_stream = io.BytesIO(pix.tobytes("png"))
            slide.shapes.add_picture(
                img_stream, 0, 0, width=prs.slide_width, height=prs.slide_height
            )

    doc.close()
    prs.save(output_path)
    return output_path


@converter_bp.route("/upload", methods=["POST"])
def route_upload():
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "Nenhum arquivo enviado."}), 400

    base_name, ext = os.path.splitext(file.filename)
    ext = ext.lower()
    if ext not in (".pdf", ".pptx"):
        return jsonify({"error": "Envie apenas arquivos .pdf ou .pptx."}), 400

    job_id = f"conv_{uuid.uuid4().hex[:8]}"
    job_dir = os.path.join(TEMP_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    source_path = os.path.join(job_dir, f"source{ext}")
    file.save(source_path)

    try:
        if ext == ".pptx":
            preview_pdf = os.path.join(job_dir, "preview.pdf")
            pptx_to_pdf(source_path, preview_pdf)
            page_count, preview_files = render_pdf_previews(preview_pdf, job_dir)
            target_ext = ".pdf"
        else:
            page_count, preview_files = render_pdf_previews(source_path, job_dir)
            target_ext = ".pptx"

        previews = [f"/api/converter/preview/{job_id}/{fn}" for fn in preview_files]
        return jsonify({
            "job_id": job_id,
            "original_name": file.filename,
            "suggested_name": sanitize_filename(base_name),
            "source_ext": ext,
            "target_ext": target_ext,
            "page_count": page_count,
            "previews": previews,
        })
    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify({"error": str(exc)}), 500


@converter_bp.route("/preview/<job_id>/<filename>", methods=["GET"])
def route_preview(job_id, filename):
    job_dir = os.path.join(TEMP_DIR, job_id)
    return send_from_directory(job_dir, filename)


@converter_bp.route("/convert", methods=["POST"])
def route_convert():
    data = request.get_json(silent=True) or {}
    job_id = data.get("job_id")
    source_ext = (data.get("source_ext") or "").lower()
    original_name = data.get("original_name") or "arquivo"
    output_name = sanitize_filename(data.get("output_name", ""), "convertido")
    output_folder = (data.get("output_folder") or "").strip()
    mode = data.get("mode", "visual")

    if not output_folder or not os.path.isdir(output_folder):
        return jsonify({"error": "Selecione uma pasta de destino válida."}), 400

    job_dir = os.path.join(TEMP_DIR, job_id or "")
    source_path = os.path.join(job_dir, f"source{source_ext}")
    if not os.path.exists(source_path):
        return jsonify({"error": "Arquivo temporário expirado. Envie novamente."}), 404

    target_ext = ".pptx" if source_ext == ".pdf" else ".pdf"
    if not output_name.lower().endswith(target_ext):
        output_name += target_ext

    output_path = get_unique_path(output_folder, output_name)
    output_name = os.path.basename(output_path)

    try:
        if source_ext == ".pdf":
            pdf_to_pptx(source_path, output_path, mode=mode)
            action = "PDF → PPTX (Visual)" if mode == "visual" else "PDF → PPTX (Editável)"
        else:
            preview_pdf = os.path.join(job_dir, "preview.pdf")
            if os.path.exists(preview_pdf):
                shutil.copy2(preview_pdf, output_path)
            else:
                pptx_to_pdf(source_path, output_path)
            action = "PPTX → PDF"

        now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
        conn = get_connection()
        conn.execute(
            """
            INSERT INTO history (tool, action, source_name, output_name, output_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("converter", action, original_name, output_name, output_path, now_str),
        )
        conn.commit()
        conn.close()

        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify({"status": "ok", "output_path": output_path})
    except Exception as exc:
        return jsonify({"error": f"Erro na conversão: {exc}"}), 500