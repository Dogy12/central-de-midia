import os
import re
import shutil
import uuid
from datetime import datetime

import fitz  # PyMuPDF
from flask import Blueprint, jsonify, request, send_from_directory

from backend.database import TEMP_DIR, get_connection
from backend.services.file_utils import get_unique_path

pdf_tools_bp = Blueprint("pdf_tools", __name__, url_prefix="/api/pdf-tools")


def sanitize_filename(name: str, fallback: str = "documento") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", (name or "")).strip()
    return cleaned or fallback


def save_history(action: str, source_name: str, output_name: str, output_path: str):
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO history (tool, action, source_name, output_name, output_path, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        ("pdf_tools", action, source_name, output_name, output_path, now_str),
    )
    conn.commit()
    conn.close()


@pdf_tools_bp.route("/upload", methods=["POST"])
def route_upload():
    file = request.files.get("file")
    if not file or not file.filename or not file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Envie um arquivo PDF válido."}), 400

    job_id = f"pdf_{uuid.uuid4().hex[:8]}"
    job_dir = os.path.join(TEMP_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    source_path = os.path.join(job_dir, "source.pdf")
    file.save(source_path)

    try:
        doc = fitz.open(source_path)
        page_count = len(doc)
        previews = []
        for i in range(page_count):
            pix = doc.load_page(i).get_pixmap(dpi=80)
            fname = f"page_{i + 1}.png"
            pix.save(os.path.join(job_dir, fname))
            previews.append(f"/api/pdf-tools/preview/{job_id}/{fname}")
        doc.close()

        base_name = os.path.splitext(file.filename)[0]
        return jsonify({
            "job_id": job_id,
            "original_name": file.filename,
            "suggested_name": sanitize_filename(base_name),
            "page_count": page_count,
            "size_bytes": os.path.getsize(source_path),
            "previews": previews,
        })
    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify({"error": f"Erro ao abrir PDF: {exc}"}), 500


@pdf_tools_bp.route("/preview/<job_id>/<filename>", methods=["GET"])
def route_preview(job_id, filename):
    job_dir = os.path.join(TEMP_DIR, job_id)
    return send_from_directory(job_dir, filename)


@pdf_tools_bp.route("/merge", methods=["POST"])
def route_merge():
    files = request.files.getlist("files")
    output_name = sanitize_filename(request.form.get("output_name", ""), "boletim_unido")
    output_folder = (request.form.get("output_folder") or "").strip()

    if len(files) < 2:
        return jsonify({"error": "Envie pelo menos 2 arquivos PDF."}), 400
    if not output_folder or not os.path.isdir(output_folder):
        return jsonify({"error": "Selecione uma pasta de destino válida."}), 400

    if not output_name.lower().endswith(".pdf"):
        output_name += ".pdf"

    output_path = get_unique_path(output_folder, output_name)
    final_name = os.path.basename(output_path)

    merged = fitz.open()
    try:
        for f in files:
            pdf_bytes = f.read()
            src = fitz.open(stream=pdf_bytes, filetype="pdf")
            merged.insert_pdf(src)
            src.close()

        merged.save(output_path, garbage=3, deflate=True)
        merged.close()

        save_history("Juntar PDFs", f"{len(files)} arquivos", final_name, output_path)
        return jsonify({"status": "ok", "output_path": output_path})
    except Exception as exc:
        merged.close()
        return jsonify({"error": f"Erro ao juntar PDFs: {exc}"}), 500


@pdf_tools_bp.route("/organize", methods=["POST"])
def route_organize():
    data = request.get_json(silent=True) or {}
    job_id = data.get("job_id")
    pages = data.get("pages") or []
    original_name = data.get("original_name", "documento.pdf")
    output_name = sanitize_filename(data.get("output_name", ""), "pdf_editado")
    output_folder = (data.get("output_folder") or "").strip()

    if not pages:
        return jsonify({"error": "Mantenha pelo menos 1 página."}), 400
    if not output_folder or not os.path.isdir(output_folder):
        return jsonify({"error": "Selecione uma pasta de destino válida."}), 400

    source_path = os.path.join(TEMP_DIR, job_id or "", "source.pdf")
    if not os.path.exists(source_path):
        return jsonify({"error": "Arquivo expirado. Carregue o PDF novamente."}), 404

    if not output_name.lower().endswith(".pdf"):
        output_name += ".pdf"

    output_path = get_unique_path(output_folder, output_name)
    final_name = os.path.basename(output_path)

    try:
        src = fitz.open(source_path)
        out = fitz.open()
        for item in pages:
            idx = int(item["page"]) - 1
            rot = int(item.get("rotation", 0)) % 360
            out.insert_pdf(src, from_page=idx, to_page=idx)
            if rot:
                new_page = out[-1]
                new_page.set_rotation((new_page.rotation + rot) % 360)

        out.save(output_path, garbage=3, deflate=True)
        out.close()
        src.close()

        save_history("Organizar PDF", original_name, final_name, output_path)
        return jsonify({"status": "ok", "output_path": output_path})
    except Exception as exc:
        return jsonify({"error": f"Erro ao salvar PDF editado: {exc}"}), 500


@pdf_tools_bp.route("/compress", methods=["POST"])
def route_compress():
    data = request.get_json(silent=True) or {}
    job_id = data.get("job_id")
    level = data.get("level", "medium")
    original_name = data.get("original_name", "documento.pdf")
    output_name = sanitize_filename(data.get("output_name", ""), "pdf_leve")
    output_folder = (data.get("output_folder") or "").strip()

    if not output_folder or not os.path.isdir(output_folder):
        return jsonify({"error": "Selecione uma pasta de destino válida."}), 400

    source_path = os.path.join(TEMP_DIR, job_id or "", "source.pdf")
    if not os.path.exists(source_path):
        return jsonify({"error": "Arquivo expirado. Carregue o PDF novamente."}), 404

    if not output_name.lower().endswith(".pdf"):
        output_name += ".pdf"

    output_path = get_unique_path(output_folder, output_name)
    final_name = os.path.basename(output_path)
    original_size = os.path.getsize(source_path)

    try:
        src = fitz.open(source_path)
        if level == "light":
            src.save(output_path, garbage=4, deflate=True, clean=True)
            src.close()
        else:
            dpi = 150 if level == "medium" else 100
            jpg_quality = 75 if level == "medium" else 55
            out = fitz.open()
            for page in src:
                pix = page.get_pixmap(dpi=dpi)
                img_bytes = pix.tobytes("jpeg", jpg_quality=jpg_quality)
                new_page = out.new_page(width=page.rect.width, height=page.rect.height)
                new_page.insert_image(new_page.rect, stream=img_bytes)
            out.save(output_path, garbage=4, deflate=True)
            out.close()
            src.close()

        final_size = os.path.getsize(output_path)
        save_history(f"Comprimir PDF ({level})", original_name, final_name, output_path)
        return jsonify({
            "status": "ok",
            "original_size": original_size,
            "final_size": final_size,
            "output_path": output_path,
        })
    except Exception as exc:
        return jsonify({"error": f"Erro ao comprimir PDF: {exc}"}), 500


@pdf_tools_bp.route("/to-images", methods=["POST"])
def route_to_images():
    data = request.get_json(silent=True) or {}
    job_id = data.get("job_id")
    prefix = sanitize_filename(data.get("prefix", ""), "slide")
    img_format = (data.get("img_format") or "png").lower()
    dpi = int(data.get("dpi", 180))
    original_name = data.get("original_name", "documento.pdf")
    output_folder = (data.get("output_folder") or "").strip()

    if img_format not in ("png", "jpg"):
        img_format = "png"
    if not output_folder or not os.path.isdir(output_folder):
        return jsonify({"error": "Selecione uma pasta de destino válida."}), 400

    source_path = os.path.join(TEMP_DIR, job_id or "", "source.pdf")
    if not os.path.exists(source_path):
        return jsonify({"error": "Arquivo expirado. Carregue o PDF novamente."}), 404

    try:
        doc = fitz.open(source_path)
        count = len(doc)
        for i, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=dpi)
            img_path = get_unique_path(output_folder, f"{prefix}_{i:02d}.{img_format}")
            if img_format == "jpg":
                pix.save(img_path, jpg_quality=90)
            else:
                pix.save(img_path)
        doc.close()

        save_history(
            f"PDF → Imagens ({img_format.upper()})",
            original_name,
            f"{count} imagens ({prefix})",
            output_folder,
        )
        return jsonify({"status": "ok", "count": count, "output_folder": output_folder})
    except Exception as exc:
        return jsonify({"error": f"Erro ao exportar imagens: {exc}"}), 500