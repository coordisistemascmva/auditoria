"""
Validacion de dispositivos medicos, suministros y osteosintesis (tipo 5 y 7 en SER).
"""
import json
from pathlib import Path
from normalizers.normalize_codes import is_zero_code


def _load_clasificaciones():
    config_path = Path(__file__).parent.parent / 'config' / 'clasificaciones_tecnologias.json'
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


PALABRAS_OSTEO = [
    'clavo', 'placa', 'tornillo', 'tutor', 'fijador', 'barra', 'rotula',
    'shanz', 'steinmann', 'rush', 'osteosintesis', 'implante', 'injerto oseo',
    'enclavado', 'enclavijamiento', 'pin'
]

PALABRAS_IMPLANTABLE = ['malla', 'protesis', 'implante', 'endoprotesis', 'stent', 'valvula']


def validate_devices(ser_data: dict, rips_data: dict, num_factura: str) -> dict:
    """
    Valida dispositivos medicos tipo 5 (suministros) y tipo 7 (osteosintesis) en SER.
    """
    hallazgos = []

    if not ser_data:
        return {'semaforo': 'VERDE', 'hallazgos': []}

    get_svcs = ser_data.get('get_servicios_factura')
    servicios = get_svcs(num_factura) if callable(get_svcs) else []

    tipo5 = [s for s in servicios if s.get('tipo_servicio') == '5']
    tipo7 = [s for s in servicios if s.get('tipo_servicio') == '7']

    # Validar tipo 5 (suministros)
    for svc in tipo5:
        desc = (svc.get('descripcion') or '').strip()
        codigo = svc.get('codigo', '')
        valor = svc.get('valor_total_reclamado', 0)
        fila = svc.get('fila', '')

        if not desc:
            hallazgos.append({
                'id': f'DEV-001-{num_factura}-F{fila}',
                'documento': 'SER',
                'campo': 'Suministro tipo 5',
                'semaforo': 'AMARILLO',
                'descripcion_item': 'SIN DESCRIPCION',
                'valor': valor,
                'descripcion': f'Suministro tipo 5 sin descripcion. Fila {fila}.',
                'recomendacion': 'Agregar descripcion del dispositivo/suministro.',
                'riesgo_glosa': 'Medio'
            })
        else:
            # Verificar si parece osteosintesis clasificado como tipo 5
            desc_lower = desc.lower()
            if any(p in desc_lower for p in PALABRAS_OSTEO):
                hallazgos.append({
                    'id': f'DEV-002-{num_factura}-F{fila}',
                    'documento': 'SER',
                    'campo': 'Clasificacion erronea',
                    'semaforo': 'ROJO',
                    'descripcion_item': desc,
                    'valor': valor,
                    'descripcion': (f'"{desc}" clasificado como tipo 5 (suministro) pero '
                                   f'parece ser material de osteosintesis. Deberia ser tipo 7.'),
                    'recomendacion': 'Reclasificar como tipo 7. ADRES puede glosar por clasificacion incorrecta.',
                    'riesgo_glosa': 'Alto'
                })
            elif any(p in desc_lower for p in PALABRAS_IMPLANTABLE):
                hallazgos.append({
                    'id': f'DEV-003-{num_factura}-F{fila}',
                    'documento': 'SER',
                    'campo': 'Dispositivo implantable como tipo 5',
                    'semaforo': 'AMARILLO_ALTO',
                    'descripcion_item': desc,
                    'valor': valor,
                    'descripcion': (f'"{desc}" clasificado como tipo 5 pero puede ser '
                                   f'dispositivo implantable. Verificar clasificacion.'),
                    'recomendacion': 'Verificar si debe ser tipo 7 (implantable) o tipo 5.',
                    'riesgo_glosa': 'Medio'
                })

    # Validar tipo 7 (osteosintesis)
    for svc in tipo7:
        desc = (svc.get('descripcion') or '').strip()
        codigo = svc.get('codigo', '')
        valor = svc.get('valor_total_reclamado', 0)
        valor_unit = svc.get('valor_unitario_facturado', 0)
        cant = svc.get('cantidad', 0)
        fila = svc.get('fila', '')

        # Codigo 0 en material alto costo
        if is_zero_code(codigo):
            hallazgos.append({
                'id': f'DEV-007A-{num_factura}-F{fila}',
                'documento': 'SER',
                'campo': 'Material tipo 7 sin codigo',
                'semaforo': 'AMARILLO_ALTO',
                'descripcion_item': desc or 'SIN DESCRIPCION',
                'valor': valor,
                'descripcion': (f'Material osteosintesis/implante "{desc}" con codigo vacio/cero. '
                               f'Fila {fila}. Valor: ${valor:,}'),
                'recomendacion': ('Validar codigo real del material, registro INVIMA, lote, '
                                 'referencia, sticker, hoja de gasto y factura de proveedor. '
                                 'Si no hay soporte, clasificar como ROJO.'),
                'riesgo_glosa': 'Alto'
            })
        else:
            # Tiene codigo pero igual requiere soporte
            hallazgos.append({
                'id': f'DEV-007B-{num_factura}-F{fila}',
                'documento': 'SER',
                'campo': 'Material tipo 7 con codigo',
                'semaforo': 'AMARILLO',
                'descripcion_item': desc or codigo,
                'valor': valor,
                'descripcion': (f'Material tipo 7: "{desc}" (codigo: {codigo}), '
                               f'cant={cant}, val=${valor:,}. '
                               f'Requiere soporte documental completo.'),
                'recomendacion': 'Verificar: sticker, lote, referencia, registro INVIMA, hoja de gasto, nota quirurgica.',
                'riesgo_glosa': 'Medio'
            })

    if not tipo5 and not tipo7:
        return {'semaforo': 'VERDE', 'hallazgos': hallazgos,
                'tipo5_count': 0, 'tipo7_count': 0}

    semaforos = [h['semaforo'] for h in hallazgos]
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
        'tipo5_count': len(tipo5),
        'tipo7_count': len(tipo7),
        'tipo7_total': sum(s.get('valor_total_reclamado', 0) for s in tipo7),
        'hallazgos': hallazgos
    }
