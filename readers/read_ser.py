import csv
import re
from typing import Optional, List


def _safe(row: list, idx: int, default='') -> str:
    try:
        return str(row[idx]).strip()
    except (IndexError, TypeError):
        return default


def _safe_int(row: list, idx: int, default=0) -> int:
    try:
        val = str(row[idx]).strip()
        return int(float(val)) if val else default
    except (IndexError, TypeError, ValueError):
        return default


def read_ser(filepath: str) -> Optional[dict]:
    """
    Lee archivo SER (FURIPS2) en formato CSV/TXT.

    Estructura de columnas:
    [0] = NUM_FACTURA
    [1] = Consecutivo
    [2] = Tipo_de_servicio (1=Med, 2=Proc, 5=Sum, 6=Especial, 7=Osteo)
    [3] = Codigo_del_servicio (CUM, SOAT, u otro)
    [4] = Descripcion
    [5] = Cantidad
    [6] = Valor_unitario_facturado
    [7] = Valor_total_facturado
    [8] = Valor_total_reclamado
    """
    servicios = []
    totales_por_factura = {}

    try:
        with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
            reader = csv.reader(f)
            for row_num, row in enumerate(reader, 1):
                if not row or len(row) < 5:
                    continue

                num_factura = _safe(row, 0)
                if not re.match(r'FE\d+', num_factura, re.IGNORECASE):
                    continue

                tipo = _safe(row, 2)
                if tipo not in ('1', '2', '5', '6', '7'):
                    continue

                codigo = _safe(row, 3)
                descripcion = _safe(row, 4)
                cantidad = _safe_int(row, 5, 0)
                valor_unit_facturado = _safe_int(row, 6, 0)
                valor_total_facturado = _safe_int(row, 7, 0)
                valor_total_reclamado = _safe_int(row, 8, 0)

                servicio = {
                    'num_factura': num_factura,
                    'consecutivo': _safe(row, 1),
                    'tipo_servicio': tipo,
                    'tipo_servicio_desc': _tipo_desc(tipo),
                    'codigo': codigo,
                    'descripcion': descripcion,
                    'cantidad': cantidad,
                    'valor_unitario_facturado': valor_unit_facturado,
                    'valor_total_facturado': valor_total_facturado,
                    'valor_total_reclamado': valor_total_reclamado,
                    'fila': row_num
                }
                servicios.append(servicio)

                # Acumular totales por factura
                if num_factura not in totales_por_factura:
                    totales_por_factura[num_factura] = {
                        'total_facturado': 0,
                        'total_reclamado': 0,
                        'por_tipo': {t: 0 for t in ['1', '2', '5', '6', '7']}
                    }
                totales_por_factura[num_factura]['total_facturado'] += valor_total_facturado
                totales_por_factura[num_factura]['total_reclamado'] += valor_total_reclamado
                totales_por_factura[num_factura]['por_tipo'][tipo] = (
                    totales_por_factura[num_factura]['por_tipo'].get(tipo, 0) + valor_total_reclamado
                )

    except Exception as e:
        return {"error": str(e), "filepath": filepath, "servicios": [], "totales_por_factura": {}}

    def get_servicios_factura(num_fact: str) -> List[dict]:
        num_clean = num_fact.upper().strip()
        return [s for s in servicios if s['num_factura'].upper() == num_clean]

    def get_total_factura(num_fact: str) -> dict:
        num_clean = num_fact.upper().strip()
        return totales_por_factura.get(num_clean, {
            'total_facturado': 0,
            'total_reclamado': 0,
            'por_tipo': {}
        })

    return {
        'servicios': servicios,
        'totales_por_factura': totales_por_factura,
        'facturas': list(totales_por_factura.keys()),
        'get_servicios_factura': get_servicios_factura,
        'get_total_factura': get_total_factura
    }


def _tipo_desc(tipo: str) -> str:
    return {
        '1': 'Medicamentos',
        '2': 'Procedimientos/Servicios',
        '5': 'Suministros/Dispositivos no implantables',
        '6': 'Otros elementos especiales (ADRES)',
        '7': 'Material osteosintesis/fijacion externa/implantes'
    }.get(tipo, f'Tipo {tipo}')
