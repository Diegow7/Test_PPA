import os
import time
import hmac
from collections import defaultdict, deque
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv()

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pathlib import Path

from pico_placa import (
    HORA_FIN_VALIDACION,
    HORA_INICIO_VALIDACION,
    MANANA_FIN,
    MANANA_INICIO,
    TARDE_FIN,
    TARDE_INICIO,
    restricciones,
    validar_entrada,
    _puede_circular,
)

# Crear app
APP_VERSION = (os.getenv("APP_VERSION") or "").strip() or "1.0.0"
APP_NAME = "pico-placa"
app = FastAPI(
    title="Pico y Placa API",
    version=APP_VERSION,
    description="API for checking vehicle circulation restrictions.",
    docs_url="/docs",
    redoc_url="/redoc"
)
APP_START_TIME = time.monotonic()

API_KEY = (os.getenv("API_KEY") or "").strip()
RATE_LIMIT_MAX = int(os.getenv("RATE_LIMIT_MAX", "30"))
RATE_LIMIT_WINDOW_SEC = int(os.getenv("RATE_LIMIT_WINDOW_SEC", "60"))
HISTORY_LIMIT = int(os.getenv("HISTORY_LIMIT", "20"))
CORS_ORIGINS = [
    origen.strip()
    for origen in os.getenv("CORS_ORIGINS", "http://localhost:8000").split(",")
    if origen.strip()
]

def _parse_prefijos(valor):
    if not valor:
        return []

    return [
        item.strip().upper()
        for item in valor.split(",")
        if item.strip()
    ]

PREFIJOS_CARRO = _parse_prefijos(
    os.getenv("PREFIJOS_CARRO", "ABC,DEF,GHI,JKL,MNO,PQR,STU,XYZ")
)
PREFIJOS_MOTO = _parse_prefijos(
    os.getenv("PREFIJOS_MOTO", "AB,CD,EF,GH,JK,LM,NP,QR,ST,UV")
)

_rate_limit_buckets: dict[str, deque[float]] = defaultdict(deque)
_historial_consultas: list[dict[str, str]] = []

frontend_dir = Path(__file__).resolve().parents[1] / "frontend"
app.mount("/static", StaticFiles(directory=frontend_dir), name="static")

# Permitir conexión frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Modelo de datos
class Vehiculo(BaseModel):
    placa: str
    fecha: str
    hora: str

class Consulta(BaseModel):
    placa: str
    fecha: str
    hora: str
    resultado: str
    timestamp: str

class ReglaDia(BaseModel):
    dia: str
    digitos: list[int]

class ReglasPicoPlaca(BaseModel):
    prefijos_carro: list[str]
    prefijos_moto: list[str]
    horario_validacion: str
    franjas_restringidas: list[str]
    restricciones_por_dia: list[ReglaDia]

class ResultadoLimpiezaHistorial(BaseModel):
    historial_vacio: bool
    eliminadas: int
    restantes: int
    message: str

def verificar_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")):
    if not API_KEY:
        raise HTTPException(status_code=500, detail="API key no configurada")

    api_key_header = (x_api_key or "").strip()

    if not hmac.compare_digest(
        api_key_header.encode("utf-8"),
        API_KEY.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="API key invalida")

    return api_key_header

def verificar_rate_limit(request: Request):
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _rate_limit_buckets[client_ip]

    # Limpiar solicitudes fuera de la ventana
    while bucket and (now - bucket[0]) >= RATE_LIMIT_WINDOW_SEC:
        bucket.popleft()

    if len(bucket) >= RATE_LIMIT_MAX:
        raise HTTPException(
            status_code=429,
            detail="Demasiadas solicitudes, intenta mas tarde"
        )

    bucket.append(now)

def _procesar_consulta(vehiculo: Vehiculo) -> dict:
    try:
        info_placa, fecha_obj, hora_obj, errores = validar_entrada(
            vehiculo.placa,
            vehiculo.fecha,
            vehiculo.hora
        )
        if errores:
            raise HTTPException(status_code=400, detail=errores)

        permitido = _puede_circular(
            info_placa["ultimo_digito"],
            fecha_obj,
            hora_obj
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    errores_prefijo = {}
    prefijos_config = (
        PREFIJOS_CARRO if info_placa["tipo"] == "carro" else PREFIJOS_MOTO
    )
    if prefijos_config and info_placa["prefijo"] not in prefijos_config:
        errores_prefijo["placa"] = (
            "Prefijo no reconocido para "
            f"{info_placa['tipo']}: {info_placa['prefijo']}"
        )
        raise HTTPException(status_code=400, detail=errores_prefijo)

    resultado = (
        "Puede circular"
        if permitido
        else
        "No puede circular"
    )

    return {
        "placa": info_placa["placa"],
        "fecha": fecha_obj.strftime("%Y-%m-%d"),
        "hora": hora_obj.strftime("%H:%M"),
        "resultado": resultado
    }

# Ruta principal
@app.get("/")
def home():
    return FileResponse(frontend_dir / "index.html")

# Ruta para validar circulación
@app.post("/validar")
def validar_vehiculo(
    vehiculo: Vehiculo,
    _: str = Depends(verificar_api_key),
    __: None = Depends(verificar_rate_limit)
):
    respuesta = _procesar_consulta(vehiculo)

    _historial_consultas.insert(0, {
        "placa": respuesta["placa"],
        "fecha": respuesta["fecha"],
        "hora": respuesta["hora"],
        "resultado": respuesta["resultado"],
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds")
    })

    if len(_historial_consultas) > HISTORY_LIMIT:
        _historial_consultas.pop()

    return respuesta

@app.post("/simular")
def simular_vehiculo(
    vehiculo: Vehiculo,
    _: str = Depends(verificar_api_key),
    __: None = Depends(verificar_rate_limit)
):
    respuesta = _procesar_consulta(vehiculo)
    respuesta["simulado"] = True
    return respuesta

@app.get("/health")
def healthcheck():
    return {
        "status": "ok",
        "service": APP_NAME,
        "version": APP_VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "historial_consultas": len(_historial_consultas),
        "uptime_seconds": round(time.monotonic() - APP_START_TIME, 2),
        "api_key_configurada": bool(API_KEY),
        "rate_limit_max": RATE_LIMIT_MAX,
        "rate_limit_window_sec": RATE_LIMIT_WINDOW_SEC,
        "history_limit": HISTORY_LIMIT
    }

@app.get("/reglas", response_model=ReglasPicoPlaca)
def obtener_reglas(
    _: str = Depends(verificar_api_key),
    __: None = Depends(verificar_rate_limit)
):
    return {
        "prefijos_carro": PREFIJOS_CARRO,
        "prefijos_moto": PREFIJOS_MOTO,
        "horario_validacion": (
            f"{HORA_INICIO_VALIDACION.strftime('%H:%M')}-"
            f"{HORA_FIN_VALIDACION.strftime('%H:%M')}"
        ),
        "franjas_restringidas": [
            f"{MANANA_INICIO.strftime('%H:%M')}-{MANANA_FIN.strftime('%H:%M')}",
            f"{TARDE_INICIO.strftime('%H:%M')}-{TARDE_FIN.strftime('%H:%M')}"
        ],
        "restricciones_por_dia": [
            {"dia": dia, "digitos": digitos}
            for dia, digitos in restricciones.items()
        ]
    }

@app.get("/historial", response_model=list[Consulta])
def obtener_historial(
    _: str = Depends(verificar_api_key),
    __: None = Depends(verificar_rate_limit)
):
    return _historial_consultas

@app.post("/historial/limpiar", response_model=ResultadoLimpiezaHistorial)
def limpiar_historial(
    _: str = Depends(verificar_api_key),
    __: None = Depends(verificar_rate_limit)
):
    cantidad = len(_historial_consultas)
    _historial_consultas.clear()
    return {
        "historial_vacio": True,
        "eliminadas": cantidad,
        "restantes": len(_historial_consultas),
        "message": "History cleared successfully"
    }
#*
# AutoUpdate 2026-10-01 21:50:21
# AutoUpdate 2026-10-02 11:26:05
# AutoUpdate 2026-10-02 14:00:22
# AutoUpdate 2026-10-02 19:38:52
# AutoUpdate 2026-10-03 08:59:41
# AutoUpdate 2026-10-04 20:32:06
# AutoUpdate 2026-10-05 18:34:10
# AutoUpdate 2026-10-06 20:53:27
# AutoUpdate 2026-10-07 09:02:13
# AutoUpdate 2026-10-07 11:26:46
# AutoUpdate 2026-10-07 12:05:16
# AutoUpdate 2026-10-07 14:29:34
# AutoUpdate 2026-10-07 18:31:55
# AutoUpdate 2026-10-08 21:21:53
# AutoUpdate 2026-10-09 10:58:56
# AutoUpdate 2026-10-09 14:24:53
# AutoUpdate 2026-10-09 14:26:30
# AutoUpdate 2026-10-09 20:09:38
# AutoUpdate 2026-10-11 08:41:24
# AutoUpdate 2026-10-11 11:26:03
# AutoUpdate 2026-10-11 14:19:55
# AutoUpdate 2026-10-11 19:54:39
# AutoUpdate 2026-10-12 18:25:56
# AutoUpdate 2026-10-13 19:58:11
# AutoUpdate 2026-10-13 19:58:41
# AutoUpdate 2026-10-13 20:01:39
# AutoUpdate 2026-10-13 20:07:46
# AutoUpdate 2026-10-13 20:11:43
# AutoUpdate 2026-10-14 10:58:29
# AutoUpdate 2026-10-14 22:20:45
# AutoUpdate 2026-10-15 19:40:43
# AutoUpdate 2026-10-16 18:48:14
# AutoUpdate 2026-10-16 20:11:29
# AutoUpdate 2026-10-17 10:09:10
# AutoUpdate 2026-10-17 10:13:00
# AutoUpdate 2026-10-18 10:45:31
# AutoUpdate 2026-10-18 14:52:43
# AutoUpdate 2026-10-18 22:48:44
# AutoUpdate 2026-10-18 22:48:56
# AutoUpdate 2026-10-19 18:21:29
# AutoUpdate 2026-10-19 21:20:44
# AutoUpdate 2026-10-19 22:28:17
# AutoUpdate 2026-10-19 22:46:18
# AutoUpdate 2026-10-21 07:38:12
# AutoUpdate 2026-10-21 08:42:32
# AutoUpdate 2026-10-21 14:16:09
# AutoUpdate 2026-10-23 20:59:37
# AutoUpdate 2026-10-24 15:39:27
# AutoUpdate 2026-10-24 16:23:16
# AutoUpdate 2026-10-25 09:35:56
# AutoUpdate 2026-10-25 21:50:29
# AutoUpdate 2026-10-25 22:42:13
# AutoUpdate 2026-10-26 18:42:45
# AutoUpdate 2026-10-26 21:11:41
# AutoUpdate 2026-10-27 20:31:19
# AutoUpdate 2026-10-28 07:41:31
# AutoUpdate 2026-10-28 14:28:40
# AutoUpdate 2026-10-28 21:55:29
# AutoUpdate 2026-10-28 21:59:19
# AutoUpdate 2026-10-31 08:18:41
# AutoUpdate 2026-11-01 21:21:36
# AutoUpdate 2026-11-03 18:59:34
# AutoUpdate 2026-11-03 19:20:02
# AutoUpdate 2026-11-03 19:20:08
# AutoUpdate 2026-11-04 12:55:00
# AutoUpdate 2026-11-04 14:10:22
# AutoUpdate 2026-11-05 18:14:52
# AutoUpdate 2026-11-05 18:29:45
# AutoUpdate 2026-11-05 18:53:44
# AutoUpdate 2026-11-05 18:56:10
# AutoUpdate 2026-11-05 19:52:48
# AutoUpdate 2026-11-06 20:32:21
# AutoUpdate 2026-11-08 14:23:20
# AutoUpdate 2026-11-08 15:03:06
# AutoUpdate 2026-11-08 20:08:30
# AutoUpdate 2026-11-09 18:19:37
# AutoUpdate 2026-11-09 20:46:48
# AutoUpdate 2026-11-10 18:03:55
# AutoUpdate 2026-11-10 22:32:14
# AutoUpdate 2026-11-11 12:01:50
# AutoUpdate 2026-11-11 14:02:39
# AutoUpdate 2026-11-11 18:36:07
# AutoUpdate 2026-11-11 21:08:15
# AutoUpdate 2026-11-12 18:40:02
# AutoUpdate 2026-11-12 19:43:11
# AutoUpdate 2026-11-13 18:45:06
# AutoUpdate 2026-11-14 22:19:08
# AutoUpdate 2026-11-14 22:35:03
# AutoUpdate 2026-11-14 23:02:51
# AutoUpdate 2026-11-14 23:03:09
# AutoUpdate 2026-11-17 18:18:12
# AutoUpdate 2026-11-17 18:36:05
# AutoUpdate 2026-11-18 14:40:09
# AutoUpdate 2026-11-18 16:41:14
# AutoUpdate 2026-11-18 16:51:22
# AutoUpdate 2026-11-18 17:55:08
# AutoUpdate 2026-11-21 21:31:13
# AutoUpdate 2026-11-22 10:26:46
# AutoUpdate 2026-11-23 18:48:49
# AutoUpdate 2026-11-23 19:29:26
# AutoUpdate 2026-11-25 10:05:30
# AutoUpdate 2026-11-25 10:15:30
# AutoUpdate 2026-11-25 10:32:05
# AutoUpdate 2026-11-25 21:27:29
# AutoUpdate 2026-11-26 22:55:28
# AutoUpdate 2026-11-27 18:32:10
# AutoUpdate 2026-11-28 09:41:06
# AutoUpdate 2026-11-28 09:41:41
# AutoUpdate 2026-11-28 12:43:53
# AutoUpdate 2026-11-30 18:13:30
# AutoUpdate 2026-11-30 19:13:11
# AutoUpdate 2026-11-30 21:29:04
# AutoUpdate 2026-12-01 11:38:13
# AutoUpdate 2026-12-01 14:40:07
# AutoUpdate 2026-12-01 18:35:24
# AutoUpdate 2026-12-02 09:09:53
# AutoUpdate 2026-12-02 13:46:06
# AutoUpdate 2026-12-04 19:04:06
# AutoUpdate 2026-12-05 08:52:55
# AutoUpdate 2026-12-06 21:29:27
# AutoUpdate 2026-12-07 19:48:36
# AutoUpdate 2026-12-08 18:16:46
# AutoUpdate 2026-12-08 21:40:02
# AutoUpdate 2026-12-08 22:06:27
# AutoUpdate 2026-12-09 10:33:42
# AutoUpdate 2026-12-11 18:44:37
# AutoUpdate 2026-12-11 18:52:09
# AutoUpdate 2026-12-11 21:53:19
# AutoUpdate 2026-12-13 20:07:17
# AutoUpdate 2026-12-14 19:25:35
# AutoUpdate 2026-12-14 19:28:39
# AutoUpdate 2026-12-14 19:31:00
# AutoUpdate 2026-12-15 20:12:24
# AutoUpdate 2026-12-15 20:57:37
# AutoUpdate 2026-12-16 09:44:54
# AutoUpdate 2026-12-16 15:13:21
# AutoUpdate 2026-12-16 22:04:05
# AutoUpdate 2026-12-17 18:56:58
# AutoUpdate 2026-12-18 19:49:39
# AutoUpdate 2026-12-20 11:22:07
# AutoUpdate 2026-12-20 11:59:19
# AutoUpdate 2026-12-20 20:08:38