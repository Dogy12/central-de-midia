@echo off
cd /d "%~dp0"
echo Criando ambiente virtual e instalando dependencias...
python -m venv venv
call venv\Scripts\activate.bat
pip install -r requirements.txt
echo.
echo Tudo pronto! Agora basta dar dois cliques em "Midia_app.vbs".
pause