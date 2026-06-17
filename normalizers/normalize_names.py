import re
import unicodedata

try:
    from rapidfuzz import fuzz
    RAPIDFUZZ_AVAILABLE = True
except ImportError:
    RAPIDFUZZ_AVAILABLE = False


def remove_accents(text: str) -> str:
    """Elimina tildes y caracteres especiales."""
    nfkd = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


def normalize_name(name: str) -> str:
    """
    Normaliza nombre de medicamento o descripcion para comparacion:
    - Minusculas
    - Sin tildes
    - Sin signos de puntuacion
    - Sin espacios multiples
    """
    if not name:
        return ''
    s = str(name).lower().strip()
    s = remove_accents(s)
    s = re.sub(r'[^\w\s]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def names_similar(name_a: str, name_b: str, threshold: int = 85) -> bool:
    """
    Retorna True si los nombres son similares segun fuzzy matching.
    Usa rapidfuzz si está disponible, sino comparacion directa.
    """
    na = normalize_name(name_a)
    nb = normalize_name(name_b)

    if na == nb:
        return True

    if RAPIDFUZZ_AVAILABLE:
        score = fuzz.token_sort_ratio(na, nb)
        return score >= threshold

    # Fallback: verificar si uno contiene al otro
    return na in nb or nb in na


def names_match_level(name_a: str, name_b: str) -> str:
    """
    Retorna nivel de coincidencia:
    - 'EXACTO': identicos despues de normalizar
    - 'SIMILAR': fuzzy >= 85%
    - 'PARCIAL': fuzzy entre 60-85%
    - 'DIFERENTE': fuzzy < 60%
    """
    na = normalize_name(name_a)
    nb = normalize_name(name_b)

    if na == nb:
        return 'EXACTO'

    if RAPIDFUZZ_AVAILABLE:
        score = fuzz.token_sort_ratio(na, nb)
        if score >= 85:
            return 'SIMILAR'
        if score >= 60:
            return 'PARCIAL'
        return 'DIFERENTE'

    # Fallback
    if na in nb or nb in na:
        return 'SIMILAR'
    return 'DIFERENTE'


def normalize_patient_name(name: str) -> str:
    """Normaliza nombre de paciente para comparacion."""
    if not name:
        return ''
    return normalize_name(name)
