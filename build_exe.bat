@echo off
chcp 65001 > nul
echo.
echo ========================================================
echo   CMVA - Construir ejecutable (.exe)
echo   Centro Médico Valle de Atriz
echo ========================================================
echo.

:: Verificar Python
python --version > nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Python no está instalado.
    echo Descargue Python desde https://www.python.org/downloads/
    echo Marque la opción "Add Python to PATH" durante la instalación.
    pause
    exit /b 1
)

echo Python detectado. Instalando dependencias...
python -m pip install --upgrade pip --quiet
python -m pip install pyinstaller openpyxl python-docx pdfplumber PyMuPDF lxml rapidfuzz --quiet

echo.
echo Construyendo ejecutable con PyInstaller...
echo (Este proceso puede tardar 3-5 minutos)
echo.

:: Construir el ejecutable
python -m PyInstaller ^
    --name "CMVA_Auditoria" ^
    --onefile ^
    --windowed ^
    --icon "assets\cmva.ico" ^
    --add-data "config;config" ^
    --add-data "assets;assets" ^
    --hidden-import "pdfplumber" ^
    --hidden-import "fitz" ^
    --hidden-import "rapidfuzz" ^
    --hidden-import "openpyxl" ^
    --hidden-import "docx" ^
    --hidden-import "lxml" ^
    --hidden-import "tkinter" ^
    --hidden-import "tkinter.ttk" ^
    --hidden-import "tkinter.filedialog" ^
    --hidden-import "tkinter.messagebox" ^
    --hidden-import "tkinter.scrolledtext" ^
    --clean ^
    main.py

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ========================================================
    echo   EJECUTABLE GENERADO EXITOSAMENTE
    echo   Archivo: dist\CMVA_Auditoria.exe
    echo.
    echo   Este archivo puede copiarse a cualquier computador
    echo   con Windows sin necesidad de instalar Python.
    echo ========================================================
    echo.
    if exist "dist\CMVA_Auditoria.exe" (
        explorer dist
    )
) else (
    echo.
    echo ERROR al construir el ejecutable.
    echo Revise los mensajes anteriores para más detalles.
)

pause
