from normalizers.normalize_dates import date_before_or_equal, format_date_display


ESTADO_ASEGURAMIENTO = {
    '1': 'Asegurado EPS contributivo',
    '2': 'ADRES/SOAT - Accidente de transito',
    '3': 'Evento catastrofico',
    '4': 'No asegurado'
}

CONDICION_VICTIMA = {
    '1': 'Conductor',
    '2': 'Pasajero',
    '3': 'Peaton',
    '4': 'Ciclista',
    '5': 'Motociclista'
}

TIPO_ATENCION = {
    '1': 'Atencion inicial de urgencias',
    '2': 'Remision',
    '3': 'Control o seguimiento'
}


def validate_fur(fur_registro: dict, rips_data: dict, ser_data: dict,
                 xml_data: dict, num_factura: str) -> dict:
    """
    Valida coherencia del FUR con los demas documentos.
    """
    hallazgos = []

    if not fur_registro:
        return {
            'semaforo': 'AMARILLO',
            'hallazgos': [{
                'id': f'FUR-000-{num_factura}',
                'documento': 'FUR',
                'campo': 'Archivo FUR',
                'semaforo': 'AMARILLO',
                'descripcion': 'No se encontro registro FUR para esta factura',
                'recomendacion': 'Verificar si la factura requiere FUR (cuentas ADRES/SOAT)',
                'riesgo_glosa': 'Medio'
            }]
        }

    hallazgos_list = []

    # 1. Validar documento del paciente vs RIPS
    doc_fur = fur_registro.get('num_doc', '').strip()
    tipo_doc_fur = fur_registro.get('tipo_doc', '').strip()

    if rips_data and rips_data.get('pacientes'):
        for pac in rips_data['pacientes']:
            doc_rips = pac.get('num_doc', '').strip()
            if doc_fur and doc_rips and doc_fur != doc_rips:
                hallazgos_list.append({
                    'id': f'FUR-001-{num_factura}',
                    'documento': 'FUR vs RIPS',
                    'campo': 'Documento paciente',
                    'semaforo': 'ROJO',
                    'valor_fur': f'{tipo_doc_fur} {doc_fur}',
                    'valor_rips': f"{pac.get('tipo_doc','')} {doc_rips}",
                    'descripcion': f'Documento paciente en FUR ({doc_fur}) difiere del RIPS ({doc_rips})',
                    'recomendacion': 'Verificar y corregir documento. Causa de devolucion por ADRES.',
                    'riesgo_glosa': 'Alto'
                })
            elif doc_fur and doc_rips and doc_fur == doc_rips:
                hallazgos_list.append({
                    'id': f'FUR-001OK-{num_factura}',
                    'documento': 'FUR vs RIPS',
                    'campo': 'Documento paciente',
                    'semaforo': 'VERDE',
                    'valor_fur': f'{tipo_doc_fur} {doc_fur}',
                    'valor_rips': f"{pac.get('tipo_doc','')} {doc_rips}",
                    'descripcion': 'Documento paciente coincide entre FUR y RIPS',
                    'recomendacion': 'Sin accion requerida',
                    'riesgo_glosa': 'Bajo'
                })

    # 2. Validar estado de aseguramiento coherente con receptor XML
    estado = fur_registro.get('estado_aseguramiento', '')
    receptor_xml = xml_data.get('receptor_nombre', '') if xml_data else ''
    estado_desc = ESTADO_ASEGURAMIENTO.get(estado, f'Codigo {estado}')

    if estado == '2' and receptor_xml and 'ADRES' in receptor_xml.upper():
        hallazgos_list.append({
            'id': f'FUR-002-{num_factura}',
            'documento': 'FUR vs XML',
            'campo': 'Estado aseguramiento / Receptor',
            'semaforo': 'VERDE',
            'valor_fur': estado_desc,
            'valor_xml': receptor_xml,
            'descripcion': 'FUR indica ADRES/SOAT y XML se dirige a ADRES. Coherente.',
            'recomendacion': 'Sin accion requerida',
            'riesgo_glosa': 'Bajo'
        })
    elif estado == '1' and receptor_xml and 'ADRES' in receptor_xml.upper():
        hallazgos_list.append({
            'id': f'FUR-002-{num_factura}',
            'documento': 'FUR vs XML',
            'campo': 'Estado aseguramiento / Receptor',
            'semaforo': 'ROJO',
            'valor_fur': estado_desc,
            'valor_xml': receptor_xml,
            'descripcion': 'FUR indica paciente EPS (estado 1) pero XML va dirigido a ADRES. Incoherente.',
            'recomendacion': 'Revisar estado de aseguramiento en FUR o destino de la factura.',
            'riesgo_glosa': 'Alto'
        })

    # 3. Validar numero SIRAS
    siras = fur_registro.get('numero_siras', '').strip()
    if not siras or siras == '0':
        hallazgos_list.append({
            'id': f'FUR-003-{num_factura}',
            'documento': 'FUR',
            'campo': 'Numero SIRAS',
            'semaforo': 'ROJO',
            'valor_fur': siras or 'VACIO',
            'descripcion': 'Numero SIRAS vacio o cero. Obligatorio para reclamaciones ADRES.',
            'recomendacion': 'Obtener numero SIRAS antes de radicar.',
            'riesgo_glosa': 'Alto'
        })
    else:
        hallazgos_list.append({
            'id': f'FUR-003-{num_factura}',
            'documento': 'FUR',
            'campo': 'Numero SIRAS',
            'semaforo': 'VERDE',
            'valor_fur': siras,
            'descripcion': f'Numero SIRAS registrado: {siras}',
            'recomendacion': 'Sin accion requerida',
            'riesgo_glosa': 'Bajo'
        })

    # 5. Condicion de la victima
    condicion = fur_registro.get('condicion_victima', '')
    condicion_desc = CONDICION_VICTIMA.get(condicion, f'Codigo {condicion}')
    hallazgos_list.append({
        'id': f'FUR-005-{num_factura}',
        'documento': 'FUR',
        'campo': 'Condicion victima',
        'semaforo': 'VERDE',
        'valor_fur': condicion_desc,
        'descripcion': f'Condicion de la victima registrada: {condicion_desc}',
        'recomendacion': 'Verificar coherencia con diagnostico y naturaleza del accidente.',
        'riesgo_glosa': 'Bajo'
    })

    # Semaforo global FUR
    semaforos = [h['semaforo'] for h in hallazgos_list]
    if 'ROJO' in semaforos:
        sem_global = 'ROJO'
    elif 'AMARILLO' in semaforos:
        sem_global = 'AMARILLO'
    else:
        sem_global = 'VERDE'

    return {
        'semaforo': sem_global,
        'datos_fur': fur_registro,
        'estado_aseguramiento_desc': estado_desc,
        'condicion_victima_desc': condicion_desc,
        'hallazgos': hallazgos_list
    }
