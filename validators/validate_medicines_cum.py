import re
from normalizers.normalize_codes import normalize_cum, is_zero_code
from normalizers.normalize_names import names_similar

_CUM_FMT = re.compile(r'^\d{5,8}-\d{1,2}$')


_ES_EPS = {'EPS_CONTRATADA', 'EPS_SIN_CONTRATO'}


def validate_medicines_cum(rips_data: dict, ser_data: dict,
                           xml_data: dict, num_factura: str,
                           pdf_data: dict = None,
                           tipo_entidad: str = '') -> dict:
    """
    Cruce de medicamentos CUM entre Factura Electrónica, XML, RIPS y (para
    Aseguradora/ADRES) FURIPS2. Para EPS, FURIPS2 no aplica.
    """
    usar_furips2 = tipo_entidad not in _ES_EPS
    hallazgos = []
    tabla_medicamentos = []

    # ── 1. Recolectar CUMs por fuente ─────────────────────────────────────────

    # Factura Electrónica (PDF) — items con código en formato CUM NNNNN-NN
    pdf_cums = {}
    pdf_disponible = bool(pdf_data and pdf_data.get('items'))
    if pdf_disponible:
        for item in pdf_data['items']:
            cod = str(item.get('codigo', '') or '').strip()
            if cod and _CUM_FMT.match(cod):
                key = normalize_cum(cod)
                if key not in pdf_cums:
                    pdf_cums[key] = {
                        'codigo':      cod,
                        'descripcion': item.get('descripcion', ''),
                        'cantidad':    int(item.get('cantidad', 0) or 0),
                        'valor':       float(item.get('valor', 0) or 0),
                    }

    # XML — líneas cuyo código tiene formato CUM
    xml_cums = {}
    xml_disponible = bool(xml_data and xml_data.get('lineas'))
    if xml_disponible:
        for linea in xml_data['lineas']:
            cod = str(linea.get('codigo', '') or '').strip()
            if cod and _CUM_FMT.match(cod):
                key = normalize_cum(cod)
                if key not in xml_cums:
                    xml_cums[key] = {
                        'codigo':      cod,
                        'descripcion': linea.get('descripcion', ''),
                        'cantidad':    float(linea.get('cantidad', 0) or 0),
                        'valor_unit':  float(linea.get('valor_unit', 0) or 0),
                        'valor_total': float(linea.get('valor', 0) or 0),
                    }

    # RIPS — sección medicamentos (campo codTecnologiaSalud = CUM)
    rips_meds_raw = []
    if rips_data and rips_data.get('servicios', {}).get('medicamentos'):
        rips_meds_raw = rips_data['servicios']['medicamentos']

    rips_cums = {}
    rips_sin_cum = []
    for rm in rips_meds_raw:
        cod = str(rm.get('codigo_cum', '') or '').strip()
        if is_zero_code(cod):
            rips_sin_cum.append(rm)
            continue
        key = normalize_cum(cod)
        if key not in rips_cums:
            rips_cums[key] = {
                'codigo':      cod,
                'nombre':      rm.get('nombre', ''),
                'cantidad':    int(rm.get('cantidad', 0) or 0),
                'valor_unit':  float(rm.get('valor_unit', 0) or 0),
                'valor_total': float(rm.get('valor', 0) or 0),
            }
        else:
            rips_cums[key]['cantidad']    += int(rm.get('cantidad', 0) or 0)
            rips_cums[key]['valor_total'] += float(rm.get('valor', 0) or 0)

    # FURIPS2/SER — tipo servicio = 1 (medicamentos) — solo para Aseguradora/ADRES
    ser_meds_raw = []
    if usar_furips2 and ser_data:
        get_svcs = ser_data.get('get_servicios_factura')
        if callable(get_svcs):
            ser_meds_raw = [s for s in get_svcs(num_factura)
                            if s.get('tipo_servicio') == '1']

    ser_cums = {}
    ser_sin_cum = []
    for sm in ser_meds_raw:
        cod = str(sm.get('codigo', '') or '').strip()
        if is_zero_code(cod):
            ser_sin_cum.append(sm)
            continue
        key = normalize_cum(cod)
        if key not in ser_cums:
            ser_cums[key] = {
                'codigo':      cod,
                'descripcion': sm.get('descripcion', ''),
                'cantidad':    int(sm.get('cantidad', 0) or 0),
                'valor_unit':  float(sm.get('valor_unitario_facturado', 0) or 0),
                'valor_total': float(sm.get('valor_total_reclamado', 0) or 0),
            }
        else:
            ser_cums[key]['cantidad']    += int(sm.get('cantidad', 0) or 0)
            ser_cums[key]['valor_total'] += float(sm.get('valor_total_reclamado', 0) or 0)

    all_cums = set(rips_cums) | set(ser_cums) | set(pdf_cums) | set(xml_cums)

    if not all_cums and not rips_sin_cum:
        return {'semaforo': 'VERDE', 'hallazgos': [], 'tabla': []}

    # ── 2. Matriz de presencia por CUM ────────────────────────────────────────
    for idx, cum_key in enumerate(sorted(all_cums), 1):
        en_pdf  = cum_key in pdf_cums
        en_xml  = cum_key in xml_cums
        en_rips = cum_key in rips_cums
        en_ser  = cum_key in ser_cums

        # Nombre/descripción de referencia (primera fuente disponible)
        ref = (rips_cums.get(cum_key) or ser_cums.get(cum_key) or
               pdf_cums.get(cum_key) or xml_cums.get(cum_key) or {})
        codigo_display = ref.get('codigo', cum_key)
        nombre_display = (ref.get('nombre') or ref.get('descripcion') or '').strip()

        # Valores unitarios
        vunit_rips = rips_cums[cum_key]['valor_unit'] if en_rips else 0
        vunit_ser  = ser_cums[cum_key]['valor_unit']  if en_ser  else 0
        vunit_xml  = xml_cums[cum_key]['valor_unit']  if en_xml  else 0
        cant_rips  = rips_cums[cum_key]['cantidad']   if en_rips else 0
        cant_ser   = ser_cums[cum_key]['cantidad']    if en_ser  else 0

        # Construir listas de presencia/ausencia
        # Solo incluir Factura y XML en la lista si el documento está disponible
        fuentes_con  = []
        fuentes_sin  = []
        if pdf_disponible:
            (fuentes_con if en_pdf else fuentes_sin).append('Factura Electrónica')
        if xml_disponible:
            (fuentes_con if en_xml else fuentes_sin).append('XML')
        (fuentes_con if en_rips else fuentes_sin).append('RIPS')
        if usar_furips2:
            (fuentes_con if en_ser else fuentes_sin).append('FURIPS2')

        label = f'"{nombre_display}" ' if nombre_display else ''

        # ── 2a. Hallazgo de AUSENCIA ─────────────────────────────────────────
        # Para EPS: solo RIPS es obligatorio (no FURIPS2).
        # Para Aseguradora/ADRES: RIPS y FURIPS2 son obligatorios.
        ausencia_critica = (not en_rips) or (usar_furips2 and not en_ser)

        if ausencia_critica and fuentes_sin:
            presentes_str = ', '.join(fuentes_con) if fuentes_con else 'ninguno'
            ausentes_criticos = []
            if not en_rips: ausentes_criticos.append('RIPS')
            if usar_furips2 and not en_ser: ausentes_criticos.append('FURIPS2')
            ausentes_str = ' y '.join(ausentes_criticos)

            if not en_rips and usar_furips2 and not en_ser:
                sem  = 'ROJO'
                desc = (f'CUM {codigo_display} {label}presente en {presentes_str} '
                        f'pero AUSENTE en RIPS y FURIPS2. '
                        f'El medicamento no está en los documentos técnicos obligatorios.')
                rec  = (f'Registrar CUM {codigo_display} en RIPS (sección medicamentos, '
                        f'campo codTecnologiaSalud) y en FURIPS2 (tipo=1, campo 3). '
                        f'Sin estos registros ADRES glosa el 100%.')
            elif not en_rips:
                sem  = 'ROJO'
                desc = (f'CUM {codigo_display} {label}encontrado en {presentes_str} '
                        f'pero AUSENTE en RIPS. '
                        f'El campo codTecnologiaSalud en RIPS no contiene este CUM.')
                rec  = (f'Corregir en RIPS: agregar CUM {codigo_display} en codTecnologiaSalud '
                        f'(sección medicamentos). Si RIPS ya tiene un código diferente para '
                        f'este medicamento, verificar cuál es el CUM INVIMA correcto.')
            else:
                sem  = 'ROJO'
                desc = (f'CUM {codigo_display} {label}encontrado en {presentes_str} '
                        f'pero AUSENTE en FURIPS2. '
                        f'No hay línea tipo=1 con este CUM en el FURIPS2.')
                rec  = (f'Agregar en FURIPS2: tipo servicio=1, campo 3={codigo_display}, '
                        f'campo 6=cantidad, campo 7=valor unitario.')

            hallazgos.append({
                'id':          f'MED-AUS-{idx:03d}-{num_factura}',
                'documento':   f'{presentes_str} vs {ausentes_str}',
                'campo':       f'CUM {codigo_display} — ausente en {ausentes_str}',
                'semaforo':    sem,
                'descripcion': desc,
                'recomendacion': rec,
                'riesgo_glosa': 'Alto',
                'norma':       'Res. 2275/2023 (RIPS) / Circ. 022/2023 (FURIPS2)',
            })

        # ── 2b. Hallazgo de FORMATO cuando el mismo CUM tiene códigos distintos ─
        # Aunque normalicen igual (ej. 19940375-4 y 19940375-04), la diferencia
        # de escritura entre documentos es una inconsistencia que ADRES puede objetar.
        codigos_por_doc = {}
        if en_rips: codigos_por_doc['RIPS']               = rips_cums[cum_key]['codigo']
        if en_ser:  codigos_por_doc['FURIPS2']            = ser_cums[cum_key]['codigo']
        if en_pdf:  codigos_por_doc['Factura Electrónica'] = pdf_cums[cum_key]['codigo']
        if en_xml:  codigos_por_doc['XML']                = xml_cums[cum_key]['codigo']

        codigos_unicos = set(codigos_por_doc.values())
        if len(codigos_unicos) > 1 and len(codigos_por_doc) >= 2:
            detalle = ', '.join(f'{doc}: {cod}' for doc, cod in codigos_por_doc.items())
            hallazgos.append({
                'id':          f'MED-FMT-{idx:03d}-{num_factura}',
                'documento':   ' / '.join(codigos_por_doc.keys()),
                'campo':       f'CUM {codigo_display} — inconsistencia de formato entre documentos',
                'semaforo':    'AMARILLO',
                'descripcion': (f'El código CUM aparece con formatos diferentes entre documentos: '
                                f'{detalle}. '
                                f'Son el mismo código INVIMA pero la escritura no es uniforme.'),
                'recomendacion': ('Unificar el código CUM en todos los documentos usando el mismo '
                                  'formato. El estándar INVIMA es EXPEDIENTE-CONSECUTIVO '
                                  '(ej. 19940375-4, sin cero de relleno en el consecutivo). '
                                  'La inconsistencia de formato puede generar rechazo en validación ADRES.'),
                'riesgo_glosa': 'Medio',
                'norma': 'Decreto 677/1995 / INVIMA / Res. 2275/2023',
            })

        # ── 2d. Hallazgo de VALOR cuando el CUM está en RIPS y FURIPS2 ───────
        # Solo para Aseguradora/ADRES — EPS no tiene FURIPS2
        sem_val  = 'VERDE'
        desc_val = ''
        if usar_furips2 and en_rips and en_ser:
            price_ok = abs(vunit_rips - vunit_ser) <= 1
            qty_ok   = cant_rips == cant_ser

            if price_ok and qty_ok:
                sem_val  = 'VERDE'
                desc_val = (f'CUM {codigo_display} {label}'
                            f'valor unitario (${vunit_rips:,.0f}/u) y cantidad ({cant_rips} u) '
                            f'coinciden entre RIPS y FURIPS2.')
            elif not price_ok and not qty_ok:
                sem_val  = 'ROJO'
                desc_val = (f'CUM {codigo_display} {label}difieren valor unitario Y cantidad. '
                            f'RIPS: {cant_rips} u × ${vunit_rips:,.0f} | '
                            f'FURIPS2: {cant_ser} u × ${vunit_ser:,.0f}. '
                            f'Causal de glosa automática ADRES.')
            elif not price_ok:
                sem_val  = 'AMARILLO_ALTO'
                desc_val = (f'CUM {codigo_display} {label}cantidades coinciden ({cant_rips} u) '
                            f'pero valor unitario difiere. '
                            f'RIPS vrUnitMedicamento: ${vunit_rips:,.0f}/u | '
                            f'FURIPS2 campo 7: ${vunit_ser:,.0f}/u. '
                            f'Diferencia: ${abs(vunit_rips - vunit_ser):,.0f}/u.')
            else:
                sem_val  = 'AMARILLO'
                desc_val = (f'CUM {codigo_display} {label}precio unitario coincide '
                            f'(${vunit_rips:,.0f}/u) pero cantidades difieren. '
                            f'RIPS: {cant_rips} u | FURIPS2: {cant_ser} u.')

            # Comparación adicional con XML si tiene valor unitario
            if en_xml and vunit_xml > 0 and vunit_rips > 0:
                if abs(vunit_rips - vunit_xml) > 1:
                    desc_val += (f' XML PriceAmount: ${vunit_xml:,.0f}/u '
                                 f'(diferencia vs RIPS: ${abs(vunit_rips - vunit_xml):,.0f}/u).')
                    if sem_val == 'VERDE':
                        sem_val = 'AMARILLO'

            tabla_medicamentos.append({
                'num_factura':     num_factura,
                'codigo_display':  codigo_display,
                'nombre_rips':     rips_cums[cum_key].get('nombre', ''),
                'nombre_ser':      ser_cums[cum_key].get('descripcion', ''),
                'cum_rips':        rips_cums[cum_key]['codigo'],
                'cum_ser':         ser_cums[cum_key]['codigo'],
                'cantidad_rips':   cant_rips,
                'cantidad_ser':    cant_ser,
                'valor_unit_rips': vunit_rips,
                'valor_unit_ser':  vunit_ser,
                'valor_rips':      rips_cums[cum_key].get('valor_total', 0),
                'valor_ser':       ser_cums[cum_key].get('valor_total', 0),
                'en_pdf':          en_pdf,
                'en_xml':          en_xml,
                'semaforo':        sem_val,
            })

            if sem_val != 'VERDE':
                hallazgos.append({
                    'id':          f'MED-VAL-{idx:03d}-{num_factura}',
                    'documento':   'RIPS vs FURIPS2',
                    'campo':       f'CUM {codigo_display} — valor/cantidad',
                    'semaforo':    sem_val,
                    'descripcion': desc_val,
                    'recomendacion': _recomendacion_val(sem_val,
                        rips_cums[cum_key]['codigo'], ser_cums[cum_key]['codigo'],
                        vunit_rips, vunit_ser, cant_rips, cant_ser),
                    'riesgo_glosa': 'Alto' if sem_val in ('ROJO', 'AMARILLO_ALTO') else 'Medio',
                    'norma': 'Res. 2275/2023 / Circ. 022/2023',
                })

        elif not usar_furips2:
            # EPS — fila para todo CUM presente en cualquier fuente
            r = rips_cums.get(cum_key, {})
            if en_rips:
                # Medicamento en RIPS: verde si también está en XML, amarillo si no
                if xml_disponible and not en_xml:
                    sem_tabla = 'AMARILLO_ALTO'
                    # Hallazgo: en RIPS pero no facturado en XML
                    hallazgos.append({
                        'id':          f'MED-RXML-{idx:03d}-{num_factura}',
                        'documento':   'RIPS vs XML',
                        'campo':       f'CUM {codigo_display} — presente en RIPS pero ausente en XML',
                        'semaforo':    'AMARILLO_ALTO',
                        'descripcion': (f'CUM {codigo_display} {label}está en RIPS '
                                        f'(campo codTecnologiaSalud) pero no aparece en el XML '
                                        f'de la Factura Electrónica. El medicamento fue dispensado '
                                        f'pero posiblemente no está incluido en la factura.'),
                        'recomendacion': (f'Verificar si el CUM {codigo_display} debería facturarse. '
                                          f'Si fue dispensado, incluir en el XML con el código CUM '
                                          f'correcto. Posible sub-facturación o código incorrecto.'),
                        'riesgo_glosa': 'Medio',
                        'norma': 'Res. 2275/2023 / Res. 4725/2024',
                    })
                elif pdf_disponible and not en_pdf:
                    sem_tabla = 'AMARILLO'
                else:
                    sem_tabla = 'VERDE'
            else:
                # No en RIPS (solo en XML o PDF): ya hay hallazgo de ausencia crítica
                sem_tabla = 'ROJO'
            tabla_medicamentos.append({
                'num_factura':     num_factura,
                'codigo_display':  codigo_display,
                'nombre_rips':     r.get('nombre', 'NO EN RIPS') if en_rips else 'NO EN RIPS',
                'nombre_ser':      '',
                'cum_rips':        r.get('codigo', ''),
                'cum_ser':         '',
                'cantidad_rips':   r.get('cantidad', 0),
                'cantidad_ser':    0,
                'valor_unit_rips': r.get('valor_unit', 0),
                'valor_unit_ser':  0,
                'valor_rips':      r.get('valor_total', 0),
                'valor_ser':       0,
                'en_pdf':          en_pdf,
                'en_xml':          en_xml,
                'semaforo':        sem_tabla,
            })
        elif en_rips or en_ser:
            # ASEGURADORA/ADRES — en exactamente una de las fuentes obligatorias (RIPS o FURIPS2)
            r = rips_cums.get(cum_key, {})
            s = ser_cums.get(cum_key, {})
            tabla_medicamentos.append({
                'num_factura':     num_factura,
                'codigo_display':  codigo_display,
                'nombre_rips':     r.get('nombre', 'NO EN RIPS'),
                'nombre_ser':      s.get('descripcion', 'NO EN FURIPS2'),
                'cum_rips':        r.get('codigo', ''),
                'cum_ser':         s.get('codigo', ''),
                'cantidad_rips':   r.get('cantidad', 0),
                'cantidad_ser':    s.get('cantidad', 0),
                'valor_unit_rips': r.get('valor_unit', 0),
                'valor_unit_ser':  s.get('valor_unit', 0),
                'valor_rips':      r.get('valor_total', 0),
                'valor_ser':       s.get('valor_total', 0),
                'en_pdf':          en_pdf,
                'en_xml':          en_xml,
                'semaforo':        'ROJO',
            })

    # ── 3. Medicamentos RIPS sin CUM ──────────────────────────────────────────
    for i, rm in enumerate(rips_sin_cum):
        nombre_rips = rm.get('nombre', '') or ''
        cant_rips   = int(rm.get('cantidad', 0) or 0)
        vunit_rips  = float(rm.get('valor_unit', 0) or 0)
        hallazgos.append({
            'id':          f'MED-SINCUM-{i+1:03d}-{num_factura}',
            'documento':   'RIPS',
            'campo':       'Medicamento sin CUM',
            'semaforo':    'ROJO',
            'descripcion': (f'Medicamento "{nombre_rips}" en RIPS sin código CUM válido. '
                            f'Cantidad: {cant_rips} u, Valor unitario: ${vunit_rips:,.0f}/u.'),
            'recomendacion': ('Asignar código CUM INVIMA válido formato EXPEDIENTE-CONSECUTIVO '
                              '(ej. 00029523-03). Sin CUM ADRES glosa automáticamente.'),
            'riesgo_glosa': 'Alto',
            'norma': 'Res. 2275/2023 / Decreto 677/1995',
        })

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
        'semaforo':  sem_global,
        'hallazgos': hallazgos,
        'tabla':     tabla_medicamentos,
    }


def _recomendacion_val(sem: str, cum_rips: str, cum_ser: str,
                       vunit_rips: float, vunit_ser: float,
                       cant_rips: int, cant_ser: int) -> str:
    if sem == 'ROJO':
        if abs(vunit_rips - vunit_ser) > 1:
            return (f'Corregir valor unitario: RIPS vrUnitMedicamento=${vunit_rips:,.0f} '
                    f'vs FURIPS2 campo 7=${vunit_ser:,.0f}. '
                    f'Ambos documentos deben tener el mismo precio de dispensación.')
        return (f'Reconciliar cantidades: RIPS={cant_rips} u vs FURIPS2={cant_ser} u. '
                f'Verificar si todos los pacientes están incluidos en ambos documentos.')
    if sem == 'AMARILLO_ALTO':
        return (f'Corregir valor unitario antes de radicar: '
                f'RIPS=${vunit_rips:,.0f}/u | FURIPS2=${vunit_ser:,.0f}/u. '
                f'ADRES valida campo 7 FURIPS2 contra vrUnitMedicamento RIPS.')
    if sem == 'AMARILLO':
        return (f'Reconciliar cantidades: RIPS={cant_rips} u vs FURIPS2={cant_ser} u. '
                f'Verificar que todos los registros de la factura estén en FURIPS2.')
    return ''
