import re
from pathlib import Path
from typing import Optional


def read_pdf_factura(filepath: str) -> Optional[dict]:
    """
    Lee factura PDF y extrae: numero, total, paciente, pagador.
    Usa pdfplumber como primera opcion, PyMuPDF como fallback.
    """
    result = {
        'num_factura': None,
        'total': None,
        'subtotal': None,
        'total_con_impuesto': None,
        'total_a_pagar': None,
        'paciente_nombre': None,
        'paciente_doc': None,
        'pagador': None,
        'regimen': None,
        'plan': None,
        'fecha': None,
        'texto_completo': '',
        'error': None
    }

    fname = Path(filepath).stem
    m = re.search(r'(FE\d+)', fname, re.IGNORECASE)
    if m:
        result['num_factura'] = m.group(1).upper()

    texto = ''
    try:
        import pdfplumber
        with pdfplumber.open(filepath) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    texto += t + '\n'
    except Exception:
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(filepath)
            for page in doc:
                texto += page.get_text() + '\n'
            doc.close()
        except Exception as e2:
            result['error'] = str(e2)
            return result

    result['texto_completo'] = texto
    result['items'] = _extraer_items_pdf(texto)

    # Extraer numero de factura del texto
    m_fac = re.search(r'(FE\d{5,8})', texto, re.IGNORECASE)
    if m_fac:
        result['num_factura'] = m_fac.group(1).upper()

    # Extraer valores monetarios
    def _parse_amount(raw: str) -> Optional[float]:
        """Detecta formato colombiano (1.234,56) o anglosajón (1,234.56) y convierte."""
        raw = raw.strip()
        if not raw:
            return None
        last_dot   = raw.rfind('.')
        last_comma = raw.rfind(',')
        if last_dot > last_comma:
            # Formato anglosajón: 609,824.00 — coma=miles, punto=decimal
            cleaned = raw.replace(',', '')
        elif last_comma > last_dot:
            # Formato colombiano: 609.824,00 — punto=miles, coma=decimal
            cleaned = raw.replace('.', '').replace(',', '.')
        elif last_dot >= 0:
            # Solo puntos: determinar si es miles (3 dígitos tras último punto)
            after = raw[last_dot + 1:]
            cleaned = raw.replace('.', '') if len(after) == 3 else raw
        else:
            # Solo comas o ninguno
            cleaned = raw.replace(',', '')
        try:
            return float(cleaned)
        except ValueError:
            return None

    def extract_amount(pattern: str) -> Optional[float]:
        m = re.search(pattern, texto, re.IGNORECASE)
        if m:
            return _parse_amount(m.group(1))
        return None

    patterns_total = [
        r'TOTAL\s+A\s+PAGAR[:\s]*\$?\s*([\d.,]+)',
        r'VALOR\s+TOTAL[:\s]*\$?\s*([\d.,]+)',
        r'TOTAL[:\s]*\$?\s*([\d.,]+)',
    ]
    for pat in patterns_total:
        val = extract_amount(pat)
        if val and val > 0:
            result['total'] = val
            result['total_a_pagar'] = val
            break

    subtotal = extract_amount(r'SUBTOTAL[:\s]*\$?\s*([\d.,]+)')
    if subtotal:
        result['subtotal'] = subtotal

    # Fecha
    fecha_m = re.search(r'FECHA[:\s]*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})', texto, re.IGNORECASE)
    if fecha_m:
        result['fecha'] = fecha_m.group(1)

    # Pagador / receptor
    pag_patterns = [
        r'ADRES', r'EPS\s+\w+', r'POSITIVA', r'SURA', r'COMPENSAR', r'COLSANITAS',
        r'FONDO\s+\w+', r'ASEGURADORA', r'SEGUROS'
    ]
    for pat in pag_patterns:
        if re.search(pat, texto, re.IGNORECASE):
            result['pagador'] = re.search(pat, texto, re.IGNORECASE).group(0)
            break

    # Regimen / plan
    if re.search(r'PBS|PLAN\s+DE\s+BENEFICIOS', texto, re.IGNORECASE):
        result['plan'] = 'PBS'
    elif re.search(r'SOAT|ACCIDENTE\s+DE\s+TRANSITO', texto, re.IGNORECASE):
        result['plan'] = 'SOAT/ADRES'

    if re.search(r'CONTRIBUTIVO', texto, re.IGNORECASE):
        result['regimen'] = 'Contributivo'
    elif re.search(r'SUBSIDIADO', texto, re.IGNORECASE):
        result['regimen'] = 'Subsidiado'
    elif re.search(r'ADRES|SOAT', texto, re.IGNORECASE):
        result['regimen'] = 'ADRES/SOAT'

    return result


def _extraer_items_pdf(texto: str) -> list:
    """
    Extrae ítems de la factura PDF buscando líneas con código CUM.
    Patrón CUM colombiano: 5-8 dígitos, guión, 1-2 dígitos.
    Retorna lista de dicts {codigo, descripcion, cantidad, valor}.
    """
    CUM_RE    = re.compile(r'\b(\d{5,8}-\d{1,2})\b')
    _TIENE_LETRA = re.compile(r'[A-Za-záéíóúÁÉÍÓÚñÑ]')
    # Valor con separador de miles: 5,775.00 / 11.550,00 / 1.234.567
    _MILES_RE = re.compile(r'^\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?$')
    # Número con exactamente 2 decimales tipo precio: 2.00 / 1,50 / 750.00
    # (concentraciones farmacéuticas usan 1 decimal: 0.9, 7.5)
    _PRECIO2D_RE = re.compile(r'^\d+[.,]\d{2}$')

    def _limpiar_misma_linea(linea_sin_cum: str) -> str:
        """Elimina tokens de tabla (precios, totales) preservando el nombre del medicamento."""
        filtrados = [t for t in linea_sin_cum.split()
                     if not _MILES_RE.match(t) and not _PRECIO2D_RE.match(t)]
        # Si no queda ningún token con letra, la línea es solo datos numéricos → vacío
        if not any(_TIENE_LETRA.search(t) for t in filtrados):
            return ''
        return ' '.join(filtrados).strip()

    items = []
    seen_codes = set()
    lineas = [l.strip() for l in texto.split('\n')]

    for i, linea in enumerate(lineas):
        if not linea:
            continue
        matches = CUM_RE.findall(linea)
        for cum in matches:
            if cum in seen_codes:
                continue
            seen_codes.add(cum)

            # Números de la línea para extraer cantidad y valor
            nums_int = []
            for n in re.findall(r'\b(\d{1,3}(?:\.\d{3})*|\d+)\b', linea):
                try:
                    nums_int.append(int(n.replace('.', '')))
                except ValueError:
                    pass
            grandes  = sorted([n for n in nums_int if n >= 1000], reverse=True)
            pequenos = [n for n in nums_int if 0 < n < 500]
            cantidad = pequenos[0] if pequenos else 0
            valor    = grandes[0] if grandes else 0

            # Descripción desde la misma línea (quita CUM + valores monetarios de tabla)
            desc_raw = re.sub(r'\b\d{5,8}-\d{1,2}\b', '', linea)
            desc = _limpiar_misma_linea(desc_raw)

            # Si no quedó descripción útil en la línea del CUM, buscar en líneas adyacentes.
            # Esto ocurre cuando el PDF separa la descripción del código en filas distintas,
            # por ejemplo: línea N = "CLORURO DE SODIO 0.9 SOL INY X 100 ML",
            #              línea N+1 = "29523-3  9  2.00  5,775.00  11,550.00"
            if not desc:
                for offset in (-1, 1, -2, 2):
                    j = i + offset
                    if not (0 <= j < len(lineas)):
                        continue
                    adj = lineas[j]
                    if not adj or CUM_RE.search(adj):
                        continue
                    # Usar la línea completa si tiene ≥ 2 tokens con letra.
                    # No filtrar numéricos: preserva "0.9", "100 ML", etc.
                    letra_tokens = [t for t in adj.split() if _TIENE_LETRA.search(t)]
                    if len(letra_tokens) >= 2:
                        desc = adj
                        break

            items.append({
                'codigo':     cum,
                'descripcion': desc,
                'cantidad':   cantidad,
                'valor':      valor,
                'linea_raw':  linea,
            })

    return items
