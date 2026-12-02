import ctypes
import os
import sys
import time
from flask import Flask, render_template
import webview
import win32con
import win32gui

from backend.database import BASE_DIR, TEMP_DIR, init_db
from backend.routes.converter import converter_bp
from backend.routes.downloader import downloader_bp
from backend.routes.history import history_bp
from backend.routes.karaoke import karaoke_bp
from backend.routes.media_tools import media_tools_bp
from backend.routes.pdf_tools import pdf_tools_bp
from backend.routes.settings import settings_bp
from backend.routes.stems import stems_bp
from backend.services.file_utils import cleanup_temp_dir

APP_TITLE = "Central de Mídia"
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")
ICON_PATH = os.path.join(STATIC_DIR, "icone.ico")


def set_windows_app_id():
    """Desvincula o processo do ícone padrão do Python na Barra de Tarefas."""
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "CentralDeMidia.App.1"
            )
        except Exception:
            pass


def apply_window_icon():
    """Aplica o static/icone.ico na janela aberta e na Barra de Tarefas."""
    if os.name != "nt" or not os.path.isfile(ICON_PATH):
        return

    hwnd = 0
    for _ in range(30):
        hwnd = win32gui.FindWindow(None, APP_TITLE)
        if hwnd:
            break
        time.sleep(0.1)

    if not hwnd:
        return

    try:
        hicon_big = win32gui.LoadImage(
            0,
            ICON_PATH,
            win32con.IMAGE_ICON,
            0,
            0,
            win32con.LR_LOADFROMFILE | win32con.LR_DEFAULTSIZE,
        )
        hicon_small = win32gui.LoadImage(
            0,
            ICON_PATH,
            win32con.IMAGE_ICON,
            16,
            16,
            win32con.LR_LOADFROMFILE,
        )
        if hicon_big:
            win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_BIG, hicon_big)
        if hicon_small:
            win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_SMALL, hicon_small)
    except Exception:
        pass


def create_app():
    app = Flask(
        __name__,
        template_folder=TEMPLATES_DIR,
        static_folder=STATIC_DIR,
    )
    init_db()
    cleanup_temp_dir(TEMP_DIR)

    app.register_blueprint(karaoke_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(converter_bp)
    app.register_blueprint(pdf_tools_bp)
    app.register_blueprint(media_tools_bp)
    app.register_blueprint(downloader_bp)
    app.register_blueprint(stems_bp)

    @app.route("/")
    def index():
        return render_template("index.html")

    return app


if __name__ == "__main__":
    app = create_app()

    if "--browser" in sys.argv:
        app.run(debug=True, port=5000)
    else:
        set_windows_app_id()
        window = webview.create_window(
            title=APP_TITLE,
            url=app,
            width=1200,
            height=780,
            min_size=(960, 620),
            background_color="#12131a",
        )
        app.config["WEBVIEW_WINDOW"] = window
        webview.start(apply_window_icon)