import re


def normalize_cum(code) -> str:
    """
    Normaliza un codigo CUM (EXPEDIENTE-CONSECUTIVO) eliminando ceros a la izquierda
    de cada parte por separado, para comparacion semantica correcta.
    Ejemplo: '00029523-03' == '00029523-3' == '29523-3'
             '19935303-04' == '19935303-4'
    """
    if code is None:
        return ''
    s = str(code).strip()
    # Si tiene guion, normalizar expediente y consecutivo por separado
    if '-' in s:
        parts = s.split('-', 1)
        exp  = parts[0].strip().lstrip('0') or '0'
        cons = parts[1].strip().lstrip('0') or '0'
        return f'{exp}-{cons}'.upper()
    # Sin guion: solo quitar ceros a la izquierda
    s = re.sub(r'\s', '', s)
    return (s.lstrip('0') or '0').upper()


def compare_codes(code_a, code_b) -> str:
    """
    Compara dos codigos (CUM, CUPS, SOAT).
    Retorna: 'IGUAL', 'FORMATO', 'DIFERENTE'
    - IGUAL: exactamente iguales
    - FORMATO: igual normalizado (solo difieren en guiones/ceros)
    - DIFERENTE: distintos
    """
    if code_a is None and code_b is None:
        return 'IGUAL'
    if code_a is None or code_b is None:
        return 'DIFERENTE'

    sa = str(code_a).strip()
    sb = str(code_b).strip()

    if sa == sb:
        return 'IGUAL'

    if normalize_cum(sa) == normalize_cum(sb):
        return 'FORMATO'

    return 'DIFERENTE'


def normalize_cups(code) -> str:
    """Normaliza codigo CUPS a 6 digitos sin espacios."""
    if code is None:
        return ''
    s = re.sub(r'\s+', '', str(code).strip())
    return s.upper()


def normalize_soat(code) -> str:
    """Normaliza codigo SOAT a string limpio."""
    if code is None:
        return ''
    return str(code).strip().lstrip('0') or '0'


def is_zero_code(code) -> bool:
    """Verifica si un codigo es nulo, cero o vacio (riesgo de glosa)."""
    if code is None:
        return True
    s = str(code).strip()
    return s in ('', '0', 'null', 'None', 'NULL')
