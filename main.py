"""
CMVA - Auditoria Pre-Radicacion
Punto de entrada principal. Puede usarse desde linea de comandos o desde la UI.
"""
import sys
import argparse
from pathlib import Path


def run_cli(carpeta: str):
    from auditor import auditar_carpeta, generar_informes
    print(f"\n{'='*60}")
    print("CMVA - AUDITORÍA PRE-RADICACIÓN")
    print(f"{'='*60}\n")

    resultado = auditar_carpeta(carpeta)
    archivos = generar_informes(resultado)

    print(f"\n{'='*60}")
    print("INFORME GENERADO:")
    print(f"  Excel: {archivos.get('excel', 'ERROR')}")
    print(f"  Word:  {archivos.get('word', 'ERROR')}")
    print(f"{'='*60}")

    for res in resultado.get('resultados', []):
        print(f"\n  Factura: {res['num_factura']}")
        print(f"  Semaforo: {res['semaforo_global']}")
        print(f"  Concepto: {res['concepto_final']}")
        print(f"  Hallazgos: {len(res['todos_hallazgos'])} total, "
              f"{sum(1 for h in res['todos_hallazgos'] if h.get('semaforo')=='ROJO')} rojos")

    return resultado


def run_gui():
    try:
        import ui
        ui.main()
    except ImportError as e:
        print(f"Error iniciando GUI: {e}")
        print("Instalar dependencias: pip install -r requirements.txt")
        sys.exit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='CMVA - Auditoria Pre-Radicacion de Cuentas Medicas'
    )
    parser.add_argument('--carpeta', '-c', type=str,
                       help='Carpeta con archivos a auditar (RIPS, XML, FUR, SER, CUV, PDF)')
    parser.add_argument('--gui', action='store_true',
                       help='Iniciar interfaz grafica')

    args = parser.parse_args()

    if args.gui or not args.carpeta:
        run_gui()
    else:
        run_cli(args.carpeta)
