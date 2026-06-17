import json
from pathlib import Path
from typing import Optional


def read_rips(filepath: str) -> Optional[dict]:
    """
    Lee archivo RIPS JSON y retorna estructura normalizada con totales calculados.
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception as e:
        return {"error": str(e), "filepath": filepath}

    num_factura = data.get('numFactura') or data.get('NumFactura') or data.get('NUM_FACTURA', '')
    nit_obligado = data.get('numDocumentoIdObligado', '')
    tipo_nota = data.get('tipoNota')
    num_nota = data.get('numNota')

    usuarios = data.get('usuarios', [])

    pacientes = []
    total_consultas = 0
    total_procedimientos = 0
    total_medicamentos = 0
    total_otros_servicios = 0
    total_urgencias = 0
    total_hospitalizacion = 0

    diagnosticos = set()
    servicios_detalle = {
        'consultas': [],
        'procedimientos': [],
        'medicamentos': [],
        'otros_servicios': [],
        'urgencias': [],
        'hospitalizacion': []
    }

    for usuario in usuarios:
        paciente = {
            'tipo_doc': usuario.get('tipoDocumentoIdentificacion', ''),
            'num_doc': usuario.get('numDocumentoIdentificacion', ''),
            'tipo_usuario': usuario.get('tipoUsuario', ''),
            'fecha_nacimiento': usuario.get('fechaNacimiento', ''),
            'sexo': usuario.get('codSexo', ''),
            'municipio_residencia': usuario.get('codMunicipioResidencia', ''),
        }
        pacientes.append(paciente)

        servicios = usuario.get('servicios', {})

        for consulta in servicios.get('consultas', []):
            vr = float(consulta.get('vrServicio', 0) or 0)
            total_consultas += vr
            servicios_detalle['consultas'].append({
                'codigo': consulta.get('codConsulta', ''),
                'fecha': consulta.get('fechaInicioAtencion', ''),
                'valor': vr,
                'diagnostico_principal': consulta.get('codDiagnosticoPrincipal', ''),
                'causa_atencion': consulta.get('causaMotivoAtencion', ''),
                'consecutivo': consulta.get('consecutivo', '')
            })
            if consulta.get('codDiagnosticoPrincipal'):
                diagnosticos.add(consulta['codDiagnosticoPrincipal'])

        for proc in servicios.get('procedimientos', []):
            vr = float(proc.get('vrServicio', 0) or 0)
            total_procedimientos += vr
            servicios_detalle['procedimientos'].append({
                'codigo': proc.get('codProcedimiento', ''),
                'fecha': proc.get('fechaInicioAtencion', ''),
                'valor': vr,
                'diagnostico_principal': proc.get('codDiagnosticoPrincipal', ''),
                'consecutivo': proc.get('consecutivo', ''),
                'via_ingreso': proc.get('viaIngresoServicioSalud', '')
            })
            if proc.get('codDiagnosticoPrincipal'):
                diagnosticos.add(proc['codDiagnosticoPrincipal'])

        for med in servicios.get('medicamentos', []):
            vr = float(med.get('vrServicio', 0) or 0)
            total_medicamentos += vr
            servicios_detalle['medicamentos'].append({
                'codigo_cum': (med.get('codTecnologiaSalud') or
                               med.get('codMedicamento') or
                               med.get('codCUM', '')),
                'nombre': (med.get('nomTecnologiaSalud') or
                           med.get('nombreMedicamento') or
                           med.get('descripcion', '')),
                'cantidad': int(med.get('cantidadMedicamento', 0) or
                                med.get('cantidad', 0) or 0),
                'valor': vr,
                'valor_unit': float(med.get('vrUnitMedicamento', 0) or 0),
                'consecutivo': med.get('consecutivo', '')
            })

        for otro in servicios.get('otrosServicios', []):
            vr = float(otro.get('vrServicio', 0) or 0)
            total_otros_servicios += vr
            servicios_detalle['otros_servicios'].append({
                'tipo_os':    otro.get('tipoOS', ''),
                'codigo':     (otro.get('codTecnologiaSalud') or
                               otro.get('codServicio') or
                               otro.get('codigo', '')),
                'descripcion': (otro.get('nomTecnologiaSalud') or
                                otro.get('descripcion') or
                                otro.get('nomServicio', '')),
                'cantidad':   int(otro.get('cantidadOS', 0) or otro.get('cantidad', 1) or 1),
                'valor_unit': float(otro.get('vrUnitOS', 0) or 0),
                'valor':      vr,
                'consecutivo': otro.get('consecutivo', '')
            })

        # Urgencias: solo sumar si tienen valor monetario
        for urg in servicios.get('urgencias', []):
            vr = float(urg.get('vrServicio', 0) or 0)
            if vr > 0:
                total_urgencias += vr
                servicios_detalle['urgencias'].append({'valor': vr, 'datos': urg})

        # Hospitalizacion: solo sumar si tienen valor monetario
        for hosp in servicios.get('hospitalizacion', []):
            vr = float(hosp.get('vrServicio', 0) or 0)
            if vr > 0:
                total_hospitalizacion += vr
                servicios_detalle['hospitalizacion'].append({'valor': vr, 'datos': hosp})

    total_rips = (total_consultas + total_procedimientos +
                  total_medicamentos + total_otros_servicios +
                  total_urgencias + total_hospitalizacion)

    return {
        'num_factura': num_factura,
        'nit_obligado': nit_obligado,
        'tipo_nota': tipo_nota,
        'num_nota': num_nota,
        'pacientes': pacientes,
        'diagnosticos': list(diagnosticos),
        'totales': {
            'consultas': total_consultas,
            'procedimientos': total_procedimientos,
            'medicamentos': total_medicamentos,
            'otros_servicios': total_otros_servicios,
            'urgencias': total_urgencias,
            'hospitalizacion': total_hospitalizacion,
            'total': total_rips
        },
        'servicios': servicios_detalle,
        'datos_crudos': data
    }
