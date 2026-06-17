"""
Motor central de auditoria pre-radicacion CMVA.
Orquesta la lectura, validacion y consolidacion de hallazgos por factura.
"""
import re
from pathlib import Path
from datetime import datetime


class AuditoriaCancelada(Exception):
    """Se lanza cuando el usuario cancela la auditoría desde la interfaz."""
    pass

from readers.read_rips import read_rips
from readers.read_cuv import read_cuv
from readers.read_xml import read_xml
from readers.read_fur import read_fur
from readers.read_ser import read_ser
from readers.read_pdf_factura import read_pdf_factura

from validators.validate_values import validate_values
from validators.validate_fur import validate_fur
from validators.validate_ser import validate_ser
from validators.validate_medicines_cum import validate_medicines_cum
from validators.validate_devices import validate_devices
from validators.validate_coverage import validate_coverage
from validators.validate_cups_soat import validate_cups_soat

from reports.generate_excel import generate_excel
from reports.generate_word import generate_word
from reports.generate_text import generate_text


SUBDIR_RIPS   = {'rips'}
SUBDIR_FURIPS = {'furips', 'fur', 'fur_ips', 'fur ips', 'furips1', 'furips2'}
SUBDIR_XML    = {'xml', 'fev', 'facturas_xml', 'xml_fev'}
SUBDIR_PDF    = {'pdf', 'facturas_pdf', 'facturas pdf', 'factura', 'facturas', 'pdf_facturas'}
SUBDIR_CUV    = {'cuv', 'cuv_dian', 'cuv dian'}
SUBDIR_DOCS   = {'documentos'}  # carpeta mixta: XML + RIPS + PDF + CUV
# Carpeta Factura Electrónica contiene XML + PDF juntos
SUBDIR_FACTURA_ELEC = {
    'factura electronica', 'facturas electronicas',
    'factura electrónica', 'facturas electrónicas',
    'fe', 'fev xml', 'xml pdf', 'factura_electronica',
}


def _peek_json(archivo: Path) -> str:
    """Lee primeros 512 bytes de un JSON para clasificar por contenido."""
    try:
        with open(archivo, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read(512)
    except Exception:
        return ''


def _clasificar_archivo(archivo: Path, archivos: dict, tipos_incluir: set = None):
    """Clasifica un archivo individual en la categoría correcta."""
    nombre = archivo.name.upper()
    ext = archivo.suffix.lower()

    if ext in ('.crdownload', '.tmp', '.bak'):
        return

    incluir = tipos_incluir or {'rips', 'cuv', 'xml', 'pdf', 'fur', 'ser'}

    if ext == '.json':
        if 'rips' in incluir and (nombre.startswith('RIPS_') or 'RIPS' in nombre):
            archivos['rips'].append(str(archivo))
        elif 'cuv' in incluir and (nombre.startswith('CUV_') or 'CUV' in nombre):
            archivos['cuv'].append(str(archivo))
        elif ('fur' in incluir or 'ser' in incluir) and ('FUR' in nombre):
            archivos['fur'].append(str(archivo))
        elif 'ser' in incluir and 'SER' in nombre:
            archivos['ser'].append(str(archivo))
        elif 'rips' in incluir or 'cuv' in incluir:
            # Nombre sin pistas (ej: FE326420.json) — clasificar por contenido
            contenido = _peek_json(archivo)
            cl = contenido.lower()
            if 'cufe' in cl:
                if 'cuv' in incluir:
                    archivos['cuv'].append(str(archivo))
                else:
                    archivos['otros'].append(str(archivo))
            elif ('numfactura' in cl or 'usuarios' in cl
                  or 'numdocumentoidobligado' in cl or 'numDocumentoIdObligado' in contenido):
                if 'rips' in incluir:
                    archivos['rips'].append(str(archivo))
                else:
                    archivos['otros'].append(str(archivo))
            else:
                archivos['otros'].append(str(archivo))
        else:
            archivos['otros'].append(str(archivo))
    elif ext == '.xml':
        if 'xml' in incluir:
            archivos['xml'].append(str(archivo))
    elif ext == '.pdf':
        if 'pdf' in incluir:
            archivos['pdf'].append(str(archivo))
    elif ext in ('.txt', '.csv'):
        solo_fur_ser = incluir <= {'fur', 'ser'}  # estamos dentro de carpeta FURIPS
        if 'FURIPS1' in nombre or 'FUR1' in nombre or 'FURIP1' in nombre:
            if 'fur' in incluir:
                archivos['fur'].append(str(archivo))
        elif 'FURIPS2' in nombre or 'SER2' in nombre or 'FURIP2' in nombre:
            if 'ser' in incluir:
                archivos['ser'].append(str(archivo))
        elif solo_fur_ser:
            # TXT dentro de carpeta FURIPS sin nombre estándar → peek por contenido
            contenido = _peek_json(archivo)
            cl = contenido.lower()
            if 'tipo de registro' in cl or 'furips2' in cl or 'ser ' in cl[:80]:
                if 'ser' in incluir:
                    archivos['ser'].append(str(archivo))
            elif 'furips1' in cl or 'fur ' in cl[:80]:
                if 'fur' in incluir:
                    archivos['fur'].append(str(archivo))
            elif 'fur' in incluir:
                archivos['fur'].append(str(archivo))  # fallback: asumir FURIPS1
            else:
                archivos['otros'].append(str(archivo))
        else:
            archivos['otros'].append(str(archivo))


def detectar_archivos(carpeta: str, tipos_incluir: set = None) -> dict:
    """
    Escanea la carpeta y sus subcarpetas conocidas (RIPS/, FURIPS/, XML/).
    Estructura soportada:
      carpeta/RIPS/     → archivos RIPS JSON
      carpeta/FURIPS/   → archivos FUR y SER TXT/CSV
      carpeta/XML/      → archivos XML/FEV
      carpeta/          → PDF, CUV y cualquier tipo en raíz
    tipos_incluir: set con subconjunto de {'rips','cuv','xml','pdf','fur','ser'}.
                   None = incluir todos.
    """
    carpeta_path = Path(carpeta)
    archivos = {'rips': [], 'cuv': [], 'xml': [], 'pdf': [], 'fur': [], 'ser': [], 'otros': []}

    if not carpeta_path.exists():
        return archivos

    incluir = tipos_incluir or {'rips', 'cuv', 'xml', 'pdf', 'fur', 'ser'}

    # 1. Archivos en la raíz de la carpeta
    for archivo in carpeta_path.iterdir():
        if archivo.is_file():
            _clasificar_archivo(archivo, archivos, incluir)

    # 2. Subcarpetas conocidas
    for subdir in carpeta_path.iterdir():
        if not subdir.is_dir():
            continue
        sname = subdir.name.lower().strip()

        # Determinar qué tipos se esperan en este subdirectorio
        tipos_subdir = None
        if sname in SUBDIR_RIPS:
            tipos_subdir = {'rips'}
        elif sname in SUBDIR_FURIPS:
            tipos_subdir = {'fur', 'ser'}
        elif sname in SUBDIR_XML:
            tipos_subdir = {'xml'}
        elif sname in SUBDIR_PDF:
            tipos_subdir = {'pdf'}
        elif sname in SUBDIR_CUV:
            tipos_subdir = {'cuv'}
        elif sname in SUBDIR_DOCS:
            tipos_subdir = {'rips', 'cuv', 'xml', 'pdf'}
        elif sname in SUBDIR_FACTURA_ELEC:
            tipos_subdir = {'xml', 'pdf'}

        if tipos_subdir is None:
            # Subcarpeta no reconocida — escanear todos los tipos
            tipos_subdir = incluir

        # Solo escanear si hay intersección con tipos solicitados
        if not (tipos_subdir & incluir):
            continue

        for archivo in subdir.iterdir():
            if archivo.is_file():
                _clasificar_archivo(archivo, archivos, tipos_subdir & incluir)

    return archivos


def detectar_entidades(carpeta_raiz: str) -> list:
    """
    Detecta subcarpetas de entidades dentro de carpeta_raiz.
    Una subcarpeta es una entidad si contiene archivos auditables
    o subcarpetas conocidas (RIPS, FURIPS, XML).
    Retorna lista de dicts: [{nombre, path, tipo_archivos_detectados}]
    """
    raiz = Path(carpeta_raiz)
    if not raiz.exists():
        return []

    DIRS_SISTEMA = (SUBDIR_RIPS | SUBDIR_FURIPS | SUBDIR_XML | SUBDIR_PDF |
                    SUBDIR_CUV | SUBDIR_DOCS | SUBDIR_FACTURA_ELEC)

    entidades = []
    for subdir in sorted(raiz.iterdir()):
        if not subdir.is_dir():
            continue
        if subdir.name.lower() in DIRS_SISTEMA:
            continue  # Es subcarpeta de archivos, no entidad

        # Verificar si contiene archivos auditables
        archivos = detectar_archivos(str(subdir))
        tiene_contenido = any(len(v) > 0 for k, v in archivos.items() if k != 'otros')

        if tiene_contenido:
            tipos = [k for k, v in archivos.items() if v and k != 'otros']
            entidades.append({
                'nombre': subdir.name,
                'path': str(subdir),
                'tipos_detectados': tipos,
                'archivos': archivos
            })

    return entidades


def extraer_num_factura(filepath: str) -> str:
    """Extrae numero de factura del nombre del archivo."""
    nombre = Path(filepath).stem.upper()
    m = re.search(r'(FE\d{5,8})', nombre)
    return m.group(1) if m else ''


def detectar_facturas(archivos_clasificados: dict) -> set:
    """Detecta todos los numeros de factura presentes en los archivos."""
    facturas = set()

    for tipo in ('rips', 'cuv', 'xml', 'pdf'):
        for f in archivos_clasificados[tipo]:
            num = extraer_num_factura(f)
            if num:
                facturas.add(num)

    return facturas


def _construir_indice(archivos: dict) -> dict:
    """
    Pre-indexa archivos por numero de factura para lookup O(1).
    Retorna: {num_factura: {rips: path|None, cuv: path|None, xml: path|None, pdf: path|None}}
    Soporta gran volumen sin degradacion de rendimiento.
    """
    indice = {}

    for tipo in ('rips', 'cuv', 'xml', 'pdf'):
        for f in archivos[tipo]:
            num = extraer_num_factura(f)
            if num:
                if num not in indice:
                    indice[num] = {'rips': None, 'cuv': None, 'xml': None, 'pdf': None}
                # Si ya existe uno para este tipo, conservar el primero (evitar sobreescribir)
                if indice[num][tipo] is None:
                    indice[num][tipo] = f

    return indice


def _merge_fur_data(archivos_fur: list, log) -> dict:
    """
    Lee todos los archivos FUR y fusiona sus registros en un unico dict.
    Permite manejar lotes con multiples archivos FURIPS1.
    """
    todos_registros = []
    for f in archivos_fur:
        log(f"Leyendo FUR: {Path(f).name}")
        data = read_fur(f)
        if data and not data.get('error'):
            todos_registros.extend(data.get('registros', []))

    if not todos_registros:
        return None

    facturas = [r['num_factura'] for r in todos_registros]

    def get_by_factura(num_fact: str):
        num_clean = num_fact.upper().strip()
        for r in todos_registros:
            if r['num_factura'].upper() == num_clean:
                return r
        return None

    return {
        'registros': todos_registros,
        'total_registros': len(todos_registros),
        'facturas': facturas,
        'get_by_factura': get_by_factura
    }


def _merge_ser_data(archivos_ser: list, log) -> dict:
    """
    Lee todos los archivos SER y fusiona sus servicios en un unico dict.
    Permite manejar lotes con multiples archivos FURIPS2.
    """
    todos_servicios = []
    for f in archivos_ser:
        log(f"Leyendo SER: {Path(f).name}")
        data = read_ser(f)
        if data and not data.get('error'):
            todos_servicios.extend(data.get('servicios', []))

    if not todos_servicios:
        return None

    facturas = list({s['num_factura'] for s in todos_servicios if s.get('num_factura')})

    def get_servicios_factura(num_fact: str):
        num_clean = num_fact.upper().strip()
        return [s for s in todos_servicios if s.get('num_factura', '').upper() == num_clean]

    def get_total_factura(num_fact: str):
        svcs = get_servicios_factura(num_fact)
        total_rec = sum(s.get('valor_total_reclamado', 0) for s in svcs)
        total_fac = sum(s.get('valor_total_facturado', 0) for s in svcs)
        por_tipo = {}
        for s in svcs:
            t = s.get('tipo_servicio', '')
            por_tipo[t] = por_tipo.get(t, 0) + s.get('valor_total_reclamado', 0)
        return {
            'total_facturado': total_fac,
            'total_reclamado': total_rec,
            'por_tipo': por_tipo,
        }

    return {
        'servicios': todos_servicios,
        'total_registros': len(todos_servicios),
        'facturas': facturas,
        'get_servicios_factura': get_servicios_factura,
        'get_total_factura': get_total_factura
    }


def auditar_carpeta(carpeta: str, tipos_incluir: set = None,
                    progress_callback=None, cancel_event=None,
                    tipo_entidad: str = 'ASEGURADORA',
                    homologador_path: str = '',
                    contrato_path: str = '',
                    manual_tarifario_path: str = '') -> dict:
    """
    Funcion principal: lee todos los archivos de la carpeta y genera
    un resultado de auditoria por cada factura detectada.
    tipos_incluir         : subconjunto de {'rips','cuv','xml','pdf','fur','ser'}.
    cancel_event          : threading.Event — cuando está set() lanza AuditoriaCancelada.
    tipo_entidad          : 'EPS_CONTRATADA' | 'EPS_SIN_CONTRATO' | 'ASEGURADORA' | 'ADRES'
    homologador_path      : ruta al Superhomologador.xlsx
    contrato_path         : ruta al contrato EPS (solo para EPS_CONTRATADA)
    manual_tarifario_path : ruta al Manual Tarifario SOAT vigente
    """
    def log(msg):
        if cancel_event and cancel_event.is_set():
            raise AuditoriaCancelada("Auditoría cancelada por el usuario")
        if progress_callback:
            progress_callback(msg)
        else:
            print(msg)

    # Cargar archivos de referencia una sola vez por lote
    homologador_data = None
    if homologador_path and Path(homologador_path).exists():
        try:
            from readers.read_homologador import read_homologador
            homologador_data = read_homologador(homologador_path)
            log(f"  Super homologador cargado: {homologador_data.get('total_cups', 0)} CUPS")
        except Exception as e:
            log(f"  ⚠ Error cargando homologador: {e}")

    contrato_data = None
    if tipo_entidad == 'EPS_CONTRATADA' and contrato_path and Path(contrato_path).exists():
        try:
            from readers.read_contrato import read_contrato
            contrato_data = read_contrato(contrato_path)
            log(f"  Contrato {contrato_data.get('eps','')} cargado: "
                f"{contrato_data.get('total_vigentes', 0)} ítems vigentes")
        except Exception as e:
            log(f"  ⚠ Error cargando contrato: {e}")

    manual_tarifario_data = None
    if manual_tarifario_path and Path(manual_tarifario_path).exists():
        try:
            from readers.read_manual_tarifario import read_manual_tarifario
            manual_tarifario_data = read_manual_tarifario(manual_tarifario_path)
            log(f"  Manual Tarifario SOAT cargado: {manual_tarifario_data.get('total', 0)} códigos")
        except Exception as e:
            log(f"  ⚠ Error cargando manual tarifario: {e}")

    log(f"[PASO 1/5] Escaneando archivos en: {Path(carpeta).name}")
    archivos = detectar_archivos(carpeta, tipos_incluir)

    log(f"  Archivos detectados — RIPS:{len(archivos['rips'])}  "
        f"CUV:{len(archivos['cuv'])}  XML:{len(archivos['xml'])}  "
        f"PDF:{len(archivos['pdf'])}  FUR:{len(archivos['fur'])}  "
        f"SER:{len(archivos['ser'])}")

    log(f"[PASO 2/5] Leyendo archivos FUR y SER compartidos...")
    indice   = _construir_indice(archivos)
    fur_data = _merge_fur_data(archivos['fur'], log) if archivos['fur'] else None
    ser_data = _merge_ser_data(archivos['ser'], log) if archivos['ser'] else None

    facturas_archivo = set(indice.keys())
    if ser_data:
        for fac in ser_data.get('facturas', []):
            facturas_archivo.add(fac.upper())
    if fur_data:
        for fac in fur_data.get('facturas', []):
            facturas_archivo.add(fac.upper())

    total = len(facturas_archivo)
    log(f"[PASO 3/5] Facturas detectadas: {total} — iniciando validaciones")

    resultados = []

    for i, num_factura in enumerate(sorted(facturas_archivo), 1):
        if cancel_event and cancel_event.is_set():
            raise AuditoriaCancelada("Auditoría cancelada por el usuario")

        log(f"\n[{i}/{total}] Auditando factura: {num_factura}")
        archivos_factura = indice.get(num_factura, {
            'rips': None, 'cuv': None, 'xml': None, 'pdf': None
        })
        resultado = _auditar_factura(
            num_factura=num_factura,
            archivos_factura=archivos_factura,
            fur_data=fur_data,
            ser_data=ser_data,
            tipo_entidad=tipo_entidad,
            homologador_data=homologador_data,
            contrato_data=contrato_data,
            manual_tarifario_data=manual_tarifario_data,
            log=log
        )
        resultados.append(resultado)

        sem = resultado.get('semaforo_global', '?')
        concepto = resultado.get('concepto_final', '')
        n_h = len(resultado.get('todos_hallazgos', []))
        rojos = sum(1 for h in resultado.get('todos_hallazgos', [])
                    if h.get('semaforo') == 'ROJO')
        log(f"  → {num_factura}: {sem} | {concepto} | {n_h} hallazgo(s), {rojos} rojo(s)")

    log(f"\n[PASO 4/5] Todas las facturas validadas ({total} total)")

    return {
        'resultados':          resultados,
        'carpeta':             carpeta,
        'fecha_auditoria':     datetime.now().isoformat(),
        'archivos_detectados': archivos,
        'total_facturas':      total
    }


def _auditar_factura(num_factura: str, archivos_factura: dict,
                     fur_data: dict, ser_data: dict, log,
                     tipo_entidad: str = 'ASEGURADORA',
                     homologador_data: dict = None,
                     contrato_data: dict = None,
                     manual_tarifario_data: dict = None) -> dict:
    """Audita una factura individual usando el indice preconstruido (O(1) por tipo)."""

    # -- Leer documentos especificos de esta factura via indice --
    rips_data = None
    if archivos_factura.get('rips'):
        log(f"  RIPS: {Path(archivos_factura['rips']).name}")
        rips_data = read_rips(archivos_factura['rips'])

    cuv_data = None
    if archivos_factura.get('cuv'):
        log(f"  CUV: {Path(archivos_factura['cuv']).name}")
        cuv_data = read_cuv(archivos_factura['cuv'])

    xml_data = None
    if archivos_factura.get('xml'):
        log(f"  XML: {Path(archivos_factura['xml']).name}")
        xml_data = read_xml(archivos_factura['xml'])

    pdf_data = None
    if archivos_factura.get('pdf'):
        log(f"  PDF: {Path(archivos_factura['pdf']).name}")
        pdf_data = read_pdf_factura(archivos_factura['pdf'])

    # FUR: buscar por numero de factura dentro del archivo
    fur_registro = None
    if fur_data:
        get_by = fur_data.get('get_by_factura')
        if callable(get_by):
            fur_registro = get_by(num_factura)

    # Documentos detectados
    docs_detectados = {
        'rips': rips_data is not None and not rips_data.get('error'),
        'cuv': cuv_data is not None and not cuv_data.get('error'),
        'xml': xml_data is not None and not xml_data.get('error'),
        'pdf': pdf_data is not None and not pdf_data.get('error'),
        'fur': fur_registro is not None,
        'ser': ser_data is not None and bool(
            ser_data.get('get_servicios_factura', lambda x: [])(num_factura) if callable(
                ser_data.get('get_servicios_factura')) else False
        )
    }

    # -- Validaciones --
    log(f"  Paso 1/7 Cruce de valores...")
    val_valores = validate_values(rips_data, xml_data, ser_data, fur_data, pdf_data, num_factura)

    _es_eps = tipo_entidad in ('EPS_CONTRATADA', 'EPS_SIN_CONTRATO')

    log(f"  Paso 2/7 Validando FUR...")
    val_fur = ({'semaforo': 'VERDE', 'hallazgos': []} if _es_eps
               else validate_fur(fur_registro, rips_data, ser_data, xml_data, num_factura))

    log(f"  Paso 3/7 Validando SER...")
    val_ser = ({'semaforo': 'VERDE', 'hallazgos': []} if _es_eps
               else validate_ser(ser_data, rips_data, fur_registro, num_factura))

    log(f"  Paso 4/7 Validando medicamentos/CUM...")
    val_meds = validate_medicines_cum(rips_data, ser_data, xml_data, num_factura, pdf_data,
                                      tipo_entidad=tipo_entidad)

    log(f"  Paso 5/7 Validando dispositivos y osteosíntesis...")
    val_disp = validate_devices(ser_data, rips_data, num_factura)

    log(f"  Paso 6/7 Validando cobertura y pagador...")
    val_cob = validate_coverage(rips_data, xml_data, fur_registro, pdf_data, num_factura)

    log(f"  Paso 7/7 Validando CUPS/SOAT y tarifas...")
    val_cups = validate_cups_soat(
        rips_data, xml_data, ser_data,
        homologador_data, contrato_data,
        tipo_entidad, num_factura,
        manual_tarifario_data=manual_tarifario_data
    )

    # -- Consolidar todos los hallazgos --
    todos_hallazgos = []
    for v in [val_valores, val_fur, val_ser, val_meds, val_disp, val_cob, val_cups]:
        todos_hallazgos.extend(v.get('hallazgos', []))

    # -- Semaforo global --
    sems = [h.get('semaforo', 'VERDE') for h in todos_hallazgos]
    if 'ROJO' in sems:
        sem_global = 'ROJO'
    elif 'AMARILLO_ALTO' in sems:
        sem_global = 'AMARILLO_ALTO'
    elif 'AMARILLO' in sems:
        sem_global = 'AMARILLO'
    else:
        sem_global = 'VERDE'

    # -- Concepto final --
    rojos = [h for h in todos_hallazgos if h.get('semaforo') == 'ROJO']
    amarillos_altos = [h for h in todos_hallazgos if h.get('semaforo') == 'AMARILLO_ALTO']

    if rojos:
        concepto = 'NO RADICAR HASTA CORREGIR'
    elif amarillos_altos:
        concepto = 'APTA PARA RADICAR CON OBSERVACIONES'
    elif [h for h in todos_hallazgos if h.get('semaforo') == 'AMARILLO']:
        concepto = 'APTA PARA RADICAR CON OBSERVACIONES'
    else:
        concepto = 'APTA PARA RADICAR'

    # Datos del paciente para display
    paciente_display = ''
    if fur_registro:
        paciente_display = fur_registro.get('nombre_victima', '')
    elif rips_data and rips_data.get('pacientes'):
        p = rips_data['pacientes'][0]
        paciente_display = f"{p.get('tipo_doc','')} {p.get('num_doc','')}"

    log(f"  Semaforo global: {sem_global} | Concepto: {concepto}")

    return {
        'num_factura': num_factura,
        'documentos_detectados': docs_detectados,
        'semaforo_global': sem_global,
        'concepto_final': concepto,
        'paciente_display': paciente_display,
        'valores': val_valores.get('valores', {}),
        'valores_semaforo': val_valores.get('semaforo', 'VERDE'),
        'valores_observacion': '; '.join(
            h.get('descripcion', '') for h in val_valores.get('hallazgos', [])
        ),
        'cuv': cuv_data or {},
        'fur': val_fur,
        'ser': val_ser,
        'medicamentos': val_meds,
        'dispositivos': val_disp,
        'cobertura': val_cob,
        'cups_soat': val_cups,
        'todos_hallazgos': todos_hallazgos,
        # Referencias privadas para reportes
        '_rips_data': rips_data or {},
        '_ser_data': ser_data or {}
    }


def generar_informes(resultado_auditoria: dict, carpeta_salida: str = None) -> dict:
    """
    Genera Excel, Word y TXT a partir del resultado de auditoria.
    Los tres formatos comparten la misma estructura de dos niveles:
    panel ejecutivo del lote + detalle por factura + normativo al final.
    """
    resultados = resultado_auditoria.get('resultados', [])
    carpeta = resultado_auditoria.get('carpeta', '.')
    carpeta_salida = carpeta_salida or carpeta

    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    excel_path = str(Path(carpeta_salida) / f'Auditoria_CMVA_{ts}.xlsx')
    word_path  = str(Path(carpeta_salida) / f'Auditoria_CMVA_{ts}.docx')
    text_path  = str(Path(carpeta_salida) / f'Auditoria_CMVA_{ts}.txt')

    entidades_resumen = resultado_auditoria.get('entidades_resumen', [])
    tipos_incluidos   = resultado_auditoria.get('tipos_incluidos', [])

    tipo_entidad = resultado_auditoria.get('tipo_entidad', '')

    excel_result = generate_excel(resultados, excel_path,
                                  entidades_resumen=entidades_resumen,
                                  tipos_incluidos=tipos_incluidos,
                                  tipo_entidad=tipo_entidad)
    word_result  = generate_word(resultados, word_path,
                                 entidades_resumen=entidades_resumen,
                                 tipos_incluidos=tipos_incluidos)
    text_result  = generate_text(resultados, text_path,
                                 entidades_resumen=entidades_resumen,
                                 tipos_incluidos=tipos_incluidos)

    return {
        'excel': excel_result,
        'word':  word_result,
        'txt':   text_result,
    }
