from datetime import datetime, time
import re
from types import MappingProxyType

FORMATO_FECHA = "%Y-%m-%d"
FORMATO_HORA = "%H:%M"
PATRON_FECHA_ESTRICTA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PATRON_HORA_ESTRICTA = re.compile(r"^\d{2}:\d{2}$")
PATRON_PLACA_CARRO = re.compile(r"^[A-Z]{3}[0-9]{4}$")
PATRON_PLACA_MOTO = re.compile(r"^[A-Z]{2}[0-9]{3}[A-Z]$")
PATRON_SEPARADORES_PLACA = re.compile(r"[-\s]")
PATRON_SEPARADORES_CONSECUTIVOS = re.compile(r"[-\s]{2,}")

# Restricciones por día
restricciones = MappingProxyType({
    "Monday": [1, 2],
    "Tuesday": [3, 4],
    "Wednesday": [5, 6],
    "Thursday": [7, 8],
    "Friday": [9, 0]
})
DIAS_SEMANA = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday"
)

HORA_INICIO_VALIDACION = datetime.strptime("05:00", FORMATO_HORA).time()
HORA_FIN_VALIDACION = datetime.strptime("19:30", FORMATO_HORA).time()
MANANA_INICIO = datetime.strptime("07:00", FORMATO_HORA).time()
MANANA_FIN = datetime.strptime("09:30", FORMATO_HORA).time()
TARDE_INICIO = datetime.strptime("16:00", FORMATO_HORA).time()
TARDE_FIN = datetime.strptime("19:30", FORMATO_HORA).time()
FRANJAS_RESTRINGIDAS = (
    (MANANA_INICIO, MANANA_FIN),
    (TARDE_INICIO, TARDE_FIN)
)

def _normalizar_texto_obligatorio(
    valor: object,
    mensaje_obligatorio: str,
    mensaje_tipo: str
) -> str:
    """
    Normaliza y valida que un texto requerido sea válido.
    
    Args:
        valor: El valor a normalizar.
        mensaje_obligatorio: Mensaje de error si el valor es vacío.
        mensaje_tipo: Mensaje de error si el valor no es texto.
    
    Returns:
        El texto normalizado (sin espacios al inicio/final).
    
    Raises:
        ValueError: Si el valor es vacío, no es texto, o es solo espacios.
    """
    if valor is None:
        raise ValueError(mensaje_obligatorio)

    if not isinstance(valor, str):
        raise ValueError(mensaje_tipo)

    valor = valor.strip()

    if not valor:
        raise ValueError(mensaje_obligatorio)

    return valor

def _validar_placa(placa: object) -> tuple[str, int, str, str]:
    """
    Valida el formato de una placa vehicular ecuatoriana.
    
    Acepta dos formatos:
    - Carro: AAA1111 (3 letras, 4 dígitos)
    - Moto: AA111A (2 letras, 3 dígitos, 1 letra)
    
    Args:
        placa: La placa a validar (puede incluir separadores como '-' o espacios).
    
    Returns:
        Tupla con (placa_normalizada, último_dígito, tipo, prefijo).
    
    Raises:
        ValueError: Si la placa no cumple con el formato requerido.
    """

    if placa is None:
        raise ValueError("Placa invalida: es obligatoria")

    if not isinstance(placa, str):
        raise ValueError("Placa invalida: debe ser texto")

    # Normalizar la placa (por si viene con espacios o en minusculas)
    placa = placa.strip().upper()

    if PATRON_SEPARADORES_CONSECUTIVOS.search(placa):
        raise ValueError("Placa invalida: separadores consecutivos no permitidos")

    # Quitar separadores comunes y validar que solo tenga letras y numeros
    placa = PATRON_SEPARADORES_PLACA.sub("", placa)
    if not placa:
        raise ValueError("Placa invalida: es obligatoria")

    if not placa.isalnum():
        raise ValueError("Placa invalida: solo letras y numeros")

    if len(placa) not in (6, 7):
        raise ValueError("Placa invalida: longitud esperada 6 (moto) o 7 (carro)")

    if PATRON_PLACA_CARRO.match(placa):
        ultimo_digito = int(placa[-1])
        prefijo = placa[:3]
        return placa, ultimo_digito, "carro", prefijo

    if PATRON_PLACA_MOTO.match(placa):
        ultimo_digito = int(placa[-2])
        prefijo = placa[:2]
        return placa, ultimo_digito, "moto", prefijo

    raise ValueError("Placa invalida: formato esperado AAA1111 o AA111A")

def obtener_info_placa(placa: object) -> dict[str, str | int]:
    """
    Extrae información detallada de una placa vehicular válida.
    
    Args:
        placa: La placa a procesar.
    
    Returns:
        Diccionario con claves: placa, último_dígito, tipo, prefijo.
    
    Raises:
        ValueError: Si la placa es inválida.
    """
    placa_norm, ultimo_digito, tipo, prefijo = _validar_placa(placa)
    return {
        "placa": placa_norm,
        "ultimo_digito": ultimo_digito,
        "tipo": tipo,
        "prefijo": prefijo
    }

def _validar_fecha(fecha: object) -> datetime:
    """
    Valida que una fecha esté en formato YYYY-MM-DD y no sea futura.
    
    Args:
        fecha: La fecha a validar (texto en formato YYYY-MM-DD).
    
    Returns:
        Objeto datetime con la fecha validada.
    
    Raises:
        ValueError: Si la fecha es inválida, tiene formato incorrecto o es futura.
    """
    fecha = _normalizar_texto_obligatorio(
        fecha,
        "Fecha invalida: es obligatoria",
        "Fecha invalida: debe ser texto"
    )
    fecha = fecha.replace("/", "-")

    if not PATRON_FECHA_ESTRICTA.match(fecha):
        raise ValueError("Fecha invalida: formato esperado YYYY-MM-DD")

    try:
        fecha_obj = datetime.strptime(fecha, FORMATO_FECHA)
    except ValueError as exc:
        raise ValueError("Fecha invalida: formato esperado YYYY-MM-DD") from exc

    if fecha_obj.date() > datetime.now().date():
        raise ValueError("Fecha invalida: no puede ser futura")

    return fecha_obj

def _validar_hora(hora: object) -> time:
    """
    Valida que una hora esté en formato HH:MM y dentro del rango permitido.
    
    Rango válido: 05:00 a 19:30.
    
    Args:
        hora: La hora a validar (texto en formato HH:MM).
    
    Returns:
        Objeto time con la hora validada.
    
    Raises:
        ValueError: Si la hora es inválida, tiene formato incorrecto o fuera de rango.
    """
    hora = _normalizar_texto_obligatorio(
        hora,
        "Hora invalida: es obligatoria",
        "Hora invalida: debe ser texto"
    )

    if not PATRON_HORA_ESTRICTA.match(hora):
        raise ValueError("Hora invalida: formato esperado HH:MM")

    try:
        hora_obj = datetime.strptime(hora, FORMATO_HORA).time()
    except ValueError as exc:
        raise ValueError("Hora invalida: formato esperado HH:MM") from exc

    if not (HORA_INICIO_VALIDACION <= hora_obj <= HORA_FIN_VALIDACION):
        raise ValueError("Hora invalida: rango permitido 05:00 a 19:30")

    return hora_obj

def validar_entrada(
    placa: object,
    fecha: object,
    hora: object
) -> tuple[dict[str, str | int] | None, datetime | None, time | None, dict[str, str]]:
    """
    Valida todos los parámetros de entrada (placa, fecha, hora).
    
    Realiza validación de cada campo independientemente y retorna los resultados.
    
    Args:
        placa: Placa vehicular a validar.
        fecha: Fecha en formato YYYY-MM-DD.
        hora: Hora en formato HH:MM.
    
    Returns:
        Tupla con (info_placa, fecha_obj, hora_obj, errores_dict).
        - Los objetos pueden ser None si hay error.
        - errores_dict contiene claves: 'placa', 'fecha', 'hora'.
    """
    errores = {}

    try:
        info = obtener_info_placa(placa)
    except ValueError as exc:
        errores["placa"] = str(exc)
        info = None

    try:
        fecha_obj = _validar_fecha(fecha)
    except ValueError as exc:
        errores["fecha"] = str(exc)
        fecha_obj = None

    try:
        hora_obj = _validar_hora(hora)
    except ValueError as exc:
        errores["hora"] = str(exc)
        hora_obj = None

    return info, fecha_obj, hora_obj, errores

def _esta_en_horario_restringido(hora_obj: time) -> bool:
    """
    Verifica si una hora cae dentro de los horarios restringidos.
    
    Horarios restringidos:
    - Mañana: 07:00 - 09:30
    - Tarde: 16:00 - 19:30
    
    Args:
        hora_obj: Objeto time a verificar.
    
    Returns:
        True si la hora está dentro de un horario restringido, False en caso contrario.
    """
    return any(inicio <= hora_obj <= fin for inicio, fin in FRANJAS_RESTRINGIDAS)

def _puede_circular(ultimo_digito: int, fecha_obj: datetime, hora_obj: time) -> bool:
    """
    Determina si un vehículo puede circular según su último dígito, fecha y hora.
    
    Implementa la lógica de Pico y Placa:
    - Lunes-Martes: Dígitos 1, 2
    - Miércoles-Jueves: Dígitos 5, 6
    - Viernes: Dígitos 9, 0
    
    Un vehículo NO puede circular si:
    - Su dígito coincide con la restricción del día
    - Y la hora está dentro de un horario restringido
    
    Args:
        ultimo_digito: Último dígito de la placa (0-9).
        fecha_obj: Objeto datetime de la consulta.
        hora_obj: Objeto time de la consulta.
    
    Returns:
        True si el vehículo puede circular, False si está restringido.
    """
    dia_semana = DIAS_SEMANA[fecha_obj.weekday()]

    digitos_restringidos = restricciones.get(dia_semana)
    if not digitos_restringidos:
        return True

    if ultimo_digito not in digitos_restringidos:
        return True

    return not _esta_en_horario_restringido(hora_obj)

def puede_circular(placa: object, fecha: object, hora: object) -> bool:
    """
    Valida si un vehículo puede circular en una fecha y hora específicas.
    
    Realiza validación completa de entrada y aplica las reglas de Pico y Placa.
    
    Args:
        placa: Placa vehicular (formato: AAA1111 o AA111A).
        fecha: Fecha de consulta (formato: YYYY-MM-DD).
        hora: Hora de consulta (formato: HH:MM).
    
    Returns:
        True si el vehículo puede circular, False si está restringido.
    
    Raises:
        ValueError: Si algún parámetro es inválido.
    """
    info, fecha_obj, hora_obj, errores = validar_entrada(placa, fecha, hora)
    if errores:
        primer_error = next(iter(errores.values()))
        raise ValueError(primer_error)

    ultimo_digito = info["ultimo_digito"]

    return _puede_circular(ultimo_digito, fecha_obj, hora_obj)
# AutoUpdate 2026-10-01 21:53:25
# AutoUpdate 2026-10-02 20:07:46
# AutoUpdate 2026-10-02 20:18:25
# AutoUpdate 2026-10-02 20:37:08
# AutoUpdate 2026-10-04 21:25:19
# AutoUpdate 2026-10-06 11:00:57
# AutoUpdate 2026-10-06 16:40:47
# AutoUpdate 2026-10-06 20:16:11
# AutoUpdate 2026-10-08 18:59:30
# AutoUpdate 2026-10-08 21:25:27
# AutoUpdate 2026-10-10 19:27:11
# AutoUpdate 2026-10-13 18:13:09
# AutoUpdate 2026-10-13 19:57:50
# AutoUpdate 2026-10-14 09:24:09
# AutoUpdate 2026-10-14 14:01:29
# AutoUpdate 2026-10-15 07:31:09
# AutoUpdate 2026-10-15 14:26:46
# AutoUpdate 2026-10-16 20:15:49
# AutoUpdate 2026-10-16 20:17:21
# AutoUpdate 2026-10-16 20:17:38
# AutoUpdate 2026-10-17 06:37:06
# AutoUpdate 2026-10-17 10:11:16
# AutoUpdate 2026-10-17 10:18:13
# AutoUpdate 2026-10-17 11:06:55
# AutoUpdate 2026-10-17 20:52:54
# AutoUpdate 2026-10-18 22:48:15
# AutoUpdate 2026-10-18 22:48:32
# AutoUpdate 2026-10-19 18:29:09
# AutoUpdate 2026-10-19 19:03:03
# AutoUpdate 2026-10-19 19:04:37
# AutoUpdate 2026-10-19 20:15:28
# AutoUpdate 2026-10-19 22:24:25
# AutoUpdate 2026-10-19 22:44:12
# AutoUpdate 2026-10-20 18:10:25
# AutoUpdate 2026-10-21 08:40:13
# AutoUpdate 2026-10-22 19:42:51
# AutoUpdate 2026-10-22 21:02:29
# AutoUpdate 2026-10-23 20:53:35
# AutoUpdate 2026-10-23 20:56:52
# AutoUpdate 2026-10-26 21:09:31
# AutoUpdate 2026-10-26 21:18:43
# AutoUpdate 2026-10-26 21:54:34
# AutoUpdate 2026-10-28 12:47:27
# AutoUpdate 2026-10-29 18:43:53
# AutoUpdate 2026-10-30 19:25:40
# AutoUpdate 2026-11-01 21:26:39
# AutoUpdate 2026-11-03 19:15:51
# AutoUpdate 2026-11-03 20:34:27
# AutoUpdate 2026-11-04 08:15:57
# AutoUpdate 2026-11-04 18:02:38
# AutoUpdate 2026-11-06 18:30:01
# AutoUpdate 2026-11-06 18:33:32
# AutoUpdate 2026-11-07 11:57:05
# AutoUpdate 2026-11-08 10:19:12
# AutoUpdate 2026-11-09 20:45:57
# AutoUpdate 2026-11-09 21:08:23
# AutoUpdate 2026-11-10 18:08:08
# AutoUpdate 2026-11-14 22:23:01
# AutoUpdate 2026-11-15 19:44:31
# AutoUpdate 2026-11-16 18:26:35
# AutoUpdate 2026-11-17 18:39:40
# AutoUpdate 2026-11-17 18:41:49
# AutoUpdate 2026-11-17 18:45:02
# AutoUpdate 2026-11-17 20:35:28
# AutoUpdate 2026-11-18 08:06:06
# AutoUpdate 2026-11-18 16:46:17
# AutoUpdate 2026-11-19 19:06:31
# AutoUpdate 2026-11-20 13:28:52
# AutoUpdate 2026-11-20 13:37:21
# AutoUpdate 2026-11-20 15:06:52
# AutoUpdate 2026-11-20 16:01:26
# AutoUpdate 2026-11-21 21:30:17
# AutoUpdate 2026-11-21 21:30:17
# AutoUpdate 2026-11-21 21:30:55
# AutoUpdate 2026-11-21 21:31:48
# AutoUpdate 2026-11-21 21:31:55
# AutoUpdate 2026-11-22 12:35:34
# AutoUpdate 2026-11-22 18:27:57
# AutoUpdate 2026-11-23 18:48:22
# AutoUpdate 2026-11-23 18:51:05
# AutoUpdate 2026-11-23 18:54:09
# AutoUpdate 2026-11-24 18:28:47
# AutoUpdate 2026-11-25 08:00:31
# AutoUpdate 2026-11-25 08:37:44
# AutoUpdate 2026-11-25 10:31:43
# AutoUpdate 2026-11-28 09:34:17
# AutoUpdate 2026-11-28 17:15:06
# AutoUpdate 2026-11-28 20:43:05
# AutoUpdate 2026-11-29 16:42:49
# AutoUpdate 2026-11-30 19:14:41
# AutoUpdate 2026-12-01 08:42:45
# AutoUpdate 2026-12-02 10:52:55
# AutoUpdate 2026-12-02 14:40:47
# AutoUpdate 2026-12-02 23:09:08
# AutoUpdate 2026-12-03 21:02:54
# AutoUpdate 2026-12-07 10:05:32
# AutoUpdate 2026-12-07 20:08:06
# AutoUpdate 2026-12-07 20:24:09
# AutoUpdate 2026-12-08 18:23:42
# AutoUpdate 2026-12-08 18:31:27
# AutoUpdate 2026-12-08 21:40:53
# AutoUpdate 2026-12-09 09:07:13
# AutoUpdate 2026-12-09 09:44:58
# AutoUpdate 2026-12-09 17:33:51
# AutoUpdate 2026-12-09 20:57:12
# AutoUpdate 2026-12-10 18:56:23
# AutoUpdate 2026-12-11 18:49:40
# AutoUpdate 2026-12-11 20:48:39
# AutoUpdate 2026-12-13 20:43:33
# AutoUpdate 2026-12-15 18:50:55
# AutoUpdate 2026-12-15 20:12:48
# AutoUpdate 2026-12-15 20:13:10
# AutoUpdate 2026-12-16 09:10:19
# AutoUpdate 2026-12-16 09:19:01
# AutoUpdate 2026-12-16 11:05:33
# AutoUpdate 2026-12-17 18:49:22
# AutoUpdate 2026-12-17 18:53:43
# AutoUpdate 2026-12-17 18:54:10
# AutoUpdate 2026-12-18 19:45:08
# AutoUpdate 2026-12-18 19:48:04
# AutoUpdate 2026-12-19 10:26:46
# AutoUpdate 2026-12-20 11:59:34
# AutoUpdate 2026-12-20 12:02:46
# AutoUpdate 2026-12-20 21:36:32
# AutoUpdate 2026-12-20 22:18:28
# AutoUpdate 2026-12-24 12:37:19
# AutoUpdate 2026-12-24 12:38:59
# AutoUpdate 2026-12-24 12:50:37
# AutoUpdate 2026-12-24 12:51:45
# AutoUpdate 2026-12-25 12:15:04
# AutoUpdate 2026-12-25 17:07:04
# AutoUpdate 2026-12-25 20:46:55
# AutoUpdate 2026-12-26 19:10:03
# AutoUpdate 2026-12-27 08:58:12
# AutoUpdate 2026-12-28 20:11:21
# AutoUpdate 2027-01-01 12:47:09
# AutoUpdate 2027-01-02 07:48:20
# AutoUpdate 2027-01-02 13:48:59