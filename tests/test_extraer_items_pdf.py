"""
Pruebas para _extraer_items_pdf en readers/read_pdf_factura.py

Casos cubiertos:
  1. Descripción en línea adyacente (PDF separa nombre y código en filas distintas)
  2. Descripción en la misma línea que el CUM
  3. Dos medicamentos seguidos (no confundir líneas adyacentes entre sí)
  4. Medicamento con concentración decimal (0.9) y volumen (100 ML) — deben preservarse
  5. Línea sin descripción ni adyacente válida → descripción vacía
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from readers.read_pdf_factura import _extraer_items_pdf


# ──────────────────────────────────────────────────────────────────────────────
def test_descripcion_en_linea_adyacente():
    """Caso real reportado: descripción en línea anterior al CUM+valores."""
    texto = (
        "CLORURO DE SODIO 0.9 SOLUCION INYECTABLE X 100 ML\n"
        "29523-3 9 2.00 5,775.00 11,550.00\n"
    )
    items = _extraer_items_pdf(texto)
    assert len(items) == 1, f"Esperaba 1 ítem, obtuvo {len(items)}"
    assert items[0]['codigo'] == '29523-3'
    assert items[0]['descripcion'] == 'CLORURO DE SODIO 0.9 SOLUCION INYECTABLE X 100 ML', \
        f"Descripción incorrecta: '{items[0]['descripcion']}'"
    print("PASS test_descripcion_en_linea_adyacente")


def test_descripcion_en_misma_linea():
    """Descripción junto al CUM en la misma línea; valores monetarios deben eliminarse."""
    texto = (
        "29523-3 CLORURO DE SODIO 0.9 SOLUCION INYECTABLE X 100 ML 9 5,775.00 51,975.00\n"
    )
    items = _extraer_items_pdf(texto)
    assert len(items) == 1
    assert items[0]['codigo'] == '29523-3'
    desc = items[0]['descripcion']
    assert 'CLORURO' in desc, f"Falta 'CLORURO' en: '{desc}'"
    assert 'SODIO' in desc, f"Falta 'SODIO' en: '{desc}'"
    assert '5,775.00' not in desc, f"Precio no debería estar en descripción: '{desc}'"
    assert '51,975.00' not in desc
    print(f"PASS test_descripcion_en_misma_linea  ->  '{desc}'")


def test_dos_medicamentos_no_se_confunden():
    """Dos CUMs seguidos: cada uno toma su propia línea adyacente."""
    texto = (
        "CLORURO DE SODIO 0.9 SOLUCION INYECTABLE X 100 ML\n"
        "29523-3 2 5,775.00 11,550.00\n"
        "ACETAMINOFEN 500MG TABLETA\n"
        "00029946-3 10 450.00 4,500.00\n"
    )
    items = _extraer_items_pdf(texto)
    assert len(items) == 2, f"Esperaba 2 ítems, obtuvo {len(items)}"

    cods = {it['codigo']: it for it in items}
    assert '29523-3' in cods
    assert '00029946-3' in cods

    assert 'CLORURO' in cods['29523-3']['descripcion'], \
        f"CUM 29523-3 tiene descripción incorrecta: '{cods['29523-3']['descripcion']}'"
    assert 'ACETAMINOFEN' in cods['00029946-3']['descripcion'], \
        f"CUM 00029946-3 tiene descripción incorrecta: '{cods['00029946-3']['descripcion']}'"
    print("PASS test_dos_medicamentos_no_se_confunden")


def test_descripcion_preserva_concentracion_y_volumen():
    """0.9 (concentración) y 100 (volumen) deben estar en la descripción final."""
    texto = (
        "CLORURO DE SODIO 0.9 SOLUCION INYECTABLE X 100 ML\n"
        "29523-3 9 2.00 5,775.00 11,550.00\n"
    )
    items = _extraer_items_pdf(texto)
    desc = items[0]['descripcion']
    assert '0.9' in desc, f"Concentración '0.9' perdida en: '{desc}'"
    assert '100' in desc, f"Volumen '100' perdido en: '{desc}'"
    assert 'ML' in desc, f"Unidad 'ML' perdida en: '{desc}'"
    print(f"PASS test_descripcion_preserva_concentracion_y_volumen  ->  '{desc}'")


def test_sin_descripcion_queda_vacio():
    """CUM con solo números y sin línea adyacente útil → descripción vacía."""
    texto = (
        "1\n"
        "29523-3 9 5,775.00 11,550.00\n"
        "2\n"
    )
    items = _extraer_items_pdf(texto)
    assert len(items) == 1
    assert items[0]['descripcion'] == '', \
        f"Esperaba descripción vacía, obtuvo: '{items[0]['descripcion']}'"
    print("PASS test_sin_descripcion_queda_vacio")


def test_descripcion_en_linea_siguiente():
    """Descripción en la línea SIGUIENTE al CUM (no anterior)."""
    texto = (
        "29523-3 9 2.00 5,775.00 11,550.00\n"
        "CLORURO DE SODIO 0.9 SOLUCION INYECTABLE X 100 ML\n"
    )
    items = _extraer_items_pdf(texto)
    assert len(items) == 1
    desc = items[0]['descripcion']
    assert 'CLORURO' in desc, f"No encontró descripción en línea siguiente: '{desc}'"
    print(f"PASS test_descripcion_en_linea_siguiente  ->  '{desc}'")


# ──────────────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    pruebas = [
        test_descripcion_en_linea_adyacente,
        test_descripcion_en_misma_linea,
        test_dos_medicamentos_no_se_confunden,
        test_descripcion_preserva_concentracion_y_volumen,
        test_sin_descripcion_queda_vacio,
        test_descripcion_en_linea_siguiente,
    ]
    fallidas = []
    for fn in pruebas:
        try:
            fn()
        except AssertionError as e:
            print(f"FAIL {fn.__name__}: {e}")
            fallidas.append(fn.__name__)
        except Exception as e:
            print(f"ERROR {fn.__name__}: {e}")
            fallidas.append(fn.__name__)

    print()
    if fallidas:
        print(f"FALLIDAS ({len(fallidas)}): {', '.join(fallidas)}")
        sys.exit(1)
    else:
        print(f"Todas las pruebas pasaron ({len(pruebas)}/{len(pruebas)})")
