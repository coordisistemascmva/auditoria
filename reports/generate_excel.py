from pathlib import Path
from datetime import datetime

try:
    import openpyxl
    from openpyxl.styles import (PatternFill, Font, Alignment, Border, Side)
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.filters import AutoFilter
    OPENPYXL_OK = True
except ImportError:
    OPENPYXL_OK = False


COLORES = {
    'VERDE':         'FF92D050',
    'AMARILLO':      'FFFFFF00',
    'AMARILLO_ALTO': 'FFFFC000',
    'ROJO':          'FFFF0000',
    'HEADER':        'FF003366',
    'HEADER_TEXT':   'FFFFFFFF',
    'SUBHEADER':     'FF0070C0',
    'SUBHEADER_TEXT':'FFFFFFFF',
    'GRIS':          'FFD9D9D9',
    'GRIS_CLARO':    'FFF2F2F2',
    'NARANJA_TITULO':'FFED7D31',
}

ORDEN_SEM = {'ROJO': 0, 'AMARILLO_ALTO': 1, 'AMARILLO': 2, 'VERDE': 3, 'N/D': 4}


def _fill(color_hex):
    return PatternFill(start_color=color_hex, end_color=color_hex, fill_type='solid')


def _header_font(size=11):
    return Font(bold=True, color=COLORES['HEADER_TEXT'], size=size)


def _subheader_font(size=10):
    return Font(bold=True, color=COLORES['SUBHEADER_TEXT'], size=size)


def _bold(size=10):
    return Font(bold=True, size=size)


def _wrap(halign='left'):
    return Alignment(wrap_text=True, vertical='top', horizontal=halign)


def _center():
    return Alignment(horizontal='center', vertical='center', wrap_text=True)


def _semaforo_fill(sem: str):
    return _fill(COLORES.get(sem, COLORES['GRIS']))


def _thin_border():
    s = Side(style='thin')
    return Border(left=s, right=s, top=s, bottom=s)


def _auto_width(ws, max_col=None):
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        if max_col and col[0].column > max_col:
            break
        max_len = max(
            (len(str(cell.value)) for cell in col if cell.value),
            default=8
        )
        ws.column_dimensions[col_letter].width = min(max(max_len + 2, 10), 55)


def _write_header_row(ws, cols: list, row: int = 1, bg=None):
    bg = bg or COLORES['HEADER']
    for col_num, col_name in enumerate(cols, 1):
        cell = ws.cell(row=row, column=col_num, value=col_name)
        cell.fill = _fill(bg)
        cell.font = _header_font()
        cell.alignment = _center()
        cell.border = _thin_border()
    ws.row_dimensions[row].height = 28


def _calcular_estadisticas(resultados: list) -> dict:
    total = len(resultados)
    por_sem = {'ROJO': 0, 'AMARILLO_ALTO': 0, 'AMARILLO': 0, 'VERDE': 0}
    valor_total = 0
    valor_riesgo = 0
    valor_bloqueado = 0

    for res in resultados:
        sem = res.get('semaforo_global', 'VERDE')
        por_sem[sem] = por_sem.get(sem, 0) + 1
        v = res.get('valores', {})
        val = (v.get('RIPS') or v.get('XML/FEV') or v.get('SER') or 0)
        try:
            val = float(val)
        except (TypeError, ValueError):
            val = 0
        valor_total += val
        if sem == 'ROJO':
            valor_bloqueado += val
        elif sem in ('AMARILLO_ALTO', 'AMARILLO'):
            # Valor de la factura entera está en riesgo de glosa
            valor_riesgo += val

    return {
        'total': total,
        'por_sem': por_sem,
        'valor_total': valor_total,
        'valor_riesgo': valor_riesgo,
        'valor_bloqueado': valor_bloqueado,
    }


TIPOS_LABEL = {
    'rips': 'RIPS',
    'xml':  'XML/FEV',
    'fur':  'FUR (FURIPS1)',
    'ser':  'SER (FURIPS2)',
    'pdf':  'Factura PDF',
    'cuv':  'CUV DIAN',
}


TIPO_ENT_LABEL = {
    'EPS_CONTRATADA':   'EPS Contratada (EMSSANAR)',
    'EPS_SIN_CONTRATO': 'EPS sin Contrato',
    'ASEGURADORA':      'Aseguradora (SOAT)',
    'ADRES':            'ADRES',
}


def generate_excel(resultados: list, output_path: str,
                   entidades_resumen: list = None,
                   tipos_incluidos: list = None,
                   tipo_entidad: str = '') -> str:
    if not OPENPYXL_OK:
        return "ERROR: openpyxl no instalado. Ejecutar: pip install openpyxl"

    stats = _calcular_estadisticas(resultados)
    entidades_resumen = entidades_resumen or []
    tipos_incluidos   = tipos_incluidos or []

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # Orden de hojas: Dashboard primero, luego detalle
    _sheet_dashboard(wb, resultados, stats, entidades_resumen, tipos_incluidos, tipo_entidad)
    _sheet_resumen(wb, resultados)
    _sheet_plan_consolidado(wb, resultados)
    _sheet_hallazgos(wb, resultados)
    _sheet_cruce_valores(wb, resultados)
    _sheet_cups_soat(wb, resultados)
    _sheet_manual_consulta(wb, resultados)
    _sheet_medicamentos(wb, resultados, tipo_entidad)
    _sheet_dispositivos(wb, resultados)
    _sheet_fur(wb, resultados)
    _sheet_ser(wb, resultados)

    # Dashboard activo al abrir
    wb.active = wb['Dashboard']

    wb.save(output_path)
    return output_path


# ---------------------------------------------------------------------------
# HOJA 1: DASHBOARD — panel ejecutivo del lote
# ---------------------------------------------------------------------------

def _sheet_dashboard(wb, resultados, stats, entidades_resumen=None,
                     tipos_incluidos=None, tipo_entidad=''):
    ws = wb.create_sheet('Dashboard')
    ws.sheet_view.showGridLines = False

    fecha = datetime.now().strftime('%d/%m/%Y %H:%M')

    # ---- Título principal ----
    ws.merge_cells('A1:J1')
    c = ws['A1']
    c.value = 'CENTRO MÉDICO VALLE DE ATRIZ — INFORME DE AUDITORÍA PRE-RADICACIÓN'
    c.fill = _fill(COLORES['HEADER'])
    c.font = Font(bold=True, color='FFFFFFFF', size=14)
    c.alignment = _center()
    ws.row_dimensions[1].height = 32

    ws.merge_cells('A2:J2')
    c = ws['A2']
    tipo_label = TIPO_ENT_LABEL.get(tipo_entidad, tipo_entidad or 'No especificado')
    c.value = (f'Generado: {fecha}   |   Total facturas: {stats["total"]}   |   '
               f'Tipo auditoría: {tipo_label}')
    c.fill = _fill(COLORES['SUBHEADER'])
    c.font = Font(bold=True, color='FFFFFFFF', size=10)
    c.alignment = _center()
    ws.row_dimensions[2].height = 20

    # ---- KPI strip fila 3-4 ----
    kpis = [
        ('FACTURAS', stats['total'], COLORES['SUBHEADER']),
        ('ROJO', stats['por_sem']['ROJO'], COLORES['ROJO']),
        ('AMARILLO ALTO', stats['por_sem']['AMARILLO_ALTO'], COLORES['AMARILLO_ALTO']),
        ('AMARILLO', stats['por_sem']['AMARILLO'], COLORES['AMARILLO']),
        ('VERDE', stats['por_sem']['VERDE'], COLORES['VERDE']),
    ]
    col = 1
    for label, valor, color in kpis:
        ws.merge_cells(start_row=3, start_column=col, end_row=3, end_column=col + 1)
        ws.merge_cells(start_row=4, start_column=col, end_row=4, end_column=col + 1)
        lc = ws.cell(row=3, column=col, value=label)
        lc.fill = _fill(color)
        lc.font = Font(bold=True, color='FF000000' if color in (COLORES['AMARILLO'], COLORES['VERDE'], COLORES['AMARILLO_ALTO']) else 'FFFFFFFF', size=9)
        lc.alignment = _center()
        vc = ws.cell(row=4, column=col, value=valor)
        vc.fill = _fill(color)
        vc.font = Font(bold=True, color='FF000000' if color in (COLORES['AMARILLO'], COLORES['VERDE'], COLORES['AMARILLO_ALTO']) else 'FFFFFFFF', size=20)
        vc.alignment = _center()
        col += 2

    ws.row_dimensions[3].height = 18
    ws.row_dimensions[4].height = 38

    # ---- KPI valores fila 6-7 ----
    ws.row_dimensions[6].height = 18
    ws.row_dimensions[7].height = 28
    val_kpis = [
        ('VALOR TOTAL LOTE', stats['valor_total']),
        ('VALOR EN RIESGO DE GLOSA', stats['valor_riesgo']),
        ('VALOR BLOQUEADO (ROJO)', stats['valor_bloqueado']),
    ]
    col = 1
    for label, valor in val_kpis:
        ws.merge_cells(start_row=6, start_column=col, end_row=6, end_column=col + 2)
        ws.merge_cells(start_row=7, start_column=col, end_row=7, end_column=col + 2)
        lc = ws.cell(row=6, column=col, value=label)
        lc.fill = _fill(COLORES['GRIS'])
        lc.font = Font(bold=True, size=9)
        lc.alignment = _center()
        vc = ws.cell(row=7, column=col, value=valor)
        vc.fill = _fill(COLORES['GRIS_CLARO'])
        vc.font = Font(bold=True, size=12)
        vc.number_format = '$#,##0'
        vc.alignment = _center()
        col += 3

    # ---- Sección: documentos enviados por entidad (fila 9+) ----
    current_row = 9
    if entidades_resumen:
        ws.merge_cells(start_row=current_row, start_column=1, end_row=current_row, end_column=10)
        titulo_cell = ws.cell(row=current_row, column=1,
                              value='ALCANCE — DOCUMENTOS ENVIADOS POR ENTIDAD')
        titulo_cell.fill = _fill(COLORES['NARANJA_TITULO'])
        titulo_cell.font = Font(bold=True, color='FFFFFFFF', size=10)
        titulo_cell.alignment = _center()
        ws.row_dimensions[current_row].height = 18
        current_row += 1

        ent_headers = ['Entidad', 'Facturas', 'Tipos Solicitados', 'Tipos Recibidos', 'Tipos Faltantes']
        _write_header_row(ws, ent_headers, row=current_row, bg=COLORES['SUBHEADER'])
        current_row += 1

        for ent in entidades_resumen:
            solicitados = sorted(ent.get('tipos_solicitados', []))
            usados      = sorted(ent.get('tipos_usados', []))
            faltantes   = sorted(set(solicitados) - set(usados))
            sol_str  = ', '.join(TIPOS_LABEL.get(t, t.upper()) for t in solicitados)
            uso_str  = ', '.join(TIPOS_LABEL.get(t, t.upper()) for t in usados)
            falt_str = ', '.join(TIPOS_LABEL.get(t, t.upper()) for t in faltantes) or '—'

            row_vals = [
                ent.get('nombre', ''),
                ent.get('total_facturas', 0),
                sol_str,
                uso_str,
                falt_str,
            ]
            for ci, val in enumerate(row_vals, 1):
                cell = ws.cell(row=current_row, column=ci, value=val)
                cell.alignment = _wrap()
                cell.border = _thin_border()
                if ci == 2:
                    cell.alignment = _center()
                    cell.font = Font(bold=True, size=10)
                if ci == 5 and faltantes:
                    cell.fill = _fill(COLORES['AMARILLO_ALTO'])
                    cell.font = Font(bold=True, size=9)
            current_row += 1

        ws.column_dimensions['A'].width = 28
        ws.column_dimensions['B'].width = 10
        ws.column_dimensions['C'].width = 36
        ws.column_dimensions['D'].width = 36
        ws.column_dimensions['E'].width = 28
        current_row += 1  # spacer

    # ---- Tabla consolidada ----
    ws.row_dimensions[current_row].height = 14
    header_row = current_row + 1
    data_start  = current_row + 2

    headers = ['Semáforo', 'Factura', 'Concepto Final', 'Paciente',
               'Valor', 'Hallazgos Rojos', 'Hallazgos Amar.', 'Docs',
               'CUV', 'Acciones Pendientes']
    _write_header_row(ws, headers, row=header_row)

    orden = sorted(resultados,
                   key=lambda r: (ORDEN_SEM.get(r.get('semaforo_global', 'VERDE'), 9),
                                  -(float(r.get('valores', {}).get('RIPS') or 0))))

    _es_eps = tipo_entidad in ('EPS_CONTRATADA', 'EPS_SIN_CONTRATO')

    for row_num, res in enumerate(orden, data_start):
        sem = res.get('semaforo_global', 'VERDE')
        todos = res.get('todos_hallazgos', [])
        rojos = sum(1 for h in todos if h.get('semaforo') == 'ROJO')
        amarillos = sum(1 for h in todos if h.get('semaforo') in ('AMARILLO', 'AMARILLO_ALTO'))
        docs = res.get('documentos_detectados', {})
        # Para EPS, FUR y SER no aplican — excluirlos del conteo
        docs_filtrados = {k: v for k, v in docs.items()
                          if not (_es_eps and k in ('fur', 'ser'))}
        docs_ok = sum(1 for v in docs_filtrados.values() if v)
        docs_total = len(docs_filtrados)
        v = res.get('valores', {})
        valor = v.get('RIPS') or v.get('XML/FEV') or v.get('SER') or 0
        acciones = '; '.join(
            h.get('recomendacion', '')[:60]
            for h in todos
            if h.get('semaforo') in ('ROJO', 'AMARILLO_ALTO')
        )[:120]

        row_data = [
            sem,
            res.get('num_factura', ''),
            res.get('concepto_final', ''),
            res.get('paciente_display', ''),
            valor,
            rojos,
            amarillos,
            f'{docs_ok}/{docs_total}',
            res.get('cuv', {}).get('semaforo', 'N/D') if isinstance(res.get('cuv'), dict) else 'N/D',
            acciones
        ]

        for col_num, val in enumerate(row_data, 1):
            cell = ws.cell(row=row_num, column=col_num, value=val)
            cell.alignment = _wrap()
            cell.border = _thin_border()
            if col_num == 1:
                cell.fill = _semaforo_fill(sem)
                cell.font = Font(bold=True, size=9)
                cell.alignment = _center()
            if col_num == 5:
                cell.number_format = '$#,##0'
            if col_num in (6, 7):
                cell.alignment = _center()
                if col_num == 6 and val > 0:
                    cell.fill = _fill(COLORES['ROJO'])
                elif col_num == 7 and val > 0:
                    cell.fill = _fill(COLORES['AMARILLO_ALTO'])

    # Anchos columna dashboard (si no ya seteados por sección entidades)
    if not entidades_resumen:
        anchos = [14, 12, 32, 24, 16, 12, 12, 8, 10, 50]
        for i, w in enumerate(anchos, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
    else:
        # Columnas F-J que la sección entidades no ajustó
        for i, w in enumerate([16, 12, 12, 8, 10, 50], 5):
            ws.column_dimensions[get_column_letter(i)].width = w

    ws.freeze_panes = f'A{data_start}'


# ---------------------------------------------------------------------------
# HOJA 2: RESUMEN — una fila por factura
# ---------------------------------------------------------------------------

def _sheet_resumen(wb, resultados):
    ws = wb.create_sheet('Resumen')
    ws.freeze_panes = 'A2'

    cols = ['Factura', 'Semáforo', 'Concepto Final', 'Paciente',
            'Valor RIPS', 'Valor XML', 'Valor SER', 'Valor FUR', 'Valor PDF',
            'CUV', 'Docs Detectados', 'Total Hallazgos', 'Rojos', 'Amarillos']
    _write_header_row(ws, cols)

    orden = sorted(resultados,
                   key=lambda r: ORDEN_SEM.get(r.get('semaforo_global', 'VERDE'), 9))

    for r_num, res in enumerate(orden, 2):
        sem = res.get('semaforo_global', 'VERDE')
        valores = res.get('valores', {})
        todos = res.get('todos_hallazgos', [])
        rojos = sum(1 for h in todos if h.get('semaforo') == 'ROJO')
        amarillos = sum(1 for h in todos if h.get('semaforo') in ('AMARILLO', 'AMARILLO_ALTO'))
        docs = res.get('documentos_detectados', {})
        docs_str = '/'.join(k.upper() for k, v in docs.items() if v)

        row_data = [
            res.get('num_factura', ''),
            sem,
            res.get('concepto_final', ''),
            res.get('paciente_display', ''),
            valores.get('RIPS', ''),
            valores.get('XML/FEV', ''),
            valores.get('SER', ''),
            valores.get('FUR', ''),
            valores.get('Factura_PDF', ''),
            res.get('cuv', {}).get('semaforo', 'N/D') if isinstance(res.get('cuv'), dict) else 'N/D',
            docs_str,
            len(todos), rojos, amarillos
        ]

        for col_num, val in enumerate(row_data, 1):
            cell = ws.cell(row=r_num, column=col_num, value=val)
            cell.alignment = _wrap()
            cell.border = _thin_border()
            if col_num == 2:
                cell.fill = _semaforo_fill(sem)
                cell.font = _bold()
                cell.alignment = _center()
            if col_num in (5, 6, 7, 8, 9):
                cell.number_format = '$#,##0'

    _auto_width(ws)


# ---------------------------------------------------------------------------
# HOJA 3: PLAN CONSOLIDADO — todas las acciones de todo el lote, por prioridad
# ---------------------------------------------------------------------------

def _sheet_plan_consolidado(wb, resultados):
    ws = wb.create_sheet('Plan_Consolidado')
    ws.freeze_panes = 'A2'

    cols = ['Prioridad', 'Entidad', 'Factura', 'Semáforo', 'Campo / Hallazgo',
            'Descripción', 'Acción Requerida', 'Valor Factura en Riesgo',
            'Norma Asociada', 'Responsable', 'Estado']
    _write_header_row(ws, cols)

    PRIORIDAD = {
        'ROJO': '1 — CRÍTICO (bloquea radicación)',
        'AMARILLO_ALTO': '2 — IMPORTANTE (riesgo glosa alto)',
        'AMARILLO': '3 — OBSERVACIÓN (riesgo medio/bajo)',
    }

    # Recolectar todos los hallazgos accionables del lote, ordenados
    filas = []
    for res in resultados:
        factura = res.get('num_factura', '')
        entidad  = res.get('entidad', '')
        for h in res.get('todos_hallazgos', []):
            sem = h.get('semaforo', 'VERDE')
            if sem not in PRIORIDAD:
                continue
            v = res.get('valores', {})
            val_factura = v.get('RIPS') or v.get('XML/FEV') or v.get('SER') or 0
            try:
                val_factura = float(val_factura or 0)
            except (TypeError, ValueError):
                val_factura = 0
            # Valor en riesgo = valor de la factura completa (si no se corrige, la factura se glosa)
            # ROJO / AMARILLO_ALTO → 100% del valor; AMARILLO → 30% (riesgo parcial)
            if sem == 'ROJO':
                valor_riesgo_fila = val_factura
            elif sem == 'AMARILLO_ALTO':
                valor_riesgo_fila = val_factura
            else:  # AMARILLO
                valor_riesgo_fila = round(val_factura * 0.30, 0)
            filas.append({
                'sem': sem,
                'entidad': entidad,
                'factura': factura,
                'campo': h.get('campo', ''),
                'descripcion': h.get('descripcion', ''),
                'recomendacion': h.get('recomendacion', ''),
                'valor_riesgo': valor_riesgo_fila,
                'norma': h.get('norma', 'Res. 2275/2023'),
                'val_factura': val_factura,
            })

    filas.sort(key=lambda f: (ORDEN_SEM.get(f['sem'], 9), -float(f['val_factura'] or 0)))

    for row_num, f in enumerate(filas, 2):
        sem = f['sem']
        row_data = [
            PRIORIDAD[sem],
            f['entidad'],
            f['factura'],
            sem,
            f['campo'],
            f['descripcion'],
            f['recomendacion'],
            f['valor_riesgo'],
            f['norma'],
            'Auditor de cuentas',
            'Pendiente'
        ]
        for col_num, val in enumerate(row_data, 1):
            cell = ws.cell(row=row_num, column=col_num, value=val)
            cell.alignment = _wrap()
            cell.border = _thin_border()
            if col_num == 4:  # Semáforo ahora en col 4
                cell.fill = _semaforo_fill(sem)
                cell.font = _bold()
                cell.alignment = _center()
            if col_num == 1:
                cell.font = _bold()
            if col_num == 8:  # Valor ahora en col 8
                cell.number_format = '$#,##0'

    # Anchos fijos para legibilidad
    anchos = [28, 20, 12, 14, 28, 55, 55, 14, 24, 20, 12]
    for i, w in enumerate(anchos, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ---------------------------------------------------------------------------
# HOJA 4: HALLAZGOS DETALLE
# ---------------------------------------------------------------------------

def _sheet_hallazgos(wb, resultados):
    ws = wb.create_sheet('Hallazgos')
    ws.freeze_panes = 'A2'

    cols = ['Entidad', 'Factura', 'ID Hallazgo', 'Documento', 'Campo',
            'Semáforo', 'Riesgo Glosa',
            'Descripción', 'Recomendación', 'Estado']
    _write_header_row(ws, cols)

    orden = sorted(resultados,
                   key=lambda r: ORDEN_SEM.get(r.get('semaforo_global', 'VERDE'), 9))

    row_num = 2
    for res in orden:
        factura = res.get('num_factura', '')
        entidad  = res.get('entidad', '')
        hallazgos_ord = sorted(
            res.get('todos_hallazgos', []),
            key=lambda h: ORDEN_SEM.get(h.get('semaforo', 'VERDE'), 9)
        )
        for h in hallazgos_ord:
            sem = h.get('semaforo', 'VERDE')
            row_data = [
                entidad,
                factura,
                h.get('id', ''),
                h.get('documento', ''),
                h.get('campo', ''),
                sem,
                h.get('riesgo_glosa', ''),
                h.get('descripcion', ''),
                h.get('recomendacion', ''),
                h.get('estado', 'Pendiente')
            ]
            for col_num, val in enumerate(row_data, 1):
                cell = ws.cell(row=row_num, column=col_num, value=val)
                cell.alignment = _wrap()
                cell.border = _thin_border()
                if col_num == 6:  # Semáforo ahora col 6
                    cell.fill = _semaforo_fill(sem)
                    cell.font = _bold()
                    cell.alignment = _center()
            row_num += 1

    anchos = [20, 12, 24, 16, 28, 14, 12, 55, 55, 12]
    for i, w in enumerate(anchos, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ---------------------------------------------------------------------------
# HOJA 5: CRUCE DE VALORES
# ---------------------------------------------------------------------------

def _sheet_cruce_valores(wb, resultados):
    ws = wb.create_sheet('Cruce_Valores')
    ws.freeze_panes = 'A2'

    cols = ['Entidad', 'Factura', 'Valor RIPS', 'Valor XML/FEV', 'Valor SER',
            'Valor FUR', 'Valor PDF', 'Diferencia Máx',
            'Semáforo', 'Observación']
    _write_header_row(ws, cols)

    for r_num, res in enumerate(resultados, 2):
        v = res.get('valores', {})
        vals = [float(v.get(k) or 0) for k in ('RIPS', 'XML/FEV', 'SER', 'FUR', 'Factura_PDF')]
        vals_nz = [x for x in vals if x > 0]
        diff = (max(vals_nz) - min(vals_nz)) if len(vals_nz) > 1 else 0
        sem = res.get('valores_semaforo', 'VERDE')

        row_data = [
            res.get('entidad', ''),
            res.get('num_factura', ''),
            v.get('RIPS', ''), v.get('XML/FEV', ''), v.get('SER', ''),
            v.get('FUR', ''), v.get('Factura_PDF', ''),
            diff, sem, res.get('valores_observacion', '')
        ]
        for col_num, val in enumerate(row_data, 1):
            cell = ws.cell(row=r_num, column=col_num, value=val)
            cell.alignment = _wrap()
            cell.border = _thin_border()
            if col_num == 9:  # Semáforo ahora col 9
                cell.fill = _semaforo_fill(sem)
                cell.alignment = _center()
            if col_num in (3, 4, 5, 6, 7, 8):
                cell.number_format = '$#,##0'

    _auto_width(ws)


# ---------------------------------------------------------------------------
# HOJA 6: CRUCE CUPS / SOAT — homologación y tarifas
# ---------------------------------------------------------------------------

def _sheet_cups_soat(wb, resultados):
    ws = wb.create_sheet('Cruce_CUPS_SOAT')
    ws.freeze_panes = 'A2'

    cols = [
        'Entidad', 'Factura', 'Consecutivo',
        'Código CUPS', 'Descripción CUPS',
        'SOAT Esperado (homolog.)', 'Descripción SOAT',
        'SOAT en XML', 'SOAT en FURIPS2',
        'Valor RIPS\n(vrServicio)',
        'Valor XML\n(COP)',
        'Valor FURIPS2\n(campo 7)',
        'Valor Ref. Tarifa',
        'Tipo validación', 'Semáforo', 'Observación'
    ]
    _write_header_row(ws, cols)

    r_num = 2
    for res in resultados:
        entidad = res.get('entidad', '')
        cups_result = res.get('cups_soat', {})
        tabla = cups_result.get('tabla', [])
        if not tabla:
            continue
        for fila in tabla:
            sem     = fila.get('semaforo', 'VERDE')
            vr_rips = fila.get('valor_rips', 0)
            row_data = [
                entidad,
                fila.get('factura', ''),
                fila.get('consecutivo', ''),
                fila.get('cups', ''),
                fila.get('descripcion_cups', ''),
                fila.get('soat_esperado', ''),
                fila.get('descripcion_soat', ''),
                fila.get('soat_xml', ''),
                fila.get('soat_furips2', ''),
                vr_rips,
                fila.get('valor_xml', vr_rips),
                fila.get('valor_furips2', 0) or 0,
                fila.get('valor_ref', ''),
                fila.get('tipo_val', ''),
                sem,
                fila.get('observacion', ''),
            ]
            for col_num, val in enumerate(row_data, 1):
                cell = ws.cell(row=r_num, column=col_num, value=val)
                cell.alignment = _wrap()
                cell.border = _thin_border()
                if col_num == 15:   # Semáforo
                    cell.fill = _semaforo_fill(sem)
                    cell.alignment = _center()
                if col_num in (10, 11, 12, 13):
                    try:
                        cell.number_format = '$#,##0'
                    except Exception:
                        pass
            r_num += 1

    _auto_width(ws)


# ---------------------------------------------------------------------------
# HOJA 7: MANUAL CONSULTA — cruce 4 fuentes de valor para cada SOAT cobrado
# ---------------------------------------------------------------------------

def _sheet_manual_consulta(wb, resultados):
    """
    Muestra por cada procedimiento facturado:
      - Código CUPS / SOAT
      - Valor RIPS (vrServicio), Valor XML (COP), Valor FURIPS2 campo 7
      - Valor Manual Tarifario SOAT (Valor_Total de la hoja Manual_Consulta)
      - Diferencia y % vs tarifa
    """
    ws = wb.create_sheet('Manual_Consulta')
    ws.freeze_panes = 'A2'

    cols = [
        'Entidad', 'Factura', 'Consecutivo',
        'Código CUPS', 'Descripción CUPS',
        'Código SOAT', 'Descripción SOAT',
        'Valor RIPS\n(vrServicio)',
        'Valor XML\n(currencyID="COP")',
        'Valor FURIPS2\n(campo 7)',
        'Valor Manual\nTarifario SOAT',
        'Diferencia\nvs Tarifa',
        '% Diferencia\nvs Tarifa',
        'Semáforo', 'Observación',
    ]
    _write_header_row(ws, cols)

    r_num = 2
    for res in resultados:
        entidad = res.get('entidad', '')
        cups_result = res.get('cups_soat', {})
        tabla = cups_result.get('tabla', [])
        if not tabla:
            continue
        for fila in tabla:
            sem      = fila.get('semaforo', 'VERDE')
            vr_rips  = fila.get('valor_rips', 0) or 0
            vr_xml   = fila.get('valor_xml', vr_rips) or vr_rips
            vr_fur   = fila.get('valor_furips2', 0) or 0
            vr_man   = fila.get('valor_manual') or fila.get('valor_ref')

            diff = ''
            pct  = ''
            if vr_man and vr_man > 0:
                d   = vr_rips - vr_man
                pct_v = d / vr_man * 100
                diff = round(d, 0)
                pct  = f'{pct_v:.1f}%'

            row_data = [
                entidad,
                fila.get('factura', ''),
                fila.get('consecutivo', ''),
                fila.get('cups', ''),
                fila.get('descripcion_cups', ''),
                fila.get('soat_esperado', ''),
                fila.get('descripcion_soat', ''),
                vr_rips,
                vr_xml,
                vr_fur,
                vr_man if vr_man is not None else '',
                diff,
                pct,
                sem,
                fila.get('observacion', ''),
            ]
            for col_num, val in enumerate(row_data, 1):
                cell = ws.cell(row=r_num, column=col_num, value=val)
                cell.alignment = _wrap()
                cell.border    = _thin_border()
                if col_num == 14:   # Semáforo
                    cell.fill = _semaforo_fill(sem)
                    cell.alignment = _center()
                if col_num in (8, 9, 10, 11, 12):
                    try:
                        cell.number_format = '$#,##0'
                    except Exception:
                        pass
            r_num += 1

    _auto_width(ws)


# ---------------------------------------------------------------------------
# HOJA: MEDICAMENTOS / CUM
# ---------------------------------------------------------------------------

def _sheet_medicamentos(wb, resultados, tipo_entidad: str = ''):
    ws = wb.create_sheet('Medicamentos_CUM')
    ws.freeze_panes = 'A2'

    es_eps = tipo_entidad in ('EPS_CONTRATADA', 'EPS_SIN_CONTRATO')

    if es_eps:
        cols = ['Entidad', 'Factura', 'Medicamento (RIPS)',
                'CUM RIPS',
                'Cant. RIPS', 'V.Unit RIPS', 'Valor Total RIPS',
                'En XML', 'En Factura PDF',
                'Semáforo', 'Observación']
    else:
        cols = ['Entidad', 'Factura', 'Medicamento (RIPS)', 'Medicamento (FURIPS2)',
                'CUM RIPS', 'CUM FURIPS2',
                'Cant. RIPS (total fac.)', 'Cant. FURIPS2 (campo 6)',
                'V.Unit RIPS (vrUnitMed.)', 'V.Unit FURIPS2 (campo 7)',
                'Valor Total RIPS', 'Valor Total FURIPS2 (campo 9)',
                'Semáforo', 'Observación']
    _write_header_row(ws, cols)

    row_num = 2
    for res in resultados:
        tabla = res.get('medicamentos', {}).get('tabla', [])
        entidad = res.get('entidad', '')
        for med in tabla:
            sem = med.get('semaforo', 'VERDE')

            if es_eps:
                en_xml = med.get('en_xml')
                en_pdf = med.get('en_pdf')
                en_rips = bool(med.get('cum_rips'))
                if sem == 'ROJO' and not en_rips:
                    obs = 'CUM facturado en XML/PDF pero no documentado en RIPS'
                elif sem == 'AMARILLO_ALTO':
                    obs = 'CUM en RIPS pero ausente en XML — verificar si debe facturarse'
                elif sem == 'AMARILLO' and not en_pdf:
                    obs = 'CUM en RIPS y XML pero ausente en Factura PDF'
                else:
                    obs = ''
                row_data = [
                    entidad,
                    res.get('num_factura', ''),
                    med.get('nombre_rips', ''),
                    med.get('cum_rips', ''),
                    med.get('cantidad_rips', 0) or 0,
                    med.get('valor_unit_rips', 0) or 0,
                    med.get('valor_rips', 0) or 0,
                    '✓' if en_xml else '✗',
                    '✓' if en_pdf else '✗',
                    sem, obs
                ]
                col_sem = 10
                cols_moneda = (6, 7)
                cols_centro = (5, 8, 9)
            else:
                row_data = [
                    entidad,
                    res.get('num_factura', ''),
                    med.get('nombre_rips', ''),
                    med.get('nombre_ser', ''),
                    med.get('cum_rips', ''),
                    med.get('cum_ser', ''),
                    med.get('cantidad_rips', 0) or 0,
                    med.get('cantidad_ser', 0) or 0,
                    med.get('valor_unit_rips', 0) or 0,
                    med.get('valor_unit_ser', 0) or 0,
                    med.get('valor_rips', 0) or 0,
                    med.get('valor_ser', 0) or 0,
                    sem, ''
                ]
                col_sem = 13
                cols_moneda = (9, 10, 11, 12)
                cols_centro = (7, 8)

            for col_num, val in enumerate(row_data, 1):
                cell = ws.cell(row=row_num, column=col_num, value=val)
                cell.alignment = _wrap()
                cell.border = _thin_border()
                if col_num == col_sem:
                    cell.fill = _semaforo_fill(sem)
                    cell.alignment = _center()
                if col_num in cols_moneda:
                    cell.number_format = '$#,##0'
                if col_num in cols_centro:
                    cell.alignment = _center()
            row_num += 1

    if es_eps:
        anchos = [20, 12, 36, 16, 12, 18, 18, 10, 12, 14, 30]
    else:
        anchos = [20, 12, 32, 32, 14, 14, 14, 14, 18, 18, 18, 18, 14, 30]
    for i, w in enumerate(anchos, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    _auto_width(ws)


# ---------------------------------------------------------------------------
# HOJA 7: DISPOSITIVOS / SUMINISTROS
# ---------------------------------------------------------------------------

def _sheet_dispositivos(wb, resultados):
    ws = wb.create_sheet('Dispositivos_Suministros')
    ws.freeze_panes = 'A2'

    cols = ['Entidad', 'Factura', 'Tipo', 'Código', 'Descripción', 'Cantidad',
            'Valor Unit', 'Valor Total', 'Semáforo', 'Verificación requerida', 'Norma']
    _write_header_row(ws, cols)

    TIPO_DESC = {'5': 'Suministros/Dispositivos no implantables',
                 '7': 'Material osteosíntesis/implantes'}

    # Circular ADRES 003/2026: campo código vacío es NORMAL para tipos 5 y 7.
    # Lo que se verifica es que los soportes físicos estén disponibles.
    TIPO_VERIFICACION = {
        '5': ('Verificar que la descripción coincide con el material efectivamente utilizado '
              'y que cuenta con soporte de consumo (hoja de gasto o nota de enfermería).'),
        '7': ('OBLIGATORIO adjuntar por cada pieza: (1) Sticker con lote y referencia del '
              'fabricante, (2) Registro INVIMA vigente, (3) Hoja de gasto quirúrgico, '
              '(4) Nota/informe quirúrgico que mencione la pieza, (5) Factura del proveedor. '
              'ADRES glosa el 100% sin estos soportes. '
              'Nota: campo código vacío es correcto per Circ. 003/2026.'),
    }
    TIPO_NORMA = {
        '5': 'Res. 5015/2021 Art. 12 / Circ. ADRES 003/2026',
        '7': 'Dec. 4725/2005 / Circ. ADRES 003/2026 / Circ. ADRES 022',
    }

    row_num = 2
    for res in resultados:
        get_svcs = res.get('_ser_data', {}).get('get_servicios_factura')
        if not callable(get_svcs):
            continue
        svcs = get_svcs(res.get('num_factura', ''))
        entidad = res.get('entidad', '')
        for svc in svcs:
            tipo = svc.get('tipo_servicio', '')
            if tipo not in ('5', '7'):
                continue
            sem = 'AMARILLO' if tipo == '5' else 'AMARILLO_ALTO'
            row_data = [
                entidad,
                res.get('num_factura', ''),
                f'Tipo {tipo} — {TIPO_DESC.get(tipo, "")}',
                svc.get('codigo', '') or '(vacío — correcto por norma)',
                svc.get('descripcion', ''),
                svc.get('cantidad', ''),
                svc.get('valor_unitario_facturado', ''),
                svc.get('valor_total_reclamado', ''),
                sem,
                TIPO_VERIFICACION.get(tipo, ''),
                TIPO_NORMA.get(tipo, ''),
            ]
            for col_num, val in enumerate(row_data, 1):
                cell = ws.cell(row=row_num, column=col_num, value=val)
                cell.alignment = _wrap()
                cell.border = _thin_border()
                if col_num == 9:  # Semáforo ahora col 9
                    cell.fill = _semaforo_fill(sem)
                    cell.alignment = _center()
                if col_num in (7, 8):
                    cell.number_format = '$#,##0'
            row_num += 1

    anchos_disp = [20, 12, 30, 24, 32, 8, 12, 14, 14, 55, 30]
    for i, w in enumerate(anchos_disp, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    _auto_width(ws)


# ---------------------------------------------------------------------------
# HOJA 8: FUR
# ---------------------------------------------------------------------------

def _sheet_fur(wb, resultados):
    ws = wb.create_sheet('FUR')
    ws.freeze_panes = 'A2'

    cols = ['Factura', 'Semáforo', 'Paciente', 'Tipo Doc', 'Núm Doc',
            'Fecha Nac', 'Sexo', 'Condición', 'Estado Aseguramiento',
            'Fecha Evento', 'Municipio Evento', 'Placa',
            'Núm SIRAS', 'Valor Facturado', 'Valor Reclamado']
    _write_header_row(ws, cols)

    CONDICION = {'1': 'Conductor', '2': 'Pasajero', '3': 'Peatón',
                 '4': 'Ciclista', '5': 'Motociclista'}
    ESTADO = {'1': 'EPS Contributivo', '2': 'ADRES/SOAT',
              '3': 'Evento catastrófico', '4': 'No asegurado'}

    r_num = 2
    for res in resultados:
        fur = res.get('fur', {}).get('datos_fur', {}) or {}
        if not fur:
            continue  # EPS o factura sin FUR — no escribir fila vacía
        sem = res.get('fur', {}).get('semaforo', 'N/D')
        row_data = [
            res.get('num_factura', ''), sem,
            fur.get('nombre_victima', ''),
            fur.get('tipo_doc', ''), fur.get('num_doc', ''),
            fur.get('fecha_nacimiento', ''), fur.get('sexo', ''),
            CONDICION.get(fur.get('condicion_victima', ''), fur.get('condicion_victima', '')),
            ESTADO.get(fur.get('estado_aseguramiento', ''), fur.get('estado_aseguramiento', '')),
            fur.get('fecha_evento', ''), fur.get('municipio_evento', ''),
            fur.get('placa_victima', ''),
            fur.get('numero_siras', ''),
            fur.get('valor_facturado', ''), fur.get('valor_reclamado', '')
        ]
        for col_num, val in enumerate(row_data, 1):
            cell = ws.cell(row=r_num, column=col_num, value=val)
            cell.alignment = _wrap()
            cell.border = _thin_border()
            if col_num == 2:
                cell.fill = _semaforo_fill(sem)
                cell.alignment = _center()
            if col_num in (15, 16):
                cell.number_format = '$#,##0'
        r_num += 1

    _auto_width(ws)


# ---------------------------------------------------------------------------
# HOJA 9: SER — detalle de servicios
# ---------------------------------------------------------------------------

def _sheet_ser(wb, resultados):
    ws = wb.create_sheet('SER')
    ws.freeze_panes = 'A2'

    cols = ['Factura', 'Consecutivo', 'Tipo', 'Descripción Tipo',
            'Código', 'Descripción', 'Cantidad', 'V.Unit Fact',
            'V.Total Fact', 'V.Total Rec', 'Semáforo']
    _write_header_row(ws, cols)

    TIPO_DESC = {
        '1': 'Medicamentos', '2': 'Procedimientos/SOAT',
        '5': 'Suministros', '6': 'Especiales ADRES', '7': 'Osteosíntesis'
    }
    SEM_POR_TIPO = {'1': 'VERDE', '2': 'VERDE', '5': 'AMARILLO',
                    '6': 'AMARILLO', '7': 'AMARILLO_ALTO'}

    row_num = 2
    for res in resultados:
        svcs = res.get('ser', {}).get('servicios', [])
        if not svcs:
            continue
        num_fac = res.get('num_factura', '').upper()
        for svc in svcs:
            if svc.get('num_factura', '').upper() != num_fac:
                continue
            tipo = svc.get('tipo_servicio', '')
            sem = SEM_POR_TIPO.get(tipo, 'VERDE')
            row_data = [
                num_fac, svc.get('consecutivo', ''), tipo,
                TIPO_DESC.get(tipo, f'Tipo {tipo}'),
                svc.get('codigo', ''), svc.get('descripcion', ''),
                svc.get('cantidad', ''),
                svc.get('valor_unitario_facturado', ''),
                svc.get('valor_total_facturado', ''),
                svc.get('valor_total_reclamado', ''), sem
            ]
            for col_num, val in enumerate(row_data, 1):
                cell = ws.cell(row=row_num, column=col_num, value=val)
                cell.alignment = _wrap()
                cell.border = _thin_border()
                if col_num == 11:
                    cell.fill = _semaforo_fill(sem)
                    cell.alignment = _center()
                if col_num in (8, 9, 10):
                    cell.number_format = '$#,##0'
            row_num += 1

    _auto_width(ws)
