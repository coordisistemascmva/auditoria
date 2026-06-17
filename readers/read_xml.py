import re
from pathlib import Path
from typing import Optional

try:
    from lxml import etree
    LXML_AVAILABLE = True
except ImportError:
    LXML_AVAILABLE = False
    import xml.etree.ElementTree as ET


NS = {
    'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
    'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
    'ext': 'urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2',
}

CDATA_NAMESPACES = {
    'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
    'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
}


def _find_text(root, path, namespaces=None):
    ns = namespaces or NS
    try:
        el = root.find(path, ns)
        return el.text.strip() if el is not None and el.text else None
    except Exception:
        return None


def _extract_cdata_xml(xml_content: str) -> str:
    """Extrae el contenido XML dentro de CDATA (Invoice embebida en AttachedDocument)."""
    m = re.search(r'<!\[CDATA\[(.*?)\]\]>', xml_content, re.DOTALL)
    if m:
        return m.group(1).strip()
    return xml_content


def _parse_xml_string(xml_str: str):
    """Parsea string XML retornando el elemento root."""
    if LXML_AVAILABLE:
        return etree.fromstring(xml_str.encode('utf-8') if isinstance(xml_str, str) else xml_str)
    else:
        return ET.fromstring(xml_str)


def read_xml(filepath: str) -> Optional[dict]:
    """
    Lee archivo XML/FEV (AttachedDocument DIAN) y extrae datos clave.
    Maneja el caso donde la Invoice está embebida en CDATA.
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        return {"error": str(e), "filepath": filepath}

    result = {
        'num_factura': None,
        'fecha_emision': None,
        'emisor_nit': None,
        'emisor_nombre': None,
        'receptor_nit': None,
        'receptor_nombre': None,
        'payable_amount': None,
        'line_extension_amount': None,
        'tax_inclusive_amount': None,
        'tax_amount': None,
        'cobertura': None,
        'tipo_usuario': None,
        'paciente_doc': None,
        'paciente_tipo_doc': None,
        'diagnostico': None,
        'lineas': [],
        'raw_fields': {}
    }

    # Extraer numero de factura del nombre o del contenido
    fname = Path(filepath).stem
    m = re.search(r'(FE\d+)', fname, re.IGNORECASE)
    if m:
        result['num_factura'] = m.group(1).upper()

    # Buscar PayableAmount directamente en el texto (robusto para archivos grandes)
    pa_match = re.search(r'PayableAmount[^>]*>([0-9.,]+)<', content)
    if pa_match:
        result['payable_amount'] = float(pa_match.group(1).replace(',', ''))

    lea_match = re.search(r'LineExtensionAmount[^>]*>([0-9.,]+)<', content)
    if lea_match:
        result['line_extension_amount'] = float(lea_match.group(1).replace(',', ''))

    tia_match = re.search(r'TaxInclusiveAmount[^>]*>([0-9.,]+)<', content)
    if tia_match:
        result['tax_inclusive_amount'] = float(tia_match.group(1).replace(',', ''))

    # Receptor (quién recibe la factura)
    recv_name = re.search(r'ReceiverParty.*?RegistrationName>(.*?)<', content, re.DOTALL)
    if recv_name:
        result['receptor_nombre'] = recv_name.group(1).strip()

    recv_nit = re.search(r'ReceiverParty.*?CompanyID[^>]*>(.*?)<', content, re.DOTALL)
    if recv_nit:
        result['receptor_nit'] = recv_nit.group(1).strip()

    # Emisor
    send_name = re.search(r'SenderParty.*?RegistrationName>(.*?)<', content, re.DOTALL)
    if send_name:
        result['emisor_nombre'] = send_name.group(1).strip()

    send_nit = re.search(r'SenderParty.*?CompanyID[^>]*>(.*?)<', content, re.DOTALL)
    if send_nit:
        result['emisor_nit'] = send_nit.group(1).strip()

    # Fecha emision
    issue_date = re.search(r'<cbc:IssueDate>(.*?)</cbc:IssueDate>', content)
    if issue_date:
        result['fecha_emision'] = issue_date.group(1).strip()

    # Numero factura desde ParentDocumentID
    parent_id = re.search(r'ParentDocumentID>(.*?)<', content)
    if parent_id:
        result['num_factura'] = parent_id.group(1).strip()

    # Cobertura / plan beneficios (campo salud interoperabilidad)
    cob_match = re.search(r'COBERTURA[_\s]*PLAN[^<]*</.*?<Value>(.*?)</Value>', content, re.DOTALL | re.IGNORECASE)
    if not cob_match:
        cob_match = re.search(r'<Name>TIPO_COBERTURA</Name>\s*<Value>(.*?)</Value>', content, re.DOTALL)
    if cob_match:
        result['cobertura'] = cob_match.group(1).strip()

    # Identificar si va a ADRES
    if result['receptor_nombre'] and 'ADRES' in result['receptor_nombre'].upper():
        result['receptor_tipo'] = 'ADRES'
    elif result['receptor_nombre']:
        result['receptor_tipo'] = 'EPS/ASEGURADORA'
    else:
        result['receptor_tipo'] = 'DESCONOCIDO'

    # Extraer lineas de items (InvoiceLine) para cruce de servicios
    # Cada linea incluye: line_id, codigo (SOAT/CUM), descripcion, cantidad, valor_unit, valor_total
    invoice_lines = re.findall(
        r'<cac:InvoiceLine>(.*?)</cac:InvoiceLine>', content, re.DOTALL
    )
    for lc in invoice_lines:
        try:
            lid_m   = re.search(r'<cbc:ID>(\d+)</cbc:ID>', lc)
            qty_m   = re.search(r'<cbc:InvoicedQuantity[^>]*>([^<]+)<', lc)
            lea_m   = re.search(r'<cbc:LineExtensionAmount[^>]*>([^<]+)<', lc)
            price_m = re.search(r'<cbc:PriceAmount[^>]*>([^<]+)<', lc)
            desc_m  = re.search(r'<cbc:Description>([^<]+)<', lc)
            # Codigo en StandardItemIdentification (SOAT, CUM u otro segun schemeAgencyID)
            code_m  = re.search(
                r'<cac:StandardItemIdentification>.*?<cbc:ID[^>]*>([^<]+)<',
                lc, re.DOTALL
            )
            result['lineas'].append({
                'line_id':    int(lid_m.group(1)) if lid_m else None,
                'cantidad':   float(qty_m.group(1).strip()) if qty_m else 0,
                'valor':      float(lea_m.group(1).strip().replace(',', '')) if lea_m else 0,
                'valor_unit': float(price_m.group(1).strip().replace(',', '')) if price_m else 0,
                'descripcion': desc_m.group(1).strip() if desc_m else '',
                'codigo':     code_m.group(1).strip() if code_m else '',
            })
        except Exception:
            pass

    result['total_calculado'] = result['payable_amount'] or result['line_extension_amount']

    return result
