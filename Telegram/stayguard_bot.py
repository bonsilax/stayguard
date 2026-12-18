import os
import time
import math
from getpass import getpass

import requests

# CONFIGURACION
CHAT_ID = int(os.getenv("TELEGRAM_CHAT_ID", "0"))
ORION_URL = "http://localhost:1026/v2/entities/StayGuard01"
TEMP_MIN, TEMP_MAX = 15, 30
HUM_MIN, HUM_MAX = 30, 70
AGUA_MAX = 200
TOKEN = ""


def telegram(metodo, parametros):
    url = f"https://api.telegram.org/bot{TOKEN}/{metodo}"
    r = requests.post(url, json=parametros, timeout=10)
    r.raise_for_status()
    respuesta = r.json()
    if not respuesta.get("ok"):
        raise RuntimeError("Telegram no ha aceptado la peticion")
    return respuesta["result"]


def enviar_mensaje(texto):
    telegram("sendMessage", {"chat_id": CHAT_ID, "text": texto})


def obtener_datos():
    r = requests.get(ORION_URL, timeout=5)
    r.raise_for_status()
    datos = r.json()
    p = datos["doorOpen"]["value"]
    a = datos["waterLevel"]["value"]
    t = datos["temperature"]["value"]
    h = datos["relativeHumidity"]["value"]
    if p not in (0, 1) or not all(math.isfinite(v) for v in (a, t, h)):
        raise ValueError("Lecturas invalidas")
    if not (0 <= a <= 4095 and 0 <= h <= 100):
        raise ValueError("Lecturas fuera del rango del sensor")
    return p, a, t, h


def rango(valor, minimo, maximo):
    if valor < minimo:
        return "baja"
    if valor > maximo:
        return "alta"
    return "normal"


def comprobar_sensores(datos, anteriores):
    p, a, t, h = datos
    nuevos = {
        "puerta": "alerta" if p == 1 else "normal",
        "agua": "alerta" if a >= AGUA_MAX else "normal",
        "temperatura": rango(t, TEMP_MIN, TEMP_MAX),
        "humedad": rango(h, HUM_MIN, HUM_MAX)
    }
    mensajes = {
        "puerta": {
            "alerta": "🚨 Puerta abierta",
            "normal": "✅ Puerta cerrada"
        },
        "agua": {
            "alerta": f"💧 Fuga detectada. Lectura: {a}",
            "normal": "✅ Ya no se detecta agua"
        },
        "temperatura": {
            "alta": f"🌡️ Temperatura alta: {t:.1f} °C",
            "baja": f"🥶 Temperatura baja: {t:.1f} °C",
            "normal": f"✅ Temperatura normal: {t:.1f} °C"
        },
        "humedad": {
            "alta": f"⚠️ Humedad alta: {h:.1f} %",
            "baja": f"⚠️ Humedad baja: {h:.1f} %",
            "normal": f"✅ Humedad normal: {h:.1f} %"
        }
    }
    avisos = [mensajes[s][nuevos[s]] for s in nuevos
              if nuevos[s] != anteriores[s]]
    if avisos:
        enviar_mensaje("🏠 STAYGUARD\n\n" + "\n".join(avisos))
        anteriores.update(nuevos)


def mensaje_estado(datos):
    if datos is None:
        return "⚠️ No se pueden consultar los sensores en FIWARE."
    p, a, t, h = datos
    puerta = "Abierta 🚨" if p == 1 else "Cerrada ✅"
    agua = "Fuga detectada 💧" if a >= AGUA_MAX else "Sin fuga ✅"
    return (
        "🏠 STAYGUARD — Ultimas lecturas de Orion\n\n"
        f"🚪 Puerta: {puerta}\n"
        f"💧 Agua: {agua}\n"
        f"Lectura de agua: {a}\n"
        f"🌡️ Temperatura: {t:.1f} °C ({rango(t, TEMP_MIN, TEMP_MAX)})\n"
        f"💨 Humedad: {h:.1f} % ({rango(h, HUM_MIN, HUM_MAX)})"
    )


def main():
    global TOKEN
    TOKEN = os.getenv("TELEGRAM_BOT_TOKEN") or getpass("Token del bot: ").strip()
    anteriores = dict.fromkeys(("puerta", "agua", "temperatura", "humedad"), "normal")
    offset = 0
    iniciado = False
    print("StayGuard iniciado. Ctrl+C para detener.")
    while True:
        datos = None
        try:
            datos = obtener_datos()
            print("Lecturas FIWARE:", datos)
        except (requests.RequestException, ValueError, KeyError, TypeError) as e:
            print("Error leyendo FIWARE:", type(e).__name__)

        try:
            if not iniciado:
                enviar_mensaje("🏠 StayGuard iniciado. Escribe /estado para consultar los sensores.")
                iniciado = True
            if datos is not None:
                comprobar_sensores(datos, anteriores)

            # Recibir comandos sin bloquear mucho tiempo el monitor.
            novedades = telegram("getUpdates", {"offset": offset, "timeout": 2})
            for novedad in novedades:
                mensaje = novedad.get("message", {})
                if mensaje.get("chat", {}).get("id") == CHAT_ID:
                    texto = mensaje.get("text", "").strip().lower()
                    if texto == "/estado":
                        enviar_mensaje(mensaje_estado(datos))
                    elif texto == "/start":
                        enviar_mensaje("Bienvenido a StayGuard. Usa /estado para consultar tu vivienda.")
                offset = novedad["update_id"] + 1
        except (requests.RequestException, RuntimeError, ValueError, KeyError) as e:
            print("Error de Telegram:", type(e).__name__)

        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBot detenido.")