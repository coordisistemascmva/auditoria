"""
Lee archivo de contrato EPS (actualmente solo EMSSANAR).

Columnas esperadas (sin importar mayúsculas/minúsculas ni tildes):
  tipo de tecnologia | Codigo Tecnologia | tecnologia | valor contratado
  fecha inicial      | fecha final

Retorna lookup por código de tecnología con filtro de vigencia por fecha.
"""
from pathlib import Path
from datetime import date, datetime

try:
    import openpyxl
    OPENPYXL_OK = True
except ImportError:
    OPENPYXL_OK = False


_ALIAS = {
    'tipo de tecnologia':  'tipo_tecnologia',
    'tipo tecnologia':     'tipo_tecnologia',
    'tipotecnologia':      'tipo_tecnologia',
    'codigo tecnologia':   'codigo',
    'codigotecnologia':    'codigo',
    'codigo':              'codigo',
    'tecnologia':          'nombre',
    'nombre':              'nombre',
    'valor contratado':    'valor_contratado',
    'valorcontratado':     'valor_contratado',
    'precio contratado':   'valor_contratado',
    'fecha inicial':       'fecha_inicial',
    'fechainicial':        'fecha_inicial',
    'fecha inicio':        'fecha_inicial',
    'fecha final':         'fecha_final',
    'fechafinal':          'fecha_final',
    'fecha fin':           'fecha_final',
}


def _norm_header(h: str) -> str:
    """Normaliza encabezado: minúsculas, sin tildes, sin espacios extra."""
    h = str(h or '').strip().lower()
    for src, dst in [('á','a'),('é','e'),('í','i'),('ó','o'),('ú','u'),('ñ','n')]:
        h = h.replace(src, dst)
    return h


def _to_date(val) -> date | None:
    if val is None:
        return None
    if isinstance(val, (date, datetime)):
        return val.date() if isinstance(val, datetime) else val
    try:
        return datetime.strptime(str(val).strip(), '%Y-%m-%d').date()
    except ValueError:
        pass
    try:
        return datetime.strptime(str(val).strip(), '%d/%m/%Y').date()
    except ValueError:
        return None


def read_contrato(filepath: str, fecha_referencia: date = None) -> dict:
    """
    Lee el contrato EPS y retorna:
      items           list[dict] — todos los ítems del contrato
      lookup          dict {codigo: item_dict} — solo ítems vigentes a fecha_referencia
      buscar_codigo   callable(codigo) -> item_dict | None
      eps             str — nombre de la EPS (si detectado en el archivo)
    """
    if not OPENPYXL_OK:
        return {'error': 'openpyxl no instalado', 'items': [], 'lookup': {},
                'buscar_codigo': lambda c: None}

    path = Path(filepath)
    if not path.exists():
        return {'error': f'Archivo no encontrado: {filepath}', 'items': [], 'lookup': {},
                'buscar_codigo': lambda c: None}

    hoy = fecha_referencia or date.today()

    try:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    except Exception as e:
        return {'error': str(e), 'items': [], 'lookup': {},
                'buscar_codigo': lambda c: None}

    # Usar primera hoja
    ws = wb.active or wb[wb.sheetnames[0]]
    raw_headers = [str(c.value or '').strip() for c in next(ws.iter_rows(min_row=1, max_row=1))]
    norm_headers = [_norm_header(h) for h in raw_headers]

    # Mapear columnas a nombres internos
    col_map = {}
    for i, nh in enumerate(norm_headers):
        internal = _ALIAS.get(nh)
        if internal:
            col_map[internal] = i

    required = {'codigo', 'nombre', 'valor_contratado'}
    missing = required - set(col_map.keys())
    if missing:
        wb.close()
        return {
            'error': f'Columnas no encontradas en contrato: {missing}. '
                     f'Encabezados detectados: {raw_headers}',
            'items': [], 'lookup': {},
            'buscar_codigo': lambda c: None
        }

    items = []
    lookup = {}  # solo ítems vigentes

    for row in ws.iter_rows(min_row=2, values_only=True):
        if not any(row):
            continue

        def _get(col_name, default=None):
            idx = col_map.get(col_name)
            return row[idx] if idx is not None and idx < len(row) else default

        codigo = str(_get('codigo', '') or '').strip().upper()
        nombre = str(_get('nombre', '') or '').strip()
        tipo   = str(_get('tipo_tecnologia', '') or '').strip()
        try:
            valor = float(str(_get('valor_contratado', 0) or 0).replace(',', '.'))
        except (TypeError, ValueError):
            valor = 0.0

        fi = _to_date(_get('fecha_inicial'))
        ff = _to_date(_get('fecha_final'))

        if not codigo:
            continue

        item = {
            'codigo':           codigo,
            'nombre':           nombre,
            'tipo_tecnologia':  tipo,
            'valor_contratado': valor,
            'fecha_inicial':    fi,
            'fecha_final':      ff,
        }
        items.append(item)

        # Vigente: sin fechas (se asume vigente) o dentro del rango
        vigente = True
        if fi and ff:
            vigente = fi <= hoy <= ff
        elif fi:
            vigente = hoy >= fi
        elif ff:
            vigente = hoy <= ff

        if vigente:
            # Si hay duplicado, preferir el de mayor valor (más reciente suele ser mayor)
            existing = lookup.get(codigo)
            if existing is None or valor > existing['valor_contratado']:
                lookup[codigo] = item

    wb.close()

    def buscar_codigo(codigo: str):
        if not codigo:
            return None
        c = str(codigo).strip().upper()
        return lookup.get(c)

    eps_name = path.stem.upper()
    for known in ('EMSSANAR', 'EMSSANAR', 'SANITAS', 'NUEVA EPS', 'ASMET',
                  'FAMISANAR', 'SURA', 'SALUD TOTAL'):
        if known in eps_name:
            eps_name = known
            break

    return {
        'items':          items,
        'lookup':         lookup,
        'total_items':    len(items),
        'total_vigentes': len(lookup),
        'buscar_codigo':  buscar_codigo,
        'eps':            eps_name,
    }
