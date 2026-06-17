"""
Valida procedimientos/servicios CUPS vs tarifa SOAT (via Super homologador) o contrato EPS.

Lógica por tipo de entidad:
  EPS_CONTRATADA    → CUPS en RIPS/XML; valida contra contrato + reporta tipo homologación
  EPS_SIN_CONTRATO  → CUPS en RIPS/XML; reporta tipo homologación (1:1, 1:N, SIN_HOMOLOGACION)
  ASEGURADORA       → homologador CUPS→SOAT; cruza código SOAT con XML y FURIPS2
  ADRES             → igual que ASEGURADORA

Semáforos EPS:
  VERDE         → CUPS en XML, homologación 1:1 (o en contrato dentro de tolerancia)
  AMARILLO      → CUPS en XML, no encontrado en Superhomologador / tarifa UVB
  AMARILLO_ALTO → CUPS en XML, homologación 1:N o SIN_HOMOLOGACION
  ROJO          → CUPS en RIPS no encontrado en XML / diferencia de valor >10%

Semáforos ASEGURADORA/ADRES:
  VERDE         → SOAT coincide en XML y FURIPS2, valor dentro de tolerancia
  AMARILLO      → valor difiere ≤10% o tarifa UVB
  AMARILLO_ALTO → homologación 1:N o SOAT no coincide entre documentos
  ROJO          → SOAT incorrecto o diferencia >10%

Fuentes de valor de referencia (en orden de prioridad):
  1. Superhomologador  Valor_Total_2026
  2. Manual Tarifario SOAT  Valor_Total
"""

_ES_EPS          = {'EPS_CONTRATADA', 'EPS_SIN_CONTRATO'}
_TIPOS_CON_FURIPS = {'ASEGURADORA', 'ADRES'}
_TOL_PCT = 0.10


def validate_cups_soat(rips_data: dict, xml_data: dict, ser_data: dict,
                        homologador_data: dict, contrato_data: dict,
                        tipo_entidad: str, num_factura: str,
                        manual_tarifario_data: dict = None) -> dict:
    """Valida procedimientos del RIPS. Retorna dict con 'semaforo', 'hallazgos', 'tabla'."""
    hallazgos = []
    tabla     = []

    if not rips_data or rips_data.get('error'):
        return {'semaforo': 'VERDE', 'hallazgos': [], 'tabla': []}

    procedimientos = rips_data.get('servicios', {}).get('procedimientos', [])
    if not procedimientos:
        return {'semaforo': 'VERDE', 'hallazgos': [], 'tabla': []}

    # Índice XML por código (CUPS para EPS, SOAT para Aseguradora/ADRES)
    xml_por_codigo: dict[str, list] = {}
    if xml_data and not xml_data.get('error'):
        for ln in xml_data.get('lineas', []):
            cod = str(ln.get('codigo', '') or '').strip()
            if cod:
                xml_por_codigo.setdefault(cod, []).append(ln)

    # Índice FURIPS2 tipo 2 por código SOAT (solo Aseguradora/ADRES)
    fur_por_soat: dict[str, list] = {}
    if ser_data and tipo_entidad in _TIPOS_CON_FURIPS:
        get_svcs = ser_data.get('get_servicios_factura')
        if callable(get_svcs):
            for svc in get_svcs(num_factura):
                if svc.get('tipo_servicio') == '2':
                    cod = str(svc.get('codigo', '') or '').strip()
                    if cod:
                        fur_por_soat.setdefault(cod, []).append(svc)

    buscar_cups = (homologador_data or {}).get('buscar_cups')
    buscar_cod  = (contrato_data or {}).get('buscar_codigo')
    buscar_soat = (manual_tarifario_data or {}).get('buscar_soat')

    for proc in procedimientos:
        cups    = str(proc.get('codigo', '') or proc.get('codProcedimiento', '')).strip()
        consec  = proc.get('consecutivo')
        vr_rips = float(proc.get('valor', 0) or 0)
        fecha_p = proc.get('fecha', '')

        if not cups:
            continue

        if tipo_entidad in _ES_EPS:
            _procesar_eps(cups, consec, vr_rips, fecha_p, num_factura,
                          xml_por_codigo, buscar_cups, buscar_cod,
                          tipo_entidad, hallazgos, tabla)
        else:
            _procesar_soat(cups, consec, vr_rips, fecha_p, num_factura,
                           xml_por_codigo, fur_por_soat,
                           buscar_cups, buscar_cod, buscar_soat,
                           tipo_entidad, hallazgos, tabla)

    sems = [h['semaforo'] for h in hallazgos]
    if 'ROJO' in sems:
        sem_global = 'ROJO'
    elif 'AMARILLO_ALTO' in sems:
        sem_global = 'AMARILLO_ALTO'
    elif 'AMARILLO' in sems:
        sem_global = 'AMARILLO'
    else:
        sem_global = 'VERDE'

    return {'semaforo': sem_global, 'hallazgos': hallazgos, 'tabla': tabla}


# ─── EPS: CUPS en todos los documentos ───────────────────────────────────────

def _procesar_eps(cups, consec, vr_rips, fecha_p, num_factura,
                  xml_por_codigo, buscar_cups, buscar_cod,
                  tipo_entidad, hallazgos, tabla):
    """Lógica EPS: CUPS igual en RIPS y XML; reporta tipo de homologación."""

    # 1. EPS_CONTRATADA: validar valor contra contrato
    en_contrato = False
    if tipo_entidad == 'EPS_CONTRATADA' and callable(buscar_cod):
        item_c = buscar_cod(cups)
        if item_c:
            _validar_contra_contrato(cups, consec, vr_rips, item_c, num_factura,
                                     hallazgos, tabla)
            en_contrato = True
        else:
            hallazgos.append({
                'id':            f'CUPS-EPS-C00-{num_factura}-C{consec}',
                'documento':     'Contrato EPS',
                'campo':         'CUPS — contrato EMSSANAR',
                'semaforo':      'AMARILLO',
                'descripcion':   f'CUPS {cups} no encontrado en contrato EMSSANAR. '
                                 f'Se valida por Superhomologador.',
                'recomendacion': 'Verificar si el procedimiento es contratado o por fuera de contrato.',
                'riesgo_glosa':  'Medio',
            })

    # 2. Verificar CUPS en XML (para EPS el XML también usa CUPS)
    xml_matches = xml_por_codigo.get(cups, [])
    vr_xml = vr_rips
    if xml_matches:
        xm = xml_matches[0]
        unit_xml  = xm.get('valor_unit', 0) or 0
        total_xml = xm.get('valor', vr_rips) or vr_rips
        cant_xml  = xm.get('cantidad', 1) or 1
        vr_xml = unit_xml if unit_xml > 0 else round(total_xml / cant_xml, 2)
    else:
        hallazgos.append({
            'id':            f'CUPS-EPS-001-{num_factura}-C{consec}',
            'documento':     'RIPS / Factura Electrónica XML',
            'campo':         'CUPS — consistencia entre documentos',
            'semaforo':      'ROJO',
            'descripcion':   f'CUPS {cups} presente en RIPS pero NO encontrado en '
                             f'Factura Electrónica (XML).',
            'recomendacion': 'Verificar que el código CUPS esté correctamente registrado '
                             'en la factura electrónica.',
            'riesgo_glosa':  'Alto',
        })
        tabla.append(_fila_tabla(
            num_factura, cups, '', '', '', consec, vr_rips, 0, 0,
            None, None, 'NO ENCONTRADO', '',
            'ROJO', f'CUPS {cups} ausente en XML', 'EPS — CUPS vs XML'
        ))

    # 3. Superhomologador: tipo de homologación
    hom = buscar_cups(cups) if callable(buscar_cups) else None
    desc_cups = hom.get('descripcion_cups', '') if hom else ''

    if hom is None:
        if not en_contrato:
            hallazgos.append({
                'id':            f'CUPS-EPS-002-{num_factura}-C{consec}',
                'documento':     'Superhomologador',
                'campo':         'CUPS — homologación SOAT',
                'semaforo':      'AMARILLO',
                'descripcion':   f'CUPS {cups} no encontrado en Superhomologador.',
                'recomendacion': 'Verificar si el código CUPS es correcto o actualizar el '
                                 'Superhomologador.',
                'riesgo_glosa':  'Bajo',
            })
        return

    clasificacion = hom.get('clasificacion', '')

    if clasificacion == 'SIN_SOAT':
        hallazgos.append({
            'id':            f'CUPS-EPS-003-{num_factura}-C{consec}',
            'documento':     'Superhomologador',
            'campo':         'CUPS — homologación SOAT',
            'semaforo':      'AMARILLO_ALTO',
            'descripcion':   f'CUPS {cups} ({desc_cups}): SIN homologación directa a SOAT.',
            'recomendacion': 'Aplica tarifa institucional. Verificar reconocimiento con la EPS.',
            'riesgo_glosa':  'Medio',
        })
    elif clasificacion == '1 A MUCHOS':
        opts = ', '.join(hom.get('soat_opciones', []))
        hallazgos.append({
            'id':            f'CUPS-EPS-004-{num_factura}-C{consec}',
            'documento':     'Superhomologador',
            'campo':         'CUPS — homologación SOAT',
            'semaforo':      'AMARILLO_ALTO',
            'descripcion':   f'CUPS {cups} ({desc_cups}): homologación 1 a MUCHOS. '
                             f'Códigos SOAT posibles: {opts}.',
            'recomendacion': 'Determinar cuál código SOAT aplica según la prestación realizada.',
            'riesgo_glosa':  'Medio',
        })
    else:
        # 1:1 — homologación directa, agregar a tabla como VERDE
        soat_esp = hom.get('codigo_soat', '')
        desc_soat = hom.get('descripcion_soat', '')
        tabla.append(_fila_tabla(
            num_factura, cups, desc_cups, soat_esp, desc_soat,
            consec, vr_rips, vr_xml, 0, None, None, 'N/A (EPS)', '',
            'VERDE' if xml_matches else 'ROJO',
            f'Homologación 1:1 → SOAT {soat_esp}' + (
                '' if xml_matches else ' | CUPS ausente en XML'
            ),
            'EPS — 1:1'
        ))


# ─── ASEGURADORA/ADRES: CUPS→SOAT via homologador ────────────────────────────

def _procesar_soat(cups, consec, vr_rips, fecha_p, num_factura,
                   xml_por_codigo, fur_por_soat,
                   buscar_cups, buscar_cod, buscar_soat,
                   tipo_entidad, hallazgos, tabla):
    """Lógica Aseguradora/ADRES: CUPS→SOAT via homologador, cruza XML y FURIPS2."""

    hom = buscar_cups(cups) if callable(buscar_cups) else None
    if hom is None:
        _agregar(hallazgos, tabla, num_factura, cups, consec, vr_rips,
                 fecha_p, 'CUPS-004', 'AMARILLO',
                 f'CUPS {cups} no encontrado en Super homologador.',
                 'Verificar código CUPS. Si es correcto, el homologador puede estar desactualizado.',
                 soat_esperado='', soat_xml='', soat_fur='',
                 valor_ref=None, tipo_val='Super homologador')
        return

    clasificacion = hom.get('clasificacion', '')

    if clasificacion == 'SIN_SOAT':
        _agregar(hallazgos, tabla, num_factura, cups, consec, vr_rips,
                 fecha_p, 'CUPS-003', 'AMARILLO_ALTO',
                 f'CUPS {cups} no tiene homologación directa a SOAT.',
                 'Aplica tarifa institucional. Verificar con aseguradora.',
                 soat_esperado='SIN HOMOLOGACIÓN', soat_xml='', soat_fur='',
                 valor_ref=None, tipo_val='Tarifa institucional',
                 desc_cups=hom.get('descripcion_cups', ''))
        return

    if clasificacion == '1 A MUCHOS':
        opts = ', '.join(hom.get('soat_opciones', []))
        _agregar(hallazgos, tabla, num_factura, cups, consec, vr_rips,
                 fecha_p, 'CUPS-002', 'AMARILLO_ALTO',
                 f'CUPS {cups} tiene múltiples SOAT posibles: {opts}',
                 'Revisar cual código SOAT aplica según la prestación realizada.',
                 soat_esperado='MÚLTIPLES', soat_xml='', soat_fur='',
                 valor_ref=None, tipo_val='1 a MUCHOS',
                 desc_cups=hom.get('descripcion_cups', ''))
        return

    # '1 A 1'
    soat_esperado = hom.get('codigo_soat', '')
    valor_ref     = hom.get('valor_total_2026')
    desc_cups     = hom.get('descripcion_cups', '')
    desc_soat     = hom.get('descripcion_soat', '')

    valor_manual = None
    if callable(buscar_soat) and soat_esperado:
        mt = buscar_soat(soat_esperado)
        if mt:
            valor_manual = mt.get('valor_total')
            if not desc_soat and mt.get('descripcion'):
                desc_soat = mt.get('descripcion', '')

    valor_ref_efectivo = valor_ref if valor_ref is not None else valor_manual

    soat_xml = ''
    vr_xml   = vr_rips
    if soat_esperado:
        xml_matches = xml_por_codigo.get(soat_esperado, [])
        if xml_matches:
            soat_xml = soat_esperado
            xm = xml_matches[0]
            unit_xml  = xm.get('valor_unit', 0) or 0
            total_xml = xm.get('valor', vr_rips) or vr_rips
            cant_xml  = xm.get('cantidad', 1) or 1
            vr_xml = unit_xml if unit_xml > 0 else round(total_xml / cant_xml, 2)
        else:
            soat_xml = 'NO ENCONTRADO'

    soat_fur = ''
    vr_fur   = 0
    if tipo_entidad in _TIPOS_CON_FURIPS and soat_esperado:
        fur_matches = fur_por_soat.get(soat_esperado, [])
        if fur_matches:
            soat_fur = soat_esperado
            vr_fur   = fur_matches[0].get('valor_unitario_facturado', 0)
        elif fur_por_soat:
            soat_fur = 'NO ENCONTRADO'

    sem, obs, rec = _evaluar(
        cups, soat_esperado, soat_xml, soat_fur, vr_xml, valor_ref_efectivo,
        tipo_entidad, valor_ref is None and valor_manual is not None
    )

    if sem != 'VERDE':
        _agregar(hallazgos, tabla, num_factura, cups, consec, vr_rips,
                 fecha_p, 'CUPS-001', sem, obs, rec,
                 soat_esperado=soat_esperado, soat_xml=soat_xml, soat_fur=soat_fur,
                 valor_ref=valor_ref_efectivo, tipo_val='Homologador 1:1',
                 desc_cups=desc_cups, desc_soat=desc_soat,
                 vr_xml=vr_xml, vr_fur=vr_fur, valor_manual=valor_manual)
    else:
        tabla.append(_fila_tabla(
            num_factura, cups, desc_cups, soat_esperado, desc_soat,
            consec, vr_rips, vr_xml, vr_fur, valor_ref_efectivo, valor_manual,
            soat_xml, soat_fur,
            'VERDE', 'OK — SOAT coincide' + (
                '' if valor_ref_efectivo else ' (tarifa UVB — no comparada)'
            ), '1:1'
        ))


# ─── helpers internos ────────────────────────────────────────────────────────

def _evaluar(cups, soat_esp, soat_xml, soat_fur, vr_xml, valor_ref,
             tipo_entidad, usar_manual=False):
    """Devuelve (semaforo, descripcion, recomendacion)."""
    fuente_val = 'Manual Tarifario SOAT' if usar_manual else 'tarifa SOAT 2026'

    # 1. Verificar concordancia de códigos SOAT
    if soat_xml == 'NO ENCONTRADO' and soat_fur == 'NO ENCONTRADO':
        return ('ROJO',
                f'CUPS {cups} → SOAT {soat_esp}: no encontrado en XML ni en FURIPS2.',
                'Verificar que el codigo SOAT este correctamente registrado en la factura y FURIPS2.')

    if soat_xml == 'NO ENCONTRADO':
        return ('ROJO',
                f'CUPS {cups} → SOAT {soat_esp} no encontrado en XML. '
                f'Revisar codificacion de la linea en la factura electronica.',
                'Corregir codigo SOAT en la factura electronica XML.')

    if soat_fur == 'NO ENCONTRADO':
        return ('ROJO',
                f'CUPS {cups} → SOAT {soat_esp} no encontrado en FURIPS2 campo 4.',
                'Corregir codigo SOAT en FURIPS2 campo 4 antes de radicar.')

    # 2. Verificar valor si hay referencia
    if valor_ref is None:
        return ('AMARILLO',
                f'CUPS {cups} → SOAT {soat_esp} correcto. '
                f'Tarifa basada en UVB — valor no comparado automáticamente.',
                'Verificar manualmente el valor según tarifa UVB vigente.')

    if valor_ref == 0:
        return ('AMARILLO',
                f'CUPS {cups} → SOAT {soat_esp} correcto. '
                f'Valor referencia $0 en {fuente_val}.',
                'Revisar si el procedimiento tiene tarifa definida.')

    diff   = abs(vr_xml - valor_ref)
    pct    = diff / valor_ref
    diff_s = f'${vr_xml:,.0f} cobrado vs ${valor_ref:,.0f} {fuente_val}'

    if diff <= 1:
        return ('VERDE', f'SOAT {soat_esp} correcto. Valor coincide ({diff_s}).', '')

    if pct <= _TOL_PCT:
        return ('AMARILLO',
                f'CUPS {cups} → SOAT {soat_esp}: diferencia {pct*100:.1f}% ({diff_s}).',
                f'Diferencia menor al 10% — verificar si aplica ajuste de tarifa.')

    return ('ROJO',
            f'CUPS {cups} → SOAT {soat_esp}: diferencia {pct*100:.1f}% ({diff_s}).',
            f'Ajustar valor a {fuente_val}: ${valor_ref:,.0f} por unidad.')


def _validar_contra_contrato(cups, consec, vr_rips, item_c, num_factura, hallazgos, tabla):
    nombre    = item_c.get('nombre', cups)
    val_cont  = float(item_c.get('valor_contratado', 0) or 0)
    tipo_tec  = item_c.get('tipo_tecnologia', '')

    diff = abs(vr_rips - val_cont)
    pct  = diff / val_cont if val_cont else 1.0

    if diff <= 1:
        sem = 'VERDE'
        obs = f'Valor coincide con contrato EMSSANAR ({tipo_tec})'
        rec = ''
    elif pct <= _TOL_PCT:
        sem = 'AMARILLO'
        obs = f'Diferencia {pct*100:.1f}% vs contrato EMSSANAR: ${vr_rips:,.0f} cobrado / ${val_cont:,.0f} contratado'
        rec = 'Verificar si aplica algún ajuste de tarifa contractual.'
    else:
        sem = 'ROJO'
        obs = f'Diferencia {pct*100:.1f}% vs contrato EMSSANAR: ${vr_rips:,.0f} cobrado / ${val_cont:,.0f} contratado'
        rec = f'Ajustar a valor contratado: ${val_cont:,.0f}. No radicar con diferencia mayor al 10%.'

    tabla.append(_fila_tabla(
        num_factura, cups, nombre, '-', '-',
        consec, vr_rips, vr_rips, 0, val_cont, None,
        '', '',
        sem, obs, f'Contrato EPS ({tipo_tec})'
    ))
    if sem != 'VERDE':
        hallazgos.append({
            'id':            f'CUPS-C01-{num_factura}-C{consec}',
            'documento':     'RIPS/CONTRATO',
            'campo':         'Valor procedimiento vs contrato EPS',
            'semaforo':      sem,
            'descripcion':   obs,
            'recomendacion': rec,
            'riesgo_glosa':  'Alto' if sem == 'ROJO' else 'Medio',
        })


def _agregar(hallazgos, tabla, num_factura, cups, consec, vr_rips,
             fecha, id_prefix, sem, obs, rec,
             soat_esperado='', soat_xml='', soat_fur='',
             valor_ref=None, tipo_val='',
             desc_cups='', desc_soat='',
             vr_xml=None, vr_fur=0, valor_manual=None):
    hallazgos.append({
        'id':            f'{id_prefix}-{num_factura}-C{consec}',
        'documento':     'RIPS/XML/FURIPS2',
        'campo':         'CUPS/SOAT — homologación y tarifa',
        'semaforo':      sem,
        'descripcion':   obs,
        'recomendacion': rec,
        'riesgo_glosa':  'Alto' if sem == 'ROJO' else ('Medio' if sem == 'AMARILLO_ALTO' else 'Bajo'),
    })
    tabla.append(_fila_tabla(
        num_factura, cups, desc_cups, soat_esperado, desc_soat,
        consec,
        vr_rips,
        vr_xml if vr_xml is not None else vr_rips,
        vr_fur,
        valor_ref, valor_manual,
        soat_xml, soat_fur,
        sem, obs, tipo_val
    ))


def _fila_tabla(factura, cups, desc_cups, soat, desc_soat,
                consec, vr_rips, vr_xml, vr_fur,
                valor_ref, valor_manual,
                soat_xml, soat_fur,
                sem, obs, tipo_val):
    return {
        'factura':          factura,
        'consecutivo':      consec,
        'cups':             cups,
        'descripcion_cups': desc_cups,
        'soat_esperado':    soat,
        'descripcion_soat': desc_soat,
        'soat_xml':         soat_xml,
        'soat_furips2':     soat_fur,
        'valor_rips':       vr_rips,      # vrServicio del RIPS JSON
        'valor_xml':        vr_xml,       # currencyID="COP" del XML
        'valor_furips2':    vr_fur,       # campo 7 (valor unitario) del FURIPS2
        'valor_ref':        valor_ref,    # Superhomologador o Manual Tarifario
        'valor_manual':     valor_manual, # Manual Tarifario (solo referencia)
        'tipo_val':         tipo_val,
        'semaforo':         sem,
        'observacion':      obs,
    }
