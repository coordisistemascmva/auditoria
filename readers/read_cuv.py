import json
from typing import Optional


def read_cuv(filepath: str) -> Optional[dict]:
    """
    Lee archivo CUV JSON y retorna estructura con resultado de validacion tecnica.
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception as e:
        return {"error": str(e), "filepath": filepath}

    # Campos principales
    result_state = data.get('ResultState', data.get('resultState', False))
    proceso_id = data.get('ProcesoId', data.get('procesoId', ''))
    num_factura = (data.get('NumFactura') or data.get('numFactura') or
                   data.get('NUM_FACTURA', ''))
    codigo_unico = data.get('CodigoUnicoValidacion', data.get('codigoUnicoValidacion', ''))
    fecha_radicacion = data.get('FechaRadicacion', data.get('fechaRadicacion', ''))
    resultados = data.get('ResultadosValidacion', data.get('resultadosValidacion', []))

    # Determinar semaforo CUV
    if result_state is True and (not resultados or resultados == [] or resultados is None):
        semaforo = 'VERDE'
        descripcion = 'CUV exitoso: validación técnica aprobada por ADRES'
        advertencia = ('CUV exitoso no garantiza ausencia de glosas ADRES, EPS '
                       'o aseguradora. Solo valida estructura técnica del RIPS.')
    elif result_state is True and resultados:
        semaforo = 'AMARILLO'
        descripcion = 'CUV aprobado pero con observaciones técnicas'
        advertencia = 'Revisar observaciones en ResultadosValidacion'
    else:
        semaforo = 'ROJO'
        descripcion = 'CUV rechazado o con errores de validación'
        advertencia = 'El RIPS no pasó la validación técnica ADRES. No radicar.'

    errores = []
    if resultados:
        for r in (resultados if isinstance(resultados, list) else [resultados]):
            errores.append({
                'codigo': r.get('Codigo', r.get('codigo', '')),
                'descripcion': r.get('Descripcion', r.get('descripcion', '')),
                'campo': r.get('Campo', r.get('campo', '')),
                'valor': r.get('Valor', r.get('valor', ''))
            })

    return {
        'num_factura': num_factura,
        'result_state': result_state,
        'proceso_id': proceso_id,
        'codigo_unico_validacion': codigo_unico,
        'fecha_radicacion': fecha_radicacion,
        'semaforo': semaforo,
        'descripcion': descripcion,
        'advertencia': advertencia,
        'errores': errores,
        'total_errores': len(errores),
        'datos_crudos': data
    }
