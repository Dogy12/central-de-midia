import os
import json
from flask import Blueprint, current_app, jsonify, request
import webview

from backend.database import DEFAULT_THEME, get_connection

settings_bp = Blueprint("settings", __name__, url_prefix="/api/settings")


@settings_bp.route("/theme", methods=["GET"])
def get_theme():
    conn = get_connection()
    row = conn.execute("SELECT value FROM settings WHERE key = 'theme'").fetchone()
    conn.close()

    saved = json.loads(row["value"]) if row else {}
    theme = {**DEFAULT_THEME, **saved}
    return jsonify(theme)


@settings_bp.route("/theme", methods=["POST"])
def save_theme():
    data = request.get_json(silent=True) or {}
    valid_theme = {k: data.get(k, v) for k, v in DEFAULT_THEME.items()}

    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES ('theme', ?)",
        (json.dumps(valid_theme),),
    )
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "theme": valid_theme})


@settings_bp.route("/theme/reset", methods=["POST"])
def reset_theme():
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES ('theme', ?)",
        (json.dumps(DEFAULT_THEME),),
    )
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "theme": DEFAULT_THEME})


@settings_bp.route("/select-folder", methods=["POST"])
def select_folder():
    window = current_app.config.get("WEBVIEW_WINDOW")
    if not window:
        return jsonify({"folder": None, "error": "Disponível apenas no modo aplicativo."}), 400

    dialog_type = getattr(webview, "FileDialog", None)
    folder_mode = dialog_type.FOLDER if dialog_type else webview.FOLDER_DIALOG
    result = window.create_file_dialog(folder_mode)
    folder = result[0] if result else None
    return jsonify({"folder": folder})

@settings_bp.route("/last-folder", methods=["GET"])
def route_get_last_folder():
    conn = get_connection()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS app_prefs (key TEXT PRIMARY KEY, value TEXT)"
    )
    row = conn.execute(
        "SELECT value FROM app_prefs WHERE key = 'last_folder'"
    ).fetchone()
    conn.close()
    folder = row["value"] if row else ""
    if folder and not os.path.isdir(folder):
        folder = ""
    return jsonify({"folder": folder})


@settings_bp.route("/last-folder", methods=["POST"])
def route_save_last_folder():
    data = request.get_json(silent=True) or {}
    folder = (data.get("folder") or "").strip()
    if not folder or not os.path.isdir(folder):
        return jsonify({"error": "Pasta inválida."}), 400

    conn = get_connection()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS app_prefs (key TEXT PRIMARY KEY, value TEXT)"
    )
    conn.execute(
        "INSERT OR REPLACE INTO app_prefs (key, value) VALUES ('last_folder', ?)",
        (folder,),
    )
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "folder": folder})