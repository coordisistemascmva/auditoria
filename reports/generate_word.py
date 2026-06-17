from datetime import datetime
from pathlib import Path

try:
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    DOCX_OK = True
except ImportError:
    DOCX_OK = False
    # Clases de reemplazo para que el módulo cargue aunque python-docx no esté instalado
    class RGBColor:
        def __init__(self, *args): pass
    class Pt:
        def __init__(self, *args): pass
    class Cm:
        def __init__(self, *args): pass
    class Inches:
        def __init__(self, *args): pass


NORMATIVA = {
    'Resolucion_2275_2023': {
        'ref': 'Resolución 2275 del 5 de octubre de 2023 (MinSalud)',
        'tema': 'RIPS como soporte de la factura electrónica en salud. Establece estructura, campos obligatorios y validación técnica ante ADRES.'
    },
    'Resolucion_1915_2022': {
        'ref': 'Resolución 1915 de 2022 (MinSalud)',
        'tema': 'Factura electrónica de venta en el sector salud (FEV). Condiciones técnicas, CUV y presentación a pagadores.'
    },
    'Decreto_2423_1996': {
        'ref': 'Decreto 2423 de 1996 — Manual Tarifario SOAT (MAPIPOS)',
        'tema': 'Tarifas y codificación de actividades, intervenciones y procedimientos para eventos de tránsito reclamables ante ADRES.'
    },
    'Decreto_4725_2005': {
        'ref': 'Decreto 4725 de 2005 (MinSalud/INVIMA)',
        'tema': 'Registros sanitarios de dispositivos médicos. Para implantables y osteosíntesis: obligatorio sticker, lote, referencia y registro INVIMA vigente.'
    },
    'Reglas_ADRES': {
        'ref': 'Resolución 5015 de 2021 y Manual de Glosas ADRES — Circular 049/2023',
        'tema': 'Reglas de presentación, reclamación y auditoría ante ADRES. Causales de glosa, coherencia FUR-SER-Factura y plazos de corrección.'
    },
    'Decreto_677_1995': {
        'ref': 'Decreto 677 de 1995 / Resolución 1895 de 2001 (INVIMA)',
        'tema': 'CUM (Código Único de Medicamento): identificación obligatoria de cada medicamento. Discrepancia en CUM es causal de glosa automática.'
    },
    'Ley_769_2002': {
        'ref': 'Ley 769 de 2002 art. 44 / Decreto 1333 de 2018',
        'tema': 'Cobertura SOAT para eventos de tránsito. ADRES como administrador. Procedimiento de reclamación por la IPS prestadora.'
    },
    'Ley_100_1993': {
        'ref': 'Ley 100 de 1993 / Decreto 1281 de 2002',
        'tema': 'Sistema General de Seguridad Social en Salud. Flujo de recursos y obligaciones de pago oportuno entre IPS, EPS y ADRES.'
    },
    'CUPS_301_2024': {
        'ref': 'Resolución 301 de 2024 (MinSalud) — CUPS vigente',
        'tema': 'Clasificación Única de Procedimientos en Salud. Codificación obligatoria en RIPS y factura para todos los procedimientos.'
    },
}

ORDEN_SEM = {'ROJO': 0, 'AMARILLO_ALTO': 1, 'AMARILLO': 2, 'VERDE': 3}

SEM_TEXTO = {
    'VERDE':         'VERDE',
    'AMARILLO':      'AMARILLO',
    'AMARILLO_ALTO': 'AMARILLO ALTO',
    'ROJO':          'ROJO',
    'N/D':           'N/D'
}

SEM_RGB = {
    'VERDE':         RGBColor(0, 128, 0),
    'AMARILLO':      RGBColor(180, 120, 0),
    'AMARILLO_ALTO': RGBColor(200, 80, 0),
    'ROJO':          RGBColor(192, 0, 0),
    'N/D':           RGBColor(100, 100, 100),
}

CONCEPTO_RGB = {
    'APTA PARA RADICAR':                    RGBColor(0, 128, 0),
    'APTA PARA RADICAR CON OBSERVACIONES':  RGBColor(200, 80, 0),
    'NO RADICAR HASTA CORREGIR':            RGBColor(192, 0, 0),
}


TIPOS_LABEL_W = {
    'rips': 'RIPS',
    'xml':  'XML/FEV',
    'fur':  'FUR (FURIPS1)',
    'ser':  'SER (FURIPS2)',
    'pdf':  'Factura PDF',
    'cuv':  'CUV DIAN',
}


def generate_word(resultados: list, output_path: str,
                  entidades_resumen: list = None,
                  tipos_incluidos: list = None) -> str:
    if not DOCX_OK:
        return "ERROR: python-docx no instalado. Ejecutar: pip install python-docx"

    doc = Document()

    for section in doc.sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)

    _configurar_estilos(doc)

    entidades_resumen = entidades_resumen or []
    tipos_incluidos   = tipos_incluidos or []

    # ── PORTADA ──────────────────────────────────────────────────────────────
    _portada(doc, resultados)

    # ── SECCIÓN 1: PANEL EJECUTIVO DEL LOTE ──────────────────────────────────
    doc.add_page_break()
    _panel_ejecutivo_lote(doc, resultados, entidades_resumen, tipos_incluidos)

    # ── SECCIÓN 2: PLAN CONSOLIDADO DE ACCIÓN ────────────────────────────────
    doc.add_page_break()
    _plan_consolidado_lote(doc, resultados)

    # ── SECCIÓN 3+: DETALLE POR FACTURA (solo con hallazgos) ─────────────────
    orden = sorted(resultados,
                   key=lambda r: ORDEN_SEM.get(r.get('semaforo_global', 'VERDE'), 9))

    for res in orden:
        doc.add_page_break()
        _seccion_factura(doc, res)

    # ── MARCO NORMATIVO (una sola vez al final) ───────────────────────────────
    doc.add_page_break()
    _seccion_normatividad(doc)

    doc.save(output_path)
    return output_path


# ─────────────────────────────────────────────────────────────────────────────
# PORTADA
# ─────────────────────────────────────────────────────────────────────────────

def _portada(doc, resultados):
    for _ in range(4):
        doc.add_paragraph()

    _titulo(doc, 'INFORME DE AUDITORÍA PRE-RADICACIÓN', size=18)
    _titulo(doc, 'CENTRO MÉDICO VALLE DE ATRIZ — CMVA', size=16)

    doc.add_paragraph()
    _titulo(doc, f'NIT: 830504400', size=11)

    doc.add_paragraph()
    fecha = datetime.now().strftime('%d de %B de %Y, %H:%M')
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f'Fecha de auditoría: {fecha}')
    r.font.size = Pt(11)
    r.font.italic = True

    total = len(resultados)
    rojos = sum(1 for res in resultados if res.get('semaforo_global') == 'ROJO')
    am_alto = sum(1 for res in resultados if res.get('semaforo_global') == 'AMARILLO_ALTO')
    amarillos = sum(1 for res in resultados if res.get('semaforo_global') == 'AMARILLO')
    verdes = sum(1 for res in resultados if res.get('semaforo_global') == 'VERDE')

    doc.add_paragraph()
    doc.add_paragraph()
    t = doc.add_table(rows=2, cols=5)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = 'Table Grid'
    headers_port = ['TOTAL', 'ROJO', 'AMARILLO ALTO', 'AMARILLO', 'VERDE']
    values_port = [total, rojos, am_alto, amarillos, verdes]
    colors_port = ['003366', 'FF0000', 'FFC000', 'FFFF00', '92D050']
    for i, (h, v, c) in enumerate(zip(headers_port, values_port, colors_port)):
        hc = t.rows[0].cells[i]
        vc = t.rows[1].cells[i]
        hc.text = h
        vc.text = str(v)
        _set_cell_bg(hc, c)
        _set_cell_bg(vc, c)
        hc.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        vc.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        hc.paragraphs[0].runs[0].font.bold = True
        hc.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255) if c not in ('FFC000', 'FFFF00', '92D050') else RGBColor(0, 0, 0)
        vc.paragraphs[0].runs[0].font.size = Pt(18)
        vc.paragraphs[0].runs[0].font.bold = True


# ─────────────────────────────────────────────────────────────────────────────
# PANEL EJECUTIVO DEL LOTE
# ─────────────────────────────────────────────────────────────────────────────

def _panel_ejecutivo_lote(doc, resultados, entidades_resumen=None, tipos_incluidos=None):
    _heading(doc, '1. Panel Ejecutivo del Lote', level=1)

    # ── 1.0 Alcance del análisis ─────────────────────────────────────────────
    if entidades_resumen:
        _heading(doc, '1.0 Alcance del Análisis — Documentos Enviados', level=2)
        t_ent = doc.add_table(rows=1, cols=5)
        t_ent.style = 'Table Grid'
        ent_hdrs = ['Entidad', 'Facturas', 'Tipos Solicitados', 'Tipos Recibidos', 'Tipos Faltantes']
        ent_widths = [Cm(3.5), Cm(1.8), Cm(4.5), Cm(4.5), Cm(4.0)]
        for i, (h, w) in enumerate(zip(ent_hdrs, ent_widths)):
            cell = t_ent.rows[0].cells[i]
            cell.text = h
            cell.paragraphs[0].runs[0].font.bold = True
            cell.paragraphs[0].runs[0].font.size = Pt(8)
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            _set_cell_bg(cell, '0070C0')
            cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
            t_ent.columns[i].width = w

        for ent in entidades_resumen:
            solicitados = sorted(ent.get('tipos_solicitados', []))
            usados      = sorted(ent.get('tipos_usados', []))
            faltantes   = sorted(set(solicitados) - set(usados))
            sol_str  = ', '.join(TIPOS_LABEL_W.get(t, t.upper()) for t in solicitados)
            uso_str  = ', '.join(TIPOS_LABEL_W.get(t, t.upper()) for t in usados)
            falt_str = ', '.join(TIPOS_LABEL_W.get(t, t.upper()) for t in faltantes) or '—'

            row = t_ent.add_row()
            vals = [ent.get('nombre', ''), str(ent.get('total_facturas', 0)),
                    sol_str, uso_str, falt_str]
            for i, val in enumerate(vals):
                cell = row.cells[i]
                cell.text = val
                cell.paragraphs[0].runs[0].font.size = Pt(8)
                if i == 1:
                    cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    cell.paragraphs[0].runs[0].font.bold = True
                if i == 4 and faltantes:
                    _set_cell_bg(cell, 'FFC000')
        doc.add_paragraph()

    total = len(resultados)
    valor_total = 0
    valor_riesgo = 0
    valor_bloqueado = 0

    for res in resultados:
        v = res.get('valores', {})
        val = float(v.get('RIPS') or v.get('XML/FEV') or v.get('SER') or 0)
        valor_total += val
        sem = res.get('semaforo_global', 'VERDE')
        if sem == 'ROJO':
            valor_bloqueado += val
        elif sem in ('AMARILLO_ALTO', 'AMARILLO'):
            for h in res.get('todos_hallazgos', []):
                hval = h.get('valor', 0) or 0
                try:
                    valor_riesgo += float(hval)
                except (TypeError, ValueError):
                    pass

    # Estadísticas del lote
    _heading(doc, '1.1 Estadísticas del Lote', level=2)
    _agregar_tabla_2col(doc, [
        ('Total facturas auditadas', total),
        ('Valor total del lote', f'${valor_total:,.0f}'),
        ('Valor bloqueado — ROJO (no radicar)', f'${valor_bloqueado:,.0f}'),
        ('Valor en riesgo de glosa estimado', f'${valor_riesgo:,.0f}'),
    ])

    # Tabla consolidada por semáforo
    _heading(doc, '1.2 Estado de Facturas por Semáforo', level=2)

    orden = sorted(resultados,
                   key=lambda r: (ORDEN_SEM.get(r.get('semaforo_global', 'VERDE'), 9),
                                  -(float(r.get('valores', {}).get('RIPS') or 0))))

    t = doc.add_table(rows=1, cols=5)
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    headers = ['Semáforo', 'Factura', 'Concepto', 'Paciente', 'Valor']
    anchos = [Cm(2.8), Cm(2.8), Cm(5.5), Cm(4.5), Cm(2.8)]
    for i, (h, w) in enumerate(zip(headers, anchos)):
        cell = t.rows[0].cells[i]
        cell.text = h
        cell.paragraphs[0].runs[0].font.bold = True
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_cell_bg(cell, '003366')
        cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
        t.columns[i].width = w

    SEM_HEX = {
        'ROJO': 'FF0000', 'AMARILLO_ALTO': 'FFC000',
        'AMARILLO': 'FFFF00', 'VERDE': '92D050', 'N/D': 'D9D9D9'
    }

    for res in orden:
        sem = res.get('semaforo_global', 'VERDE')
        v = res.get('valores', {})
        valor = float(v.get('RIPS') or v.get('XML/FEV') or v.get('SER') or 0)
        row = t.add_row()
        cells_data = [
            SEM_TEXTO.get(sem, sem),
            res.get('num_factura', ''),
            res.get('concepto_final', ''),
            res.get('paciente_display', ''),
            f'${valor:,.0f}'
        ]
        for i, val in enumerate(cells_data):
            cell = row.cells[i]
            cell.text = str(val)
            cell.paragraphs[0].runs[0].font.size = Pt(8)
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER if i in (0, 1, 4) else WD_ALIGN_PARAGRAPH.LEFT
            if i == 0:
                _set_cell_bg(cell, SEM_HEX.get(sem, 'D9D9D9'))
                cell.paragraphs[0].runs[0].font.bold = True

    doc.add_paragraph()

    # Hallazgo más frecuente
    _heading(doc, '1.3 Hallazgos Más Frecuentes', level=2)
    conteo = {}
    for res in resultados:
        for h in res.get('todos_hallazgos', []):
            if h.get('semaforo') in ('ROJO', 'AMARILLO_ALTO'):
                campo = h.get('campo', 'Sin campo')
                conteo[campo] = conteo.get(campo, 0) + 1

    if conteo:
        top = sorted(conteo.items(), key=lambda x: -x[1])[:8]
        t2 = doc.add_table(rows=1, cols=3)
        t2.style = 'Table Grid'
        for i, h in enumerate(['Hallazgo', 'Frecuencia', 'Severidad']):
            c = t2.rows[0].cells[i]
            c.text = h
            c.paragraphs[0].runs[0].font.bold = True
            _set_cell_bg(c, '0070C0')
            c.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)

        frecuencia_sem = {}
        for res in resultados:
            for h in res.get('todos_hallazgos', []):
                campo = h.get('campo', '')
                sem = h.get('semaforo', 'VERDE')
                if campo and (sem in ('ROJO', 'AMARILLO_ALTO', 'AMARILLO')):
                    if campo not in frecuencia_sem or ORDEN_SEM.get(sem, 9) < ORDEN_SEM.get(frecuencia_sem[campo], 9):
                        frecuencia_sem[campo] = sem

        for campo, freq in top:
            r = t2.add_row()
            r.cells[0].text = campo
            r.cells[1].text = str(freq)
            r.cells[2].text = SEM_TEXTO.get(frecuencia_sem.get(campo, 'AMARILLO'), '')
            r.cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            r.cells[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            sem_c = frecuencia_sem.get(campo, 'AMARILLO')
            SEM_HEX2 = {'ROJO': 'FF0000', 'AMARILLO_ALTO': 'FFC000', 'AMARILLO': 'FFFF00', 'VERDE': '92D050'}
            _set_cell_bg(r.cells[2], SEM_HEX2.get(sem_c, 'D9D9D9'))
    else:
        doc.add_paragraph('No se identificaron hallazgos críticos en el lote.')

    doc.add_paragraph()


# ─────────────────────────────────────────────────────────────────────────────
# PLAN CONSOLIDADO DE ACCIÓN
# ─────────────────────────────────────────────────────────────────────────────

def _plan_consolidado_lote(doc, resultados):
    _heading(doc, '2. Plan Consolidado de Acción', level=1)

    p = doc.add_paragraph(
        'Acciones ordenadas por criticidad. Resolver los CRÍTICOS antes de cualquier radicación. '
        'Los IMPORTANTES deben resolverse en el mismo día o la factura queda expuesta a glosa.'
    )
    p.runs[0].font.size = Pt(9)
    p.runs[0].font.italic = True
    doc.add_paragraph()

    PRIORIDAD_TEXTO = {
        'ROJO':          '1 — CRÍTICO',
        'AMARILLO_ALTO': '2 — IMPORTANTE',
        'AMARILLO':      '3 — OBSERVACIÓN',
    }

    filas = []
    for res in resultados:
        v = res.get('valores', {})
        val_fac = float(v.get('RIPS') or v.get('XML/FEV') or v.get('SER') or 0)
        for h in res.get('todos_hallazgos', []):
            sem = h.get('semaforo', 'VERDE')
            if sem not in PRIORIDAD_TEXTO:
                continue
            filas.append({
                'sem': sem,
                'factura': res.get('num_factura', ''),
                'campo': h.get('campo', ''),
                'recomendacion': h.get('recomendacion', ''),
                'val_factura': val_fac,
            })

    filas.sort(key=lambda f: (ORDEN_SEM.get(f['sem'], 9), -f['val_factura']))

    if not filas:
        doc.add_paragraph('No se identificaron acciones pendientes en este lote.')
        return

    SEM_HEX = {'ROJO': 'FF0000', 'AMARILLO_ALTO': 'FFC000', 'AMARILLO': 'FFFF00'}

    t = doc.add_table(rows=1, cols=4)
    t.style = 'Table Grid'
    for i, h in enumerate(['Prioridad', 'Factura', 'Hallazgo', 'Acción Requerida']):
        c = t.rows[0].cells[i]
        c.text = h
        c.paragraphs[0].runs[0].font.bold = True
        _set_cell_bg(c, '003366')
        c.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    anchos_plan = [Cm(3.2), Cm(2.5), Cm(5.0), Cm(7.6)]
    for i, w in enumerate(anchos_plan):
        t.columns[i].width = w

    for f in filas:
        sem = f['sem']
        row = t.add_row()
        row.cells[0].text = PRIORIDAD_TEXTO[sem]
        row.cells[1].text = f['factura']
        row.cells[2].text = f['campo']
        row.cells[3].text = f['recomendacion']
        for i in range(4):
            row.cells[i].paragraphs[0].runs[0].font.size = Pt(8)
        row.cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_cell_bg(row.cells[0], SEM_HEX.get(sem, 'D9D9D9'))
        row.cells[0].paragraphs[0].runs[0].font.bold = True

    doc.add_paragraph()


# ─────────────────────────────────────────────────────────────────────────────
# DETALLE POR FACTURA
# ─────────────────────────────────────────────────────────────────────────────

def _seccion_factura(doc, res: dict):
    num_fac = res.get('num_factura', 'DESCONOCIDA')
    concepto = res.get('concepto_final', 'PENDIENTE')
    sem_global = res.get('semaforo_global', 'VERDE')

    # Encabezado de factura
    _heading(doc, f'Factura: {num_fac}', level=1)

    # Concepto final destacado
    p = doc.add_paragraph()
    run = p.add_run(f'CONCEPTO: {concepto}   |   SEMÁFORO: {SEM_TEXTO.get(sem_global, sem_global)}')
    run.font.size = Pt(12)
    run.font.bold = True
    run.font.color.rgb = CONCEPTO_RGB.get(concepto, RGBColor(0, 0, 0))
    doc.add_paragraph()

    # 1. Identificación
    _heading(doc, 'Identificación de la Cuenta', level=2)
    docs = res.get('documentos_detectados', {})
    docs_ok = ', '.join(k.upper() for k, v in docs.items() if v) or 'N/D'
    docs_falta = ', '.join(k.upper() for k, v in docs.items() if not v) or 'Ninguno'
    _agregar_tabla_2col(doc, [
        ('Factura', num_fac),
        ('NIT Prestador', '830504400 — Centro Médico Valle de Atriz S.A.S'),
        ('Pagador / Receptor', res.get('cobertura', {}).get('receptor_xml', 'N/D')),
        ('Documentos presentes', docs_ok),
        ('Documentos faltantes', docs_falta),
    ])

    # 2. Datos del paciente
    _heading(doc, 'Datos del Paciente', level=2)
    fur_d = res.get('fur', {}).get('datos_fur', {}) or {}
    pac_rips = (res.get('_rips_data', {}).get('pacientes') or [{}])[0]
    _agregar_tabla_2col(doc, [
        ('Nombre (FUR)', fur_d.get('nombre_victima', 'N/D')),
        ('Documento (FUR)', f"{fur_d.get('tipo_doc', '')} {fur_d.get('num_doc', '')}".strip()),
        ('Documento (RIPS)', f"{pac_rips.get('tipo_doc', '')} {pac_rips.get('num_doc', '')}".strip()),
        ('Condición en accidente', fur_d.get('condicion_victima', 'N/D')),
        ('Estado aseguramiento', f"{fur_d.get('estado_aseguramiento', '')} — {res.get('fur', {}).get('estado_aseguramiento_desc', 'N/D')}"),
    ])

    # 3. Cruce de valores
    _heading(doc, 'Cruce de Valores Monetarios', level=2)
    valores = res.get('valores', {})
    sem_val = res.get('valores_semaforo', 'N/D')
    _agregar_tabla_2col(doc, [
        ('Total RIPS',          f"${float(valores.get('RIPS') or 0):,.0f}"),
        ('Total XML/FEV',       f"${float(valores.get('XML/FEV') or 0):,.0f}"),
        ('Total SER',           f"${float(valores.get('SER') or 0):,.0f}"),
        ('Total FUR',           f"${float(valores.get('FUR') or 0):,.0f}"),
        ('Total Factura PDF',   f"${float(valores.get('Factura_PDF') or 0):,.0f}" if valores.get('Factura_PDF') else 'No disponible'),
        ('Semáforo cruce',      SEM_TEXTO.get(sem_val, sem_val)),
        ('Observación',         res.get('valores_observacion', 'Sin observaciones')),
    ])

    # 4. Semáforos por sección
    _heading(doc, 'Resumen de Validaciones', level=2)
    semaforos_sec = {
        'CUV (DIAN)':           res.get('cuv', {}).get('semaforo', 'N/D') if isinstance(res.get('cuv'), dict) else 'N/D',
        'FUR':                  res.get('fur', {}).get('semaforo', 'N/D'),
        'SER':                  res.get('ser', {}).get('semaforo', 'N/D'),
        'Medicamentos/CUM':     res.get('medicamentos', {}).get('semaforo', 'N/D'),
        'Dispositivos':         res.get('dispositivos', {}).get('semaforo', 'N/D'),
        'Cobertura/Pagador':    res.get('cobertura', {}).get('semaforo', 'N/D'),
    }
    _agregar_tabla_2col(doc, [(sec, SEM_TEXTO.get(v, v)) for sec, v in semaforos_sec.items()])

    # 5. Hallazgos — solo los accionables
    todos = res.get('todos_hallazgos', [])
    accionables = [h for h in todos if h.get('semaforo') in ('ROJO', 'AMARILLO_ALTO', 'AMARILLO')]
    accionables.sort(key=lambda h: ORDEN_SEM.get(h.get('semaforo', 'VERDE'), 9))

    if accionables:
        _heading(doc, 'Hallazgos y Recomendaciones', level=2)
        for h in accionables:
            sem = h.get('semaforo', 'VERDE')
            p = doc.add_paragraph(style='List Bullet')
            run_sem = p.add_run(f'[{SEM_TEXTO.get(sem, sem)}] ')
            run_sem.font.bold = True
            run_sem.font.color.rgb = SEM_RGB.get(sem, RGBColor(0, 0, 0))
            run_campo = p.add_run(f"{h.get('campo', '')}: ")
            run_campo.font.bold = True
            p.add_run(h.get('descripcion', ''))
            p_rec = doc.add_paragraph(style='List Bullet 2')
            rec_run = p_rec.add_run(f"Acción: {h.get('recomendacion', '')}")
            rec_run.font.italic = True
            rec_run.font.size = Pt(9)
    else:
        p = doc.add_paragraph('Sin hallazgos accionables. Factura lista para radicar.')
        p.runs[0].font.color.rgb = SEM_RGB['VERDE']

    # 6. CUV
    _heading(doc, 'CUV — Código Único de Validación', level=2)
    cuv = res.get('cuv', {}) if isinstance(res.get('cuv'), dict) else {}
    _agregar_tabla_2col(doc, [
        ('ResultState',         str(cuv.get('result_state', 'N/D'))),
        ('Fecha radicación',    cuv.get('fecha_radicacion', 'N/D')),
        ('Semáforo',            SEM_TEXTO.get(cuv.get('semaforo', 'N/D'), 'N/D')),
    ])

    # 7. FUR — hallazgos relevantes
    _heading(doc, 'FUR — Hallazgos Relevantes', level=2)
    fur_hallazgos = [h for h in res.get('fur', {}).get('hallazgos', [])
                     if h.get('semaforo') in ('ROJO', 'AMARILLO_ALTO', 'AMARILLO')]
    if fur_hallazgos:
        _agregar_hallazgos_compacto(doc, fur_hallazgos)
    else:
        doc.add_paragraph('FUR sin hallazgos relevantes.')

    # 8. SER — hallazgos relevantes
    _heading(doc, 'SER — Hallazgos Relevantes', level=2)
    ser = res.get('ser', {})
    ser_hallazgos = [h for h in ser.get('hallazgos', [])
                     if h.get('semaforo') in ('ROJO', 'AMARILLO_ALTO', 'AMARILLO')]
    _agregar_tabla_2col(doc, [
        ('Total ítems SER',     ser.get('total_servicios', 0)),
        ('Ítems osteosíntesis', ser.get('tipo7_count', 0)),
        ('Total osteosíntesis', f"${ser.get('tipo7_total', 0):,.0f}"),
    ])
    if ser_hallazgos:
        _agregar_hallazgos_compacto(doc, ser_hallazgos)
    else:
        doc.add_paragraph('SER sin hallazgos relevantes.')

    # 9. Medicamentos
    meds_h = [h for h in res.get('medicamentos', {}).get('hallazgos', [])
              if h.get('semaforo') in ('ROJO', 'AMARILLO_ALTO', 'AMARILLO')]
    if meds_h:
        _heading(doc, 'Medicamentos / CUM — Hallazgos', level=2)
        _agregar_hallazgos_compacto(doc, meds_h)

    # 10. Concepto final
    _heading(doc, 'Concepto Final del Auditor', level=2)
    p = doc.add_paragraph()
    r = p.add_run(concepto)
    r.font.size = Pt(13)
    r.font.bold = True
    r.font.color.rgb = CONCEPTO_RGB.get(concepto, RGBColor(0, 0, 0))

    if 'NO RADICAR' in concepto:
        doc.add_paragraph(
            'La factura presenta inconsistencias críticas (ROJO) que son causales objetivas '
            'de glosa o devolución. Corregir todos los hallazgos ROJO antes de radicar.'
        )
    elif 'CON OBSERVACIONES' in concepto:
        doc.add_paragraph(
            'Los valores cuadran y el CUV es exitoso. Existen observaciones que requieren '
            'soporte adicional o ajustes menores. Resolver antes o durante la radicación.'
        )
    else:
        doc.add_paragraph(
            'La cuenta no presenta inconsistencias. Valores, paciente y documentación son '
            'coherentes. Puede proceder con la radicación verificando los soportes físicos.'
        )


# ─────────────────────────────────────────────────────────────────────────────
# MARCO NORMATIVO — una sola vez al final
# ─────────────────────────────────────────────────────────────────────────────

def _seccion_normatividad(doc):
    _heading(doc, 'Anexo: Marco Normativo Aplicado', level=1)

    doc.add_paragraph(
        'El presente informe se fundamenta en la normatividad vigente del Sistema General '
        'de Seguridad Social en Salud de Colombia, aplicable a las relaciones entre '
        'Instituciones Prestadoras de Servicios de Salud (IPS) y sus pagadores '
        '(EPS, aseguradoras y ADRES):'
    )
    doc.add_paragraph()

    for norma in NORMATIVA.values():
        p = doc.add_paragraph(style='List Bullet')
        p.add_run(norma['ref'] + ': ').font.bold = True
        p.add_run(norma['tema'])

    doc.add_paragraph()
    p = doc.add_paragraph()
    p.add_run('Nota aclaratoria: ').font.bold = True
    p.add_run(
        'El CUV exitoso confirma únicamente que el RIPS cumple la estructura técnica '
        'requerida. No garantiza ausencia de glosas clínicas, de cobertura, de '
        'codificación ni de soportes. La auditoría pre-radicación es complementaria '
        'y necesaria para minimizar devoluciones y glosas.'
    )

    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p.add_run(f'Informe generado: {datetime.now().strftime("%d/%m/%Y %H:%M")}  |  CMVA Auditoría v1.0')
    r.font.size = Pt(8)
    r.font.italic = True


# ─────────────────────────────────────────────────────────────────────────────
# UTILIDADES
# ─────────────────────────────────────────────────────────────────────────────

def _configurar_estilos(doc):
    style = doc.styles['Normal']
    style.font.name = 'Calibri'
    style.font.size = Pt(10)


def _titulo(doc, texto: str, size=14):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(texto)
    r.font.size = Pt(size)
    r.font.bold = True
    r.font.color.rgb = RGBColor(0, 51, 102)


def _heading(doc, texto: str, level: int = 1):
    h = doc.add_heading(texto, level=level)
    if h.runs:
        h.runs[0].font.color.rgb = RGBColor(0, 70, 127)


def _agregar_tabla_2col(doc, datos: list):
    if not datos:
        return
    table = doc.add_table(rows=len(datos), cols=2)
    table.style = 'Table Grid'
    table.columns[0].width = Cm(5.5)
    table.columns[1].width = Cm(12.0)
    for i, (label, value) in enumerate(datos):
        row = table.rows[i]
        row.cells[0].text = str(label)
        row.cells[0].paragraphs[0].runs[0].font.bold = True
        row.cells[0].paragraphs[0].runs[0].font.size = Pt(9)
        row.cells[1].text = str(value) if value is not None else 'N/D'
        row.cells[1].paragraphs[0].runs[0].font.size = Pt(9)
    doc.add_paragraph()


def _agregar_hallazgos_compacto(doc, hallazgos: list):
    for h in hallazgos:
        sem = h.get('semaforo', 'VERDE')
        p = doc.add_paragraph(style='List Bullet')
        r1 = p.add_run(f'[{SEM_TEXTO.get(sem, sem)}] ')
        r1.font.bold = True
        r1.font.color.rgb = SEM_RGB.get(sem, RGBColor(0, 0, 0))
        r1.font.size = Pt(9)
        r2 = p.add_run(f"{h.get('campo', '')}: {h.get('descripcion', '')}")
        r2.font.size = Pt(9)
        p2 = doc.add_paragraph(style='List Bullet 2')
        r3 = p2.add_run(f"Acción: {h.get('recomendacion', '')}")
        r3.font.italic = True
        r3.font.size = Pt(8)


def _set_cell_bg(cell, hex_color: str):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), hex_color)
    tcPr.append(shd)
