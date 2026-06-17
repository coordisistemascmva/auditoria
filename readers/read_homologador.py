"""
Lee el archivo Superhomologador.xlsx y construye un lookup CUPS → SOAT.

Estructura del archivo:
  Hoja Detalle_Todos_CUPS_SOAT: columnas Clasificacion, Codigo_CUPS, Codigo_SOAT,
      Valor_Total_2026, + componentes (Cirujano, Anestesiologo, Ayudante, Derechos_Sala, Materiales)
  Hoja CUPS_SIN_SOAT: CUPS sin homologación directa
  Hoja Diccionario_SOAT_Valores: valores por código SOAT (respaldo cuando Detalle tiene None)

Clasificaciones:
  '1 A 1'  : un CUPS → un SOAT (homologación directa)
  '1 A MUCHOS': un CUPS → varios SOAT posibles (requiere revisión manual)
  Sin entrada: CUPS sin homologación SOAT (tarifa institucional)
"""
from pathlib import Path

try:
    import openpyxl
    OPENPYXL_OK = True
except ImportError:
    OPENPYXL_OK = False


def read_homologador(filepath: str) -> dict:
    """
    Retorna dict con:
      lookup        {cups: entry_dict}
      total_cups    int
      buscar_cups   callable(cups_str) -> entry_dict | None
    """
    if not OPENPYXL_OK:
        return {'error': 'openpyxl no instalado', 'lookup': {}, 'total_cups': 0,
                'buscar_cups': lambda c: None}

    path = Path(filepath)
    if not path.exists():
        return {'error': f'Archivo no encontrado: {filepath}', 'lookup': {}, 'total_cups': 0,
                'buscar_cups': lambda c: None}

    try:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    except Exception as e:
        return {'error': str(e), 'lookup': {}, 'total_cups': 0,
                'buscar_cups': lambda c: None}

    # 1. Leer Diccionario_SOAT_Valores para completar valores faltantes
    soat_valores = {}
    if 'Diccionario_SOAT_Valores' in wb.sheetnames:
        ws_d = wb['Diccionario_SOAT_Valores']
        hdrs = [str(c.value or '').strip() for c in next(ws_d.iter_rows(min_row=1, max_row=1))]
        for row in ws_d.iter_rows(min_row=2, values_only=True):
            entry = dict(zip(hdrs, row))
            soat_code = str(entry.get('Codigo_SOAT', '') or '').strip()
            if soat_code:
                soat_valores[soat_code] = {
                    'valor_total':    _f(entry.get('Valor_Total_2026')),
                    'cirujano':       _f(entry.get('Cirujano_2026')),
                    'anestesiologo':  _f(entry.get('Anestesiologo_2026')),
                    'ayudante':       _f(entry.get('Ayudante_2026')),
                    'derechos_sala':  _f(entry.get('Derechos_Sala_2026')),
                    'materiales':     _f(entry.get('Materiales_2026')),
                }

    # 2. Leer Detalle_Todos_CUPS_SOAT
    lookup = {}          # {cups: entry}
    many_soat = {}       # {cups: [soat_codes]}  para '1 A MUCHOS'

    if 'Detalle_Todos_CUPS_SOAT' in wb.sheetnames:
        ws = wb['Detalle_Todos_CUPS_SOAT']
        hdrs = [str(c.value or '').strip() for c in next(ws.iter_rows(min_row=1, max_row=1))]
        for row in ws.iter_rows(min_row=2, values_only=True):
            entry = dict(zip(hdrs, row))
            cups = str(entry.get('Codigo_CUPS', '') or '').strip()
            if not cups:
                continue

            clasificacion = str(entry.get('Clasificacion', '') or '').strip().upper()
            soat = str(entry.get('Codigo_SOAT', '') or '').strip()
            valor_det = _f(entry.get('Valor_Total_2026'))

            # Intentar completar valor desde diccionario si está en None
            if valor_det is None and soat and soat in soat_valores:
                valor_det = soat_valores[soat].get('valor_total')

            if clasificacion == '1 A MUCHOS':
                if cups not in many_soat:
                    many_soat[cups] = []
                if soat and soat not in many_soat[cups]:
                    many_soat[cups].append(soat)
            else:
                # '1 A 1' u otras — última escritura gana (debería ser única)
                lookup[cups] = {
                    'clasificacion':   clasificacion,
                    'codigo_cups':     cups,
                    'descripcion_cups': str(entry.get('Descripcion_CUPS', '') or '').strip(),
                    'codigo_soat':     soat,
                    'descripcion_soat': str(entry.get('Descripcion_SOAT', '') or '').strip(),
                    'valor_total_2026': valor_det,
                    'cirujano':        _f(entry.get('Cirujano_2026')),
                    'anestesiologo':   _f(entry.get('Anestesiologo_2026')),
                    'ayudante':        _f(entry.get('Ayudante_2026')),
                    'derechos_sala':   _f(entry.get('Derechos_Sala_2026')),
                    'materiales':      _f(entry.get('Materiales_2026')),
                    'observacion_hom': str(entry.get('Observacion_Homologacion', '') or '').strip(),
                }

    # Registrar '1 A MUCHOS' (si no ya está por otra clasificación)
    for cups, soat_list in many_soat.items():
        lookup[cups] = {
            'clasificacion':   '1 A MUCHOS',
            'codigo_cups':     cups,
            'descripcion_cups': '',
            'codigo_soat':     None,
            'soat_opciones':   soat_list,
            'valor_total_2026': None,
            'observacion_hom': '',
        }

    # 3. Leer CUPS_SIN_SOAT (sin homologación directa)
    if 'CUPS_SIN_SOAT' in wb.sheetnames:
        ws_s = wb['CUPS_SIN_SOAT']
        hdrs = [str(c.value or '').strip() for c in next(ws_s.iter_rows(min_row=1, max_row=1))]
        for row in ws_s.iter_rows(min_row=2, values_only=True):
            entry = dict(zip(hdrs, row))
            cups = str(entry.get('Codigo_CUPS', '') or '').strip()
            if cups and cups not in lookup:
                lookup[cups] = {
                    'clasificacion':   'SIN_SOAT',
                    'codigo_cups':     cups,
                    'descripcion_cups': str(entry.get('Descripcion_CUPS', '') or '').strip(),
                    'codigo_soat':     None,
                    'valor_total_2026': None,
                    'observacion_hom': str(entry.get('Observacion_Homologacion', '') or 'NOTIENEHOMOLOGACIONDIRECTA').strip(),
                }

    wb.close()

    def buscar_cups(cups_code: str):
        if not cups_code:
            return None
        code = str(cups_code).strip()
        # Búsqueda directa, luego con zero-padding a 6 dígitos
        return lookup.get(code) or lookup.get(code.zfill(6))

    return {
        'lookup':       lookup,
        'total_cups':   len(lookup),
        'buscar_cups':  buscar_cups,
    }


def _f(val):
    """Convierte a float o retorna None."""
    try:
        return float(val) if val is not None else None
    except (TypeError, ValueError):
        return None
