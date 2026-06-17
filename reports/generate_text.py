"""
Genera informe de texto para auditorías pre-radicación CMVA.
Estructura de dos niveles: panel ejecutivo del lote + detalle por factura.
Marco normativo una sola vez al final.
"""
from datetime import datetime

ORDEN_SEM = {'ROJO': 0, 'AMARILLO_ALTO': 1, 'AMARILLO': 2, 'VERDE': 3}
SEM_LABEL = {
    'ROJO':         'ROJO         ',
    'AMARILLO_ALTO':'AMARILLO_ALTO',
    'AMARILLO':     'AMARILLO     ',
    'VERDE':        'VERDE        ',
}
LN = '=' * 80
LN2 = '-' * 80


TIPOS_LABEL_T = {
    'rips': 'RIPS',
    'xml':  'XML/FEV',
    'fur':  'FUR',
    'ser':  'SER',
    'pdf':  'Factura PDF',
    'cuv':  'CUV DIAN',
}


def generate_text(resultados: list, output_path: str,
                  entidades_resumen: list = None,
                  tipos_incluidos: list = None) -> str:
    entidades_resumen = entidades_resumen or []
    tipos_incluidos   = tipos_incluidos or []
    lines = []
    _portada(lines, resultados)
    _panel_ejecutivo(lines, resultados, entidades_resumen, tipos_incluidos)
    _plan_consolidado(lines, resultados)
    for res in sorted(resultados,
                      key=lambda r: ORDEN_SEM.get(r.get('semaforo_global', 'VERDE'), 9)):
        _detalle_factura(lines, res)
    _marco_normativo(lines)

    texto = '\n'.join(lines)
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(texto)
        return output_path
    except Exception as e:
        return f'ERROR: {e}'


# ─────────────────────────────────────────────────────────────────────────────

def _portada(lines, resultados):
    lines.append(LN)
    lines.append('  CENTRO MÉDICO VALLE DE ATRIZ (CMVA)')
    lines.append('  INFORME DE AUDITORÍA PRE-RADICACIÓN')
    lines.append(f'  Fecha: {datetime.now().strftime("%d/%m/%Y %H:%M")}')
    lines.append(f'  NIT: 830504400')
    lines.append(LN)
    lines.append('')


def _panel_ejecutivo(lines, resultados, entidades_resumen=None, tipos_incluidos=None):
    total = len(resultados)
    conteo = {'ROJO': 0, 'AMARILLO_ALTO': 0, 'AMARILLO': 0, 'VERDE': 0}
    valor_total = valor_riesgo = valor_bloqueado = 0

    for res in resultados:
        sem = res.get('semaforo_global', 'VERDE')
        conteo[sem] = conteo.get(sem, 0) + 1
        v = res.get('valores', {})
        val = float(v.get('RIPS') or v.get('XML/FEV') or v.get('SER') or 0)
        valor_total += val
        if sem == 'ROJO':
            valor_bloqueado += val
        elif sem in ('AMARILLO_ALTO', 'AMARILLO'):
            for h in res.get('todos_hallazgos', []):
                try:
                    valor_riesgo += float(h.get('valor', 0) or 0)
                except (TypeError, ValueError):
                    pass

    lines.append(LN)
    lines.append('  SECCIÓN 1 — PANEL EJECUTIVO DEL LOTE')
    lines.append(LN)
    lines.append('')
    lines.append(f'  Total facturas auditadas : {total}')
    lines.append(f'  Valor total del lote     : ${valor_total:,.0f}')
    lines.append(f'  Valor bloqueado (ROJO)   : ${valor_bloqueado:,.0f}')
    lines.append(f'  Valor en riesgo glosa    : ${valor_riesgo:,.0f}')
    lines.append('')
    lines.append(f'  ROJO          : {conteo["ROJO"]}')
    lines.append(f'  AMARILLO_ALTO : {conteo["AMARILLO_ALTO"]}')
    lines.append(f'  AMARILLO      : {conteo["AMARILLO"]}')
    lines.append(f'  VERDE         : {conteo["VERDE"]}')
    lines.append('')

    # Alcance — documentos enviados por entidad
    if entidades_resumen:
        lines.append(LN2)
        lines.append('  ALCANCE — DOCUMENTOS ENVIADOS POR ENTIDAD:')
        lines.append(LN2)
        col_ent  = 28
        col_fac  = 9
        col_sol  = 30
        col_rec  = 30
        col_falt = 24
        lines.append(
            f'  {"Entidad":<{col_ent}}  {"Facturas":>{col_fac}}  '
            f'{"Tipos Solicitados":<{col_sol}}  {"Tipos Recibidos":<{col_rec}}  '
            f'{"Faltantes":<{col_falt}}'
        )
        lines.append(
            f'  {"-"*col_ent}  {"-"*col_fac}  '
            f'{"-"*col_sol}  {"-"*col_rec}  {"-"*col_falt}'
        )
        for ent in entidades_resumen:
            solicitados = sorted(ent.get('tipos_solicitados', []))
            usados      = sorted(ent.get('tipos_usados', []))
            faltantes   = sorted(set(solicitados) - set(usados))
            sol_str  = ', '.join(TIPOS_LABEL_T.get(t, t.upper()) for t in solicitados)
            uso_str  = ', '.join(TIPOS_LABEL_T.get(t, t.upper()) for t in usados)
            falt_str = ', '.join(TIPOS_LABEL_T.get(t, t.upper()) for t in faltantes) or '—'
            nombre   = ent.get('nombre', '')[:col_ent]
            lines.append(
                f'  {nombre:<{col_ent}}  {ent.get("total_facturas", 0):>{col_fac}}  '
                f'{sol_str:<{col_sol}}  {uso_str:<{col_rec}}  {falt_str:<{col_falt}}'
            )
            if faltantes:
                lines.append(
                    f'  {"":>{col_ent + col_fac + 4}}  '
                    f'ADVERTENCIA: documentos no encontrados — auditoría parcial'
                )
        lines.append('')

    lines.append(LN2)
    lines.append('  Estado por factura (ordenado por criticidad):')
    lines.append(LN2)
    lines.append(f'  {"Semáforo":<15}  {"Factura":<12}  {"Concepto":<38}  {"Valor":>14}')
    lines.append(f'  {"-"*15}  {"-"*12}  {"-"*38}  {"-"*14}')

    orden = sorted(resultados,
                   key=lambda r: (ORDEN_SEM.get(r.get('semaforo_global', 'VERDE'), 9),
                                  -(float(r.get('valores', {}).get('RIPS') or 0))))
    for res in orden:
        sem = res.get('semaforo_global', 'VERDE')
        v = res.get('valores', {})
        valor = float(v.get('RIPS') or v.get('XML/FEV') or v.get('SER') or 0)
        concepto = res.get('concepto_final', '')[:38]
        lines.append(f'  {SEM_LABEL.get(sem, sem):<15}  '
                     f'{res.get("num_factura",""):<12}  '
                     f'{concepto:<38}  '
                     f'${valor:>13,.0f}')
    lines.append('')


def _plan_consolidado(lines, resultados):
    PRIORIDAD = {
        'ROJO':          '1-CRITICO  ',
        'AMARILLO_ALTO': '2-IMPORTANTE',
        'AMARILLO':      '3-OBS.     ',
    }

    filas = []
    for res in resultados:
        v = res.get('valores', {})
        val_fac = float(v.get('RIPS') or v.get('XML/FEV') or v.get('SER') or 0)
        for h in res.get('todos_hallazgos', []):
            sem = h.get('semaforo', 'VERDE')
            if sem not in PRIORIDAD:
                continue
            filas.append({
                'sem': sem,
                'factura': res.get('num_factura', ''),
                'campo': h.get('campo', '')[:35],
                'recomendacion': h.get('recomendacion', ''),
                'val_fac': val_fac,
            })

    filas.sort(key=lambda f: (ORDEN_SEM.get(f['sem'], 9), -f['val_fac']))

    lines.append(LN)
    lines.append('  SECCIÓN 2 — PLAN CONSOLIDADO DE ACCIÓN')
    lines.append(LN)
    lines.append('')

    if not filas:
        lines.append('  Sin acciones pendientes en este lote.')
        lines.append('')
        return

    lines.append(f'  {"Prioridad":<14}  {"Factura":<12}  {"Hallazgo":<35}')
    lines.append(f'  {"-"*14}  {"-"*12}  {"-"*35}')

    ultimo_sem = None
    for f in filas:
        sem = f['sem']
        if sem != ultimo_sem:
            lines.append('')
            separador = {
                'ROJO': '  >>> CRÍTICOS — BLOQUEAN RADICACIÓN <<<',
                'AMARILLO_ALTO': '  >>> IMPORTANTES — RIESGO GLOSA ALTO <<<',
                'AMARILLO': '  >>> OBSERVACIONES — RIESGO MEDIO/BAJO <<<',
            }.get(sem, '')
            if separador:
                lines.append(separador)
            ultimo_sem = sem

        lines.append(f'  {PRIORIDAD[sem]:<14}  {f["factura"]:<12}  {f["campo"]:<35}')
        # Envolver la recomendación a 70 chars
        rec = f['recomendacion']
        while rec:
            lines.append(f'    Accion: {rec[:70]}')
            rec = rec[70:]
    lines.append('')


def _detalle_factura(lines, res):
    num_fac = res.get('num_factura', 'DESCONOCIDA')
    concepto = res.get('concepto_final', 'PENDIENTE')
    sem_global = res.get('semaforo_global', 'VERDE')

    lines.append(LN)
    lines.append(f'  FACTURA: {num_fac}')
    lines.append(f'  CONCEPTO: {concepto}')
    lines.append(f'  SEMÁFORO: {sem_global}')
    lines.append(LN)
    lines.append('')

    # Documentos
    docs = res.get('documentos_detectados', {})
    presentes = [k.upper() for k, v in docs.items() if v]
    faltantes = [k.upper() for k, v in docs.items() if not v]
    lines.append(f'  Documentos presentes : {", ".join(presentes) or "Ninguno"}')
    lines.append(f'  Documentos faltantes : {", ".join(faltantes) or "Ninguno"}')
    lines.append('')

    # Cruce de valores
    valores = res.get('valores', {})
    lines.append('  CRUCE DE VALORES:')
    for fuente in ('RIPS', 'XML/FEV', 'SER', 'FUR', 'Factura_PDF'):
        v = valores.get(fuente)
        if v:
            try:
                lines.append(f'    {fuente:<20}: ${float(v):>14,.0f}')
            except (TypeError, ValueError):
                lines.append(f'    {fuente:<20}: {v}')
    lines.append(f'    {"Semaforo cruce":<20}: {res.get("valores_semaforo","N/D")}')
    lines.append('')

    # Semáforos por sección
    lines.append('  SEMÁFOROS POR SECCIÓN:')
    semaforos_sec = {
        'CUV':           res.get('cuv', {}).get('semaforo', 'N/D') if isinstance(res.get('cuv'), dict) else 'N/D',
        'FUR':           res.get('fur', {}).get('semaforo', 'N/D'),
        'SER':           res.get('ser', {}).get('semaforo', 'N/D'),
        'Medicamentos':  res.get('medicamentos', {}).get('semaforo', 'N/D'),
        'Dispositivos':  res.get('dispositivos', {}).get('semaforo', 'N/D'),
        'Cobertura':     res.get('cobertura', {}).get('semaforo', 'N/D'),
    }
    for sec, sem in semaforos_sec.items():
        lines.append(f'    {sec:<15}: {sem}')
    lines.append('')

    # Hallazgos accionables
    todos = res.get('todos_hallazgos', [])
    accionables = [h for h in todos
                   if h.get('semaforo') in ('ROJO', 'AMARILLO_ALTO', 'AMARILLO')]
    accionables.sort(key=lambda h: ORDEN_SEM.get(h.get('semaforo', 'VERDE'), 9))

    if accionables:
        lines.append('  HALLAZGOS:')
        for h in accionables:
            sem = h.get('semaforo', '')
            lines.append(f'  [{sem}] {h.get("campo", "")}')
            desc = h.get('descripcion', '')
            while desc:
                lines.append(f'    {desc[:74]}')
                desc = desc[74:]
            rec = h.get('recomendacion', '')
            while rec:
                lines.append(f'    Accion: {rec[:66]}')
                rec = rec[66:]
        lines.append('')
    else:
        lines.append('  Sin hallazgos accionables.')
        lines.append('')


def _marco_normativo(lines):
    lines.append(LN)
    lines.append('  ANEXO: MARCO NORMATIVO APLICADO')
    lines.append(LN)
    lines.append('')

    normas = [
        ('Res. 2275/2023',    'RIPS como soporte de la factura electrónica en salud.'),
        ('Res. 1915/2022',    'Factura electrónica de venta (FEV) — CUV obligatorio.'),
        ('Dec. 2423/1996',    'Manual Tarifario SOAT — codificación de procedimientos.'),
        ('Dec. 4725/2005',    'Dispositivos médicos — sticker, lote, INVIMA obligatorio.'),
        ('Res. 5015/2021',    'Reglas de reclamación y auditoría ante ADRES.'),
        ('Dec. 677/1995',     'CUM — identificación única de medicamentos.'),
        ('Res. 1895/2001',    'Metodología CUM — formato estándar INVIMA.'),
        ('Ley 769/2002',      'Cobertura SOAT para eventos de tránsito.'),
        ('Dec. 1333/2018',    'ADRES administrador SOAT — procedimiento de reclamación.'),
        ('Circ. ADRES 049/23','Manual de Glosas ADRES — causales y plazos.'),
        ('Ley 100/1993',      'SGSSS — obligaciones de pago entre IPS, EPS y ADRES.'),
        ('Res. 301/2024',     'CUPS vigente — codificación de procedimientos.'),
    ]
    for norma, tema in normas:
        lines.append(f'  {norma:<22}: {tema}')

    lines.append('')
    lines.append('  NOTA: El CUV exitoso confirma solo la estructura técnica del RIPS.')
    lines.append('  No garantiza ausencia de glosas clínicas, de CUM, de cobertura')
    lines.append('  ni de soportes. La auditoría pre-radicación es complementaria.')
    lines.append('')
    lines.append(f'  Informe generado: {datetime.now().strftime("%d/%m/%Y %H:%M")}')
    lines.append(f'  Sistema: CMVA Auditoría Pre-Radicación v1.0')
    lines.append(LN)
