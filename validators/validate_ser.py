import re
from normalizers.normalize_codes import is_zero_code, normalize_cum


TIPO_DESC = {
    '1': 'Medicamentos',
    '2': 'Procedimientos/Servicios',
    '5': 'Suministros/Dispositivos',
    '6': 'Otros especiales ADRES',
    '7': 'Material osteosintesis/implantes'
}

PALABRAS_OSTEO = [
    'clavo', 'placa', 'tornillo', 'tutor', 'fijador', 'barra', 'rotula',
    'shanz', 'steinmann', 'rush', 'osteosintesis', 'implante', 'injerto'
]


def validate_ser(ser_data: dict, rips_data: dict, fur_registro: dict,
                 num_factura: str) -> dict:
    """
    Valida integridad del SER para una factura especifica.
    """
    hallazgos = []

    if not ser_data:
        return {
            'semaforo': 'AMARILLO',
            'hallazgos': [{
                'id': f'SER-000-{num_factura}',
                'documento': 'SER',
                'campo': 'Archivo SER',
                'semaforo': 'AMARILLO',
                'descripcion': 'No se encontro archivo SER',
                'recomendacion': 'Verificar si la cuenta requiere SER (cuentas ADRES/SOAT)',
                'riesgo_glosa': 'Medio'
            }]
        }

    get_svcs = ser_data.get('get_servicios_factura')
    servicios = get_svcs(num_factura) if callable(get_svcs) else []

    if not servicios:
        return {
            'semaforo': 'AMARILLO',
            'hallazgos': [{
                'id': f'SER-000-{num_factura}',
                'documento': 'SER',
                'campo': 'Servicios factura',
                'semaforo': 'AMARILLO',
                'descripcion': f'No se encontraron servicios en SER para factura {num_factura}',
                'recomendacion': 'Verificar si el SER contiene registros para esta factura',
                'riesgo_glosa': 'Medio'
            }]
        }

    hallazgos_list = []

    for svc in servicios:
        tipo = svc.get('tipo_servicio', '')
        codigo = svc.get('codigo', '')
        descripcion = svc.get('descripcion', '') or ''
        valor_total = svc.get('valor_total_reclamado', 0)
        cant = svc.get('cantidad', 0)
        fila = svc.get('fila', '')

        # 1. Validar codigo nulo segun tipo
        # Circ. 022/2023 (pre-mayo 2026) / Circ. 003/2026: campo código vacío es ESPERADO para tipos 3,4,5,7,8.
        # Solo validar ausencia de código para tipos 1 (CUM obligatorio) y 2 (SOAT obligatorio).
        if tipo in ('1', '2') and is_zero_code(codigo) and not descripcion:
            nivel = _nivel_codigo_nulo(tipo)
            hallazgos_list.append({
                'id': f'SER-001-{num_factura}-F{fila}',
                'documento': 'SER',
                'campo': 'Codigo servicio',
                'semaforo': nivel,
                'tipo_servicio': TIPO_DESC.get(tipo, tipo),
                'descripcion_item': descripcion or 'SIN DESCRIPCION',
                'valor': valor_total,
                'descripcion': (f'Tipo {tipo} ({TIPO_DESC.get(tipo, tipo)}) sin codigo ni descripcion. '
                               f'Fila {fila}.'),
                'recomendacion': _recomendacion_codigo_nulo(tipo),
                'riesgo_glosa': 'Alto'
            })
        elif tipo in ('1', '2') and is_zero_code(codigo) and descripcion:
            nivel = _nivel_codigo_nulo(tipo)
            hallazgos_list.append({
                'id': f'SER-001B-{num_factura}-F{fila}',
                'documento': 'SER',
                'campo': 'Codigo servicio',
                'semaforo': nivel,
                'tipo_servicio': TIPO_DESC.get(tipo, tipo),
                'descripcion_item': descripcion,
                'valor': valor_total,
                'descripcion': (f'Tipo {tipo} ({TIPO_DESC.get(tipo, tipo)}) con descripcion "{descripcion}" '
                               f'pero sin codigo. Fila {fila}.'),
                'recomendacion': _recomendacion_codigo_nulo(tipo),
                'riesgo_glosa': 'Alto'
            })

        # 2. Tipo 7: Material osteosintesis/implantes
        # Circ. 022/2023 (pre-mayo 2026) / Circ. 003/2026 (desde mayo 2026):
        # el campo código (campo 4) es VACÍO para tipo 7 — es correcto por norma.
        # Lo que SÍ se valida: que tenga descripción y que los soportes físicos sean adjuntados.
        if tipo == '7':
            desc_lower = descripcion.lower()
            es_osteo = any(p in desc_lower for p in PALABRAS_OSTEO)

            if not descripcion:
                # Tipo 7 sin descripción: aun así se puede radicar, pero es riesgo de glosa
                hallazgos_list.append({
                    'id': f'SER-007D-{num_factura}-F{fila}',
                    'documento': 'SER',
                    'campo': 'Material tipo 7 sin descripcion',
                    'semaforo': 'AMARILLO_ALTO',
                    'tipo_servicio': 'Material osteosintesis/implantes',
                    'descripcion_item': 'SIN DESCRIPCION',
                    'valor': valor_total,
                    'descripcion': (f'Material tipo 7 sin descripcion (${valor_total:,}). '
                                   f'El campo codigo vacío es correcto por norma (Circ. 022/2023), '
                                   f'pero la descripcion es necesaria para identificar el material. Fila {fila}.'),
                    'recomendacion': ('Agregar descripcion del material. '
                                     'Adjuntar sticker con lote/referencia e informe quirurgico.'),
                    'riesgo_glosa': 'Medio'
                })
            elif not es_osteo and descripcion:
                hallazgos_list.append({
                    'id': f'SER-007A-{num_factura}-F{fila}',
                    'documento': 'SER',
                    'campo': 'Clasificacion material tipo 7',
                    'semaforo': 'AMARILLO_ALTO',
                    'tipo_servicio': 'Material osteosintesis/implantes',
                    'descripcion_item': descripcion,
                    'valor': valor_total,
                    'descripcion': (f'Item tipo 7 con descripcion "{descripcion}" '
                                   f'no se reconoce como osteosintesis tipica. Fila {fila}.'),
                    'recomendacion': ('Verificar clasificacion. Si es material de osteosintesis, '
                                     'es obligatorio: sticker, lote, registro INVIMA, '
                                     'hoja de gasto y nota quirurgica.'),
                    'riesgo_glosa': 'Medio'
                })
            elif es_osteo:
                hallazgos_list.append({
                    'id': f'SER-007B-{num_factura}-F{fila}',
                    'documento': 'SER',
                    'campo': 'Material osteosintesis tipo 7 - Soportes obligatorios',
                    'semaforo': 'AMARILLO',
                    'tipo_servicio': 'Material osteosintesis/implantes',
                    'descripcion_item': descripcion,
                    'valor': valor_total,
                    'descripcion': (f'Material tipo 7: "{descripcion}" (${valor_total:,}). '
                                   f'Clasificado como osteosintesis. Verificar soportes.'),
                    'recomendacion': ('Por cada pieza OBLIGATORIO adjuntar: '
                                     '(1) Sticker con lote y referencia del fabricante, '
                                     '(2) Registro INVIMA vigente, '
                                     '(3) Hoja de gasto/consumo quirurgico, '
                                     '(4) Nota o informe quirurgico que mencione la pieza, '
                                     '(5) Factura del proveedor. '
                                     'ADRES puede glosar el 100% del valor sin estos soportes.'),
                    'riesgo_glosa': 'Medio'
                })

        # 3. Tipo 2: Consulta con codigo SOAT 39145
        if tipo == '2' and codigo == '39145':
            if cant != 1:
                hallazgos_list.append({
                    'id': f'SER-002-{num_factura}-F{fila}',
                    'documento': 'SER',
                    'campo': 'Cantidad consulta urgencias',
                    'semaforo': 'AMARILLO',
                    'tipo_servicio': 'Procedimientos',
                    'descripcion_item': f'Consulta urgencias SOAT 39145, cantidad={cant}',
                    'valor': valor_total,
                    'descripcion': f'Consulta urgencias (SOAT 39145) con cantidad {cant}. Esperado: 1.',
                    'recomendacion': 'Verificar si la cantidad de consultas es correcta.',
                    'riesgo_glosa': 'Medio'
                })

        # 4. Valor cero con tipo 1 o 2
        if tipo in ('1', '2') and valor_total == 0 and cant == 0:
            # Puede ser un procedimiento agrupador (cabecera de grupo) - no reportar
            pass
        elif tipo in ('1', '2') and valor_total == 0 and cant > 0:
            hallazgos_list.append({
                'id': f'SER-003-{num_factura}-F{fila}',
                'documento': 'SER',
                'campo': 'Valor cero',
                'semaforo': 'AMARILLO',
                'tipo_servicio': TIPO_DESC.get(tipo, tipo),
                'descripcion_item': descripcion or codigo,
                'valor': 0,
                'descripcion': f'Servicio tipo {tipo} con cantidad {cant} pero valor $0.',
                'recomendacion': 'Verificar si el valor es correcto o si es un item agrupador.',
                'riesgo_glosa': 'Medio'
            })

    # Resumen tipo 7
    tipo7_items = [s for s in servicios if s.get('tipo_servicio') == '7']
    total_tipo7 = sum(s.get('valor_total_reclamado', 0) for s in tipo7_items)

    semaforos = [h['semaforo'] for h in hallazgos_list]
    if 'ROJO' in semaforos:
        sem_global = 'ROJO'
    elif 'AMARILLO_ALTO' in semaforos:
        sem_global = 'AMARILLO_ALTO'
    elif 'AMARILLO' in semaforos:
        sem_global = 'AMARILLO'
    else:
        sem_global = 'VERDE'

    return {
        'semaforo': sem_global,
        'total_servicios': len(servicios),
        'tipo7_count': len(tipo7_items),
        'tipo7_total': total_tipo7,
        'servicios': servicios,
        'hallazgos': hallazgos_list
    }


def _nivel_codigo_nulo(tipo: str) -> str:
    return {
        '1': 'ROJO',
        '2': 'ROJO',
        '5': 'AMARILLO',
        '6': 'AMARILLO',
        '7': 'AMARILLO_ALTO'
    }.get(tipo, 'AMARILLO')


def _recomendacion_codigo_nulo(tipo: str) -> str:
    recomendaciones = {
        '1': 'Medicamento sin codigo CUM. Glosable. Asignar codigo CUM valido antes de radicar.',
        '2': 'Procedimiento sin codigo SOAT/CUPS. No radicar. Verificar manual tarifario.',
        '5': 'Suministro sin codigo. Agregar descripcion clara. Posible glosa.',
        '6': 'Elemento especial sin codigo. Verificar codificacion ADRES.',
        '7': 'Material osteosintesis sin codigo. Validar codigo real, INVIMA, lote, sticker.'
    }
    return recomendaciones.get(tipo, 'Verificar codificacion del item.')
