def validate_coverage(rips_data: dict, xml_data: dict, fur_registro: dict,
                      pdf_data: dict, num_factura: str) -> dict:
    """
    Valida coherencia de cobertura, plan y pagador entre documentos.
    """
    hallazgos = []

    receptor_xml = xml_data.get('receptor_nombre', '') if xml_data else ''
    receptor_nit = xml_data.get('receptor_nit', '') if xml_data else ''
    estado_fur = fur_registro.get('estado_aseguramiento', '') if fur_registro else ''
    cobertura_xml = xml_data.get('cobertura', '') if xml_data else ''
    tipo_usuario_rips = ''

    if rips_data and rips_data.get('pacientes'):
        tipo_usuario_rips = rips_data['pacientes'][0].get('tipo_usuario', '')

    # Determinar pagador esperado
    pagador_xml = ''
    if receptor_xml:
        if 'ADRES' in receptor_xml.upper():
            pagador_xml = 'ADRES'
        elif 'EPS' in receptor_xml.upper() or 'SALUD' in receptor_xml.upper():
            pagador_xml = 'EPS'
        else:
            pagador_xml = receptor_xml

    # Coherencia FUR <-> XML
    if estado_fur == '2' and pagador_xml == 'ADRES':
        hallazgos.append({
            'id': f'COB-001-{num_factura}',
            'documento': 'FUR vs XML',
            'campo': 'Cobertura/Pagador',
            'semaforo': 'VERDE',
            'descripcion': (f'FUR indica ADRES/SOAT (estado 2) y XML se dirige a ADRES. '
                           f'Cobertura coherente.'),
            'recomendacion': 'Sin accion requerida.',
            'riesgo_glosa': 'Bajo'
        })
    elif estado_fur and pagador_xml and estado_fur != '2' and pagador_xml == 'ADRES':
        hallazgos.append({
            'id': f'COB-001-{num_factura}',
            'documento': 'FUR vs XML',
            'campo': 'Cobertura/Pagador',
            'semaforo': 'AMARILLO',
            'descripcion': (f'FUR indica estado aseguramiento {estado_fur} pero '
                           f'XML va a ADRES. Verificar cobertura correcta.'),
            'recomendacion': 'Revisar estado de aseguramiento en FUR y destino del XML.',
            'riesgo_glosa': 'Medio'
        })

    # Tipo usuario RIPS
    tipo_usuario_desc = {
        '10': 'No afiliado',
        '11': 'Contributivo activo',
        '12': 'Accidente de transito',
        '13': 'Accidente de trabajo',
        '14': 'Subsidiado',
        '15': 'Vinculado',
        '16': 'Particular',
        '17': 'Desplazado',
        '18': 'Otra',
        '34': 'Subsidiado ARS'
    }

    tu_desc = tipo_usuario_desc.get(tipo_usuario_rips, f'Tipo {tipo_usuario_rips}')

    if tipo_usuario_rips == '12' and pagador_xml == 'ADRES':
        hallazgos.append({
            'id': f'COB-002-{num_factura}',
            'documento': 'RIPS vs XML',
            'campo': 'Tipo usuario / Pagador',
            'semaforo': 'VERDE',
            'descripcion': f'RIPS tipo usuario 12 (accidente transito) y XML a ADRES. Coherente.',
            'recomendacion': 'Sin accion requerida.',
            'riesgo_glosa': 'Bajo'
        })
    elif tipo_usuario_rips and pagador_xml:
        hallazgos.append({
            'id': f'COB-002-{num_factura}',
            'documento': 'RIPS vs XML',
            'campo': 'Tipo usuario / Pagador',
            'semaforo': 'AMARILLO',
            'descripcion': (f'RIPS tipo usuario: {tu_desc} ({tipo_usuario_rips}). '
                           f'Pagador XML: {pagador_xml}. Verificar coherencia.'),
            'recomendacion': 'Confirmar que tipo de usuario RIPS corresponde al pagador.',
            'riesgo_glosa': 'Medio'
        })

    semaforos = [h['semaforo'] for h in hallazgos]
    if 'ROJO' in semaforos:
        sem = 'ROJO'
    elif 'AMARILLO' in semaforos:
        sem = 'AMARILLO'
    else:
        sem = 'VERDE'

    return {
        'semaforo': sem,
        'pagador_identificado': pagador_xml,
        'receptor_xml': receptor_xml,
        'tipo_usuario_rips': tipo_usuario_rips,
        'tipo_usuario_desc': tu_desc,
        'estado_aseguramiento_fur': estado_fur,
        'hallazgos': hallazgos
    }
