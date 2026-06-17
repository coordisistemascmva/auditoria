import re
from datetime import datetime, date
from typing import Optional


FORMATS = [
    '%Y-%m-%d',
    '%Y-%m-%d %H:%M',
    '%Y-%m-%d %H:%M:%S',
    '%d/%m/%Y',
    '%d-%m-%Y',
    '%d/%m/%Y %H:%M',
    '%Y%m%d',
]


def parse_date(value) -> Optional[date]:
    """Intenta parsear una fecha en multiples formatos. Retorna date o None."""
    if value is None:
        return None
    if isinstance(value, (datetime,)):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    if not s:
        return None
    for fmt in FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    # Intentar extraer fecha con regex
    m = re.search(r'(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    return None


def date_before_or_equal(date_a, date_b) -> bool:
    """Retorna True si date_a <= date_b. Ambos pueden ser strings o dates."""
    da = parse_date(date_a)
    db = parse_date(date_b)
    if da is None or db is None:
        return True  # No se puede validar, no reportar error
    return da <= db


def dates_equal(date_a, date_b) -> bool:
    da = parse_date(date_a)
    db = parse_date(date_b)
    if da is None or db is None:
        return False
    return da == db


def format_date_display(value) -> str:
    """Formatea fecha para mostrar en informe."""
    d = parse_date(value)
    if d is None:
        return str(value) if value else 'N/D'
    return d.strftime('%d/%m/%Y')
