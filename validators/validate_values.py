from normalizers.normalize_values import normalize_currency, compare_all_values


TOLERANCIA = 100.0


def validate_values(rips_data: dict, xml_data: dict, ser_data: dict,
                    fur_data: dict = None, pdf_data: dict = None,
                    num_factura: str = '') -> dict:
    """
    Valida y compara totales entre todos los documentos disponibles.
    Evita falsos positivos: solo reporta diferencia si supera tolerancia.
    """
    hallazgos = []
    valores = {}

    # Recolectar valores disponibles
    if rips_data and 'totales' in rips_data:
        valores['RIPS'] = rips_data['totales']['total']

    if xml_data and xml_data.get('total_calculado'):
        valores['XML/FEV'] = xml_data['total_calculado']
    elif xml_data and xml_data.get('payable_amount'):
        valores['XML/FEV'] = xml_data['payable_amount']

    if ser_data:
        get_total = ser_data.get('get_total_factura')
        if callable(get_total):
            t = get_total(num_factura)
            total_ser = t.get('total_reclamado', 0)
        else:
            total_ser = 0
            for fac, totales in ser_data.get('totales_por_factura', {}).items():
                if fac.upper() == num_factura.upper():
                    total_ser = totales.get('total_reclamado', 0)
        if total_ser > 0:
            valores['SER'] = total_ser

    if pdf_data and pdf_data.get('total') and pdf_data['total'] > 0:
        valores['Factura_PDF'] = pdf_data['total']

    if fur_data:
        get_by = fur_data.get('get_by_factura')
        fur_reg = get_by(num_factura) if callable(get_by) else None
        if fur_reg and fur_reg.get('valor_reclamado', 0) > 0:
            valores['FUR'] = fur_reg['valor_reclamado']

    resultado = compare_all_values(valores, tolerance=TOLERANCIA)
    resultado['valores_raw'] = valores

    # Generar hallazgos
    if resultado['semaforo_global'] == 'VERDE':
        hallazgos.append({
            'id': f'VAL-001-{num_factura}',
            'documento': 'Cruce de valores',
            'campo': 'Total factura',
            'semaforo': 'VERDE',
            'descripcion': f'Todos los documentos concuerdan en el valor total: ${list(valores.values())[0]:,.0f}',
            'recomendacion': 'Sin accion requerida',
            'riesgo_glosa': 'Bajo'
        })
    elif resultado['semaforo_global'] == 'AMARILLO':
        hallazgos.append({
            'id': f'VAL-002-{num_factura}',
            'documento': 'Cruce de valores',
            'campo': 'Total factura',
            'semaforo': 'AMARILLO',
            'descripcion': (f'Diferencia <= $100 entre documentos. '
                           f'Posible redondeo. Valores: {valores}'),
            'recomendacion': 'Verificar si la diferencia es por redondeo. Probable aprobacion.',
            'riesgo_glosa': 'Bajo'
        })
    else:
        ref = list(valores.values())[0] if valores else 0
        for detalle in resultado.get('detalles', []):
            if detalle['semaforo'] == 'ROJO':
                hallazgos.append({
                    'id': f'VAL-003-{num_factura}',
                    'documento': detalle['documento'],
                    'campo': 'Total factura',
                    'semaforo': 'ROJO',
                    'descripcion': (f"Diferencia de ${abs(detalle['diferencia_vs_referencia']):,.0f} "
                                   f"entre documentos. {detalle['documento']}: ${detalle['monto']:,.0f} "
                                   f"vs referencia: ${ref:,.0f}"),
                    'recomendacion': 'Corregir diferencia de valor antes de radicar. Causa de glosa segura.',
                    'riesgo_glosa': 'Alto'
                })

    return {
        'valores': valores,
        'semaforo': resultado['semaforo_global'],
        'detalles': resultado.get('detalles', []),
        'hallazgos': hallazgos
    }
