import re


def normalize_currency(value) -> float:
    """Convierte cadena como '36,749,788.00' o '36.749.788' a float."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    # Eliminar simbolo de moneda y espacios
    s = re.sub(r'[$ ]', '', s)
    # Formato europeo: separador de miles = punto, decimal = coma
    if re.match(r'^\d{1,3}(\.\d{3})+(,\d+)?$', s):
        s = s.replace('.', '').replace(',', '.')
    else:
        # Formato estandar: separador de miles = coma, decimal = punto
        s = s.replace(',', '')
    try:
        return float(s)
    except ValueError:
        return 0.0


def values_match(a, b, tolerance: float = 100.0) -> str:
    """
    Compara dos valores monetarios.
    Retorna: 'VERDE', 'AMARILLO' o 'ROJO'
    """
    fa = normalize_currency(a)
    fb = normalize_currency(b)
    diff = abs(fa - fb)
    if diff == 0:
        return 'VERDE'
    if diff <= tolerance:
        return 'AMARILLO'
    return 'ROJO'


def compare_all_values(valores: dict, tolerance: float = 100.0) -> dict:
    """
    Compara un dict con claves: factura_pdf, xml, rips, ser.
    Retorna semaforo global y detalle por par.
    """
    nombres = list(valores.keys())
    montos = {k: normalize_currency(v) for k, v in valores.items()}

    resultado = {
        "montos": montos,
        "semaforo_global": "VERDE",
        "detalles": []
    }

    referencia = None
    for k, v in montos.items():
        if v > 0:
            referencia = v
            break

    if referencia is None:
        resultado["semaforo_global"] = "AMARILLO"
        return resultado

    semaforos = []
    for nombre, monto in montos.items():
        if monto == 0:
            continue
        diff = abs(monto - referencia)
        if diff == 0:
            sem = "VERDE"
        elif diff <= tolerance:
            sem = "AMARILLO"
        else:
            sem = "ROJO"
        semaforos.append(sem)
        resultado["detalles"].append({
            "documento": nombre,
            "monto": monto,
            "diferencia_vs_referencia": monto - referencia,
            "semaforo": sem
        })

    if "ROJO" in semaforos:
        resultado["semaforo_global"] = "ROJO"
    elif "AMARILLO" in semaforos:
        resultado["semaforo_global"] = "AMARILLO"
    else:
        resultado["semaforo_global"] = "VERDE"

    return resultado
