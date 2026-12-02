import os
import subprocess
from flask import Blueprint, jsonify, request

from backend.database import get_connection

history_bp = Blueprint("history", __name__, url_prefix="/api/history")


@history_bp.route("", methods=["GET"])
def route_list_history():
    tool = (request.args.get("tool") or "").strip()
    limit = request.args.get("limit", default=20, type=int)

    conn = get_connection()
    if tool:
        rows = conn.execute(
            """
            SELECT id, tool, action, source_name, output_name, output_path, created_at
            FROM history
            WHERE tool = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (tool, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT id, tool, action, source_name, output_name, output_path, created_at
            FROM history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@history_bp.route("/<int:item_id>", methods=["DELETE"])
def route_delete_history(item_id):
    conn = get_connection()
    conn.execute("DELETE FROM history WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})


@history_bp.route("/open-folder", methods=["POST"])
def route_open_folder():
    data = request.get_json(silent=True) or {}
    path = (data.get("path") or "").strip()

    if not path or not os.path.exists(path):
        return jsonify({"error": "Arquivo ou pasta não encontrado no disco."}), 404

    try:
        norm_path = os.path.normpath(path)
        if os.path.isdir(norm_path):
            os.startfile(norm_path)
        else:
            subprocess.Popen(["explorer", f"/select,{norm_path}"])
        return jsonify({"status": "ok"})
    except Exception as exc:
        return jsonify({"error": f"Não foi possível abrir a pasta: {exc}"}), 500