@echo off
echo ============================================================
echo  CMVA - Instalador de dependencias Python
echo ============================================================
echo.

REM Verificar si Python esta instalado
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo Python no encontrado. Descargando instalador...
    echo Por favor instale Python desde: https://www.python.org/downloads/
    echo Durante la instalacion marque "Add Python to PATH"
    echo.
    echo Presione cualquier tecla para abrir la pagina de descarga...
    pause
    start https://www.python.org/downloads/
    exit /b 1
)

echo Python encontrado.
echo.
echo Instalando dependencias...
python -m pip install --upgrade pip
python -m pip install openpyxl python-docx pdfplumber PyMuPDF lxml rapidfuzz

echo.
echo Dependencias instaladas. Ejecutando auditoria...
echo.

cd /d "%~dp0"
python main.py --carpeta "%~dp0"

echo.
echo Auditoria completada. Revise los archivos generados en esta carpeta.
pause
