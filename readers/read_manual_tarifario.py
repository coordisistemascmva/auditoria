"""
Lee Manual Tarifario SOAT vigente.

Hoja esperada: 'Manual_Consulta'
Columnas mínimas requeridas: 'CODIGO SOAT', 'Valor_Total'
"""

_SHEET_CONSULTA = 'Manual_Consulta'
_COL_CODIGO     = 'CODIGO SOAT'
_COL_DESC       = 'Descripcion SOAT'
_COL_VALOR      = 'Valor_Total'


def read_manual_tarifario(filepath: str) -> dict:
    """
    Lee el Manual Tarifario SOAT desde un archivo Excel.

    Retorna dict con:
      'lookup'      : {soat_code -> {'valor_total': float, 'descripcion': str}}
      'total'       : int — número de códigos cargados
      'buscar_soat' : callable(codigo) -> dict | None
    """
    if not filepath:
        return {'error': 'Ruta vacía', 'lookup': {}, 'total': 0, 'buscar_soat': lambda c: None}

    try:
        import openpyxl
        wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)

        # Intentar hoja preferida; si no existe, usar la primera
        sheet_name = _SHEET_CONSULTA if _SHEET_CONSULTA in wb.sheetnames else wb.sheetnames[0]
        ws = wb[sheet_name]

        headers = {}
        lookup: dict[str, dict] = {}

        for row_idx, row in enumerate(ws.iter_rows(values_only=True), 1):
            if row_idx == 1:
                for col_idx, h in enumerate(row):
                    if h is not None:
                        headers[str(h).strip()] = col_idx
                continue

            if not any(c for c in row if c is not None):
                continue

            def _cell(col_name, default=''):
                idx = headers.get(col_name)
                if idx is None:
                    return default
                v = row[idx]
                return v if v is not None else default

            codigo = str(_cell(_COL_CODIGO, '')).strip()
            if not codigo:
                continue

            desc  = str(_cell(_COL_DESC, '')).strip()
            valor = _cell(_COL_VALOR, None)

            valor_f = None
            if valor is not None:
                try:
                    valor_f = float(str(valor).replace(',', '').strip())
                except (ValueError, TypeError):
                    valor_f = None

            lookup[codigo] = {
                'codigo':       codigo,
                'descripcion':  desc,
                'valor_total':  valor_f,
            }

        wb.close()

        _lookup = lookup  # closure capture

        def buscar_soat(codigo: str):
            if not codigo:
                return None
            return _lookup.get(str(codigo).strip())

        return {
            'lookup':       lookup,
            'total':        len(lookup),
            'sheet_usada':  sheet_name,
            'buscar_soat':  buscar_soat,
        }

    except Exception as exc:
        return {
            'error':        str(exc),
            'lookup':       {},
            'total':        0,
            'buscar_soat':  lambda c: None,
        }
