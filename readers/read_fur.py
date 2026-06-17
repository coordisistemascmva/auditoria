import csv
import re
from pathlib import Path
from typing import Optional, List


def _safe(row: list, idx: int, default='') -> str:
    try:
        return str(row[idx]).strip()
    except (IndexError, TypeError):
        return default


def read_fur(filepath: str) -> Optional[dict]:
    """
    Lee archivo FUR (FURIPS1) en formato CSV/TXT.
    El archivo puede contener registros de varias facturas.
    Retorna dict con lista de registros y funcion para filtrar por factura.

    Estructura FURIPS1 (columnas principales):
    [0,1] = vacias (sin cabecera)
    [2]  = NUM_FACTURA
    [3]  = Consecutivo_SIRAS
    [4]  = Codigo_prestador
    [5-8]= Apellido1, Apellido2, Nombre1, Nombre2 (victima)
    [9]  = Tipo_documento
    [10] = Num_documento
    [11] = Fecha_nacimiento
    [12] = (campo extra)
    [13] = Sexo
    [14] = Direccion
    [15] = Depto_residencia
    [16] = Municipio_residencia
    [17] = Telefono
    [18] = Estado_aseguramiento (1=EPS, 2=ADRES/SOAT, 3=Evento cat, 4=No asegurado)
    [19] = Codigo_plan
    [20] = (vacio)
    [21] = Lugar_evento
    [22] = Fecha_evento
    [23] = Hora_evento
    [24] = Depto_evento
    [25] = Municipio_evento
    [26] = Tipo_via
    [27] = Condicion_victima (1=conductor, 2=pasajero, 3=peaton, 4=ciclista)
    [28] = Marca_vehiculo_victima
    [29] = Placa_vehiculo_victima
    [30] = (campo accidente — no corresponde a uso_material_osteosintesis en Circ. 022/2023)
    ...
    [...] = Placa_vehiculo_causante, Lugar_prestacion, Direccion_prestacion
    [...] = Tipo_atencion, Naturaleza_via, Fecha_ingreso, Hora_ingreso, Fecha_egreso, Hora_egreso
    [...] = Diagnostico_principal, diag2, diag3, diag4
    [...] = Apellido1_medico, Apellido2_medico, Nombre1_medico, Nombre2_medico, tipo_doc_medico, num_doc_medico
    [...] = Numero_SIRAS, Valor_facturado, Valor_reclamado, Copago, Cuota_moderadora
    [...] = Atenciones (1=inicial, 2=remision, 3=control)
    [...] = Observaciones
    """
    registros = []

    try:
        with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
            reader = csv.reader(f)
            for row_num, row in enumerate(reader, 1):
                if not row or all(c.strip() == '' for c in row):
                    continue

                num_factura = _safe(row, 2)
                if not num_factura or not re.match(r'FE\d+', num_factura, re.IGNORECASE):
                    continue

                # Datos de la victima
                apellido1 = _safe(row, 5)
                apellido2 = _safe(row, 6)
                nombre1 = _safe(row, 7)
                nombre2 = _safe(row, 8)
                nombre_completo = ' '.join(filter(None, [apellido1, apellido2, nombre1, nombre2]))

                # Estructura FURIPS1 confirmada (102 campos):
                # Campo 95 = Numero SIRAS
                # Campo 96 = Valor facturado
                # Campo 97 = Valor reclamado
                numero_siras = _safe(row, 95)
                valor_facturado = 0
                valor_reclamado = 0

                raw_vf = _safe(row, 96)
                raw_vr = _safe(row, 97)
                if re.match(r'^\d+$', raw_vf):
                    valor_facturado = int(raw_vf)
                if re.match(r'^\d+$', raw_vr):
                    valor_reclamado = int(raw_vr)

                # Fallback: si los campos no estan en la posicion esperada, buscar al final
                if valor_reclamado == 0:
                    for i in range(len(row) - 1, max(len(row) - 15, 0), -1):
                        val = _safe(row, i)
                        if re.match(r'^\d{6,10}$', val) and int(val) > 100000:
                            if valor_reclamado == 0:
                                valor_reclamado = int(val)
                            elif valor_facturado == 0:
                                valor_facturado = int(val)
                            else:
                                break

                estado_aseguramiento = _safe(row, 18)
                condicion_victima = _safe(row, 27)
                fecha_evento = _safe(row, 22)
                hora_evento = _safe(row, 23)
                placa_victima = _safe(row, 29)

                # Diagnostico principal: buscar patron CIE-10
                diagnostico_principal = ''
                for i in range(len(row)):
                    val = _safe(row, i)
                    if re.match(r'^[A-Z]\d{2,3}$', val):
                        diagnostico_principal = val
                        break

                # Tipo de atencion (buscar 1, 2 o 3 en posiciones posteriores)
                tipo_atencion = ''
                for i in range(70, min(90, len(row))):
                    val = _safe(row, i)
                    if val in ('1', '2', '3'):
                        tipo_atencion = val
                        break

                registro = {
                    'num_factura': num_factura,
                    'consecutivo_siras': _safe(row, 3),
                    'codigo_prestador': _safe(row, 4),
                    'nombre_victima': nombre_completo,
                    'apellido1': apellido1,
                    'apellido2': apellido2,
                    'nombre1': nombre1,
                    'nombre2': nombre2,
                    'tipo_doc': _safe(row, 9),
                    'num_doc': _safe(row, 10),
                    'fecha_nacimiento': _safe(row, 11),
                    'sexo': _safe(row, 13),
                    'direccion': _safe(row, 14),
                    'depto_residencia': _safe(row, 15),
                    'municipio_residencia': _safe(row, 16),
                    'telefono': _safe(row, 17),
                    'estado_aseguramiento': estado_aseguramiento,
                    'lugar_evento': _safe(row, 21),
                    'fecha_evento': fecha_evento,
                    'hora_evento': hora_evento,
                    'depto_evento': _safe(row, 24),
                    'municipio_evento': _safe(row, 25),
                    'tipo_via': _safe(row, 26),
                    'condicion_victima': condicion_victima,
                    'placa_victima': placa_victima,
                    'diagnostico_principal': diagnostico_principal,
                    'numero_siras': numero_siras,
                    'valor_facturado': valor_facturado,
                    'valor_reclamado': valor_reclamado,
                    'tipo_atencion': tipo_atencion,
                    'fila': row_num,
                    'raw': row
                }
                registros.append(registro)

    except Exception as e:
        return {"error": str(e), "filepath": filepath, "registros": []}

    def get_by_factura(num_fact: str) -> Optional[dict]:
        num_clean = num_fact.upper().strip()
        for r in registros:
            if r['num_factura'].upper() == num_clean:
                return r
        return None

    return {
        'registros': registros,
        'total_registros': len(registros),
        'facturas': [r['num_factura'] for r in registros],
        'get_by_factura': get_by_factura
    }
