# StayGuard

Sistema IoT de monitorización del hogar

**Integrantes:** David Jávega Luis e Iván Bazar Herrera
**Asignatura:** Internet de Nueva Generación y Tratamiento de Datos
**Grado:** Ciencia e Ingeniería de Datos (UPCT)

## 1. Descripción del proyecto

Con StayGuard simulamos la monitorización de una vivienda con una maqueta y varios sensores conectados a un ESP32. Detecta si la puerta está abierta o cerrada, si hay una fuga de agua, y mide la temperatura y la humedad.

El ESP32 envía las mediciones por WiFi a FIWARE cada cinco segundos aproximadamente. El histórico se guarda en CrateDB y se muestra en Grafana. Además, un bot de Telegram avisa cuando cambia el estado de los sensores y permite consultar las últimas mediciones desde el móvil.

![Montaje físico de StayGuard](img/montaje.png)

## 2. Materiales y herramientas

- **Hardware:** ESP32 DevKit V1 (ESP-WROOM-32), sensor magnético MC-38, sensor de agua ARCELI, sensor de temperatura y humedad HTU21D-F, protoboard, cables Dupont, cable USB y la maqueta de una vivienda.
- **Programación del ESP32:** Arduino IDE y la biblioteca Adafruit HTU21DF.
- **Plataforma:** máquina virtual Ubuntu en VirtualBox sobre Windows 11, con Docker Compose para Orion Context Broker, MongoDB, QuantumLeap, CrateDB y Grafana.
- **Pruebas y bot:** Insomnia para probar la API, y Python 3 con la biblioteca `requests` para el bot.

## 3. Arquitectura y desarrollo

![Arquitectura de StayGuard](img/arquitectura.png)

```text
Sensores → ESP32 → WiFi / HTTP PATCH (JSON) → Orion
                                              ├── ↔ MongoDB
                                              ├── QuantumLeap → CrateDB → Grafana
                                              └── Bot Python ↔ API Telegram ↔ Móvil
```

Orion guarda los últimos valores de los sensores en MongoDB. Mediante una suscripción NGSIv2 avisa de las actualizaciones a QuantumLeap, que las guarda en CrateDB, y Grafana consulta esa base de datos. El bot se ejecuta en Ubuntu, fuera de Docker, y consulta Orion con HTTP GET. Para hablar con Telegram usa HTTPS.

Pasos que seguimos:

1. Configuramos la plataforma, creamos la entidad `StayGuard01` y la suscripción a QuantumLeap.
2. Probamos las peticiones POST, GET y PATCH con Insomnia y montamos los paneles de Grafana con datos simulados.
3. Probamos los tres sensores por separado y después los conectamos al mismo ESP32 en la maqueta.
4. Programamos el envío de las mediciones reales y configuramos la red WiFi y el reenvío de puertos de VirtualBox.
5. Comprobamos que los datos llegaban a Orion y se veían en Grafana.
6. Desarrollamos el bot de Telegram y probamos las alertas y el comando `/estado` con los sensores reales.

## 4. Montaje electrónico

![Sensor magnético instalado en la maqueta](img/maqueta.png)

Para hacer el montaje, desconecta primero el ESP32 del USB y usa una tierra común (GND).

| Componente | Terminal | ESP32 |
|---|---|---|
| MC-38 | Primer cable | GPIO32 (D32) |
| MC-38 | Segundo cable | GND |
| ARCELI | S | GPIO34 (D34) |
| ARCELI | + | 3V3 |
| ARCELI | − | GND |
| HTU21D-F | VIN | 3V3 |
| HTU21D-F | GND | GND |
| HTU21D-F | SDA | GPIO21 (D21) |
| HTU21D-F | SCL | GPIO22 (D22) |

- **Puerta:** el sensor magnético no tiene polaridad. Usamos `INPUT_PULLUP`: LOW es puerta cerrada y HIGH es puerta abierta.
- **Agua:** el sensor da una lectura analógica de 12 bits, de 0 a 4095. Fijamos el umbral de fuga en 200 (inclusive). Este valor no representa litros ni profundidad.
- **Temperatura y humedad:** el HTU21D-F usa I²C. Su pin 3Vo se deja sin conectar.

## 5. Cómo ponerlo en marcha

### 5.1. Arrancar la plataforma

Con Ubuntu, Docker y Docker Compose instalados, abre una terminal en la carpeta `FIWARE` y ejecuta:

```bash
docker compose up -d
```

(Con Compose v1 se usa `docker-compose up -d`.) Si los contenedores ya existen, basta con:

```bash
docker start fiware-mongo fiware-crate fiware-orion fiware-quantumleap fiware-grafana
docker ps
```

El despliegue desde cero no lo hemos probado de principio a fin; las pruebas las hicimos sobre nuestra instalación. QuantumLeap usa la etiqueta `latest` en el Compose, así que su versión puede variar.

| Servicio | Dirección desde Ubuntu |
|---|---|
| Orion | http://localhost:1026 |
| QuantumLeap | http://localhost:8668 |
| CrateDB | http://localhost:4200 |
| Grafana | http://localhost:3000 |

Para comprobar que Orion funciona: `curl http://localhost:1026/version`

### 5.2. Crear la entidad y la suscripción

En Orion usamos la entidad `StayGuard01`, de tipo `HomeMonitoring`, con estos atributos de tipo `Number`:

| Atributo | Significado |
|---|---|
| `doorOpen` | 0: cerrada; 1: abierta |
| `waterLeak` | 0: sin fuga; 1: fuga detectada |
| `waterLevel` | Lectura analógica del sensor de agua |
| `temperature` | Temperatura en °C |
| `relativeHumidity` | Humedad relativa en % |

También existe `windowOpen`, que dejamos en la configuración original pero no se usa en el montaje final.

Comprueba si la entidad existe con `curl -i http://localhost:1026/v2/entities/StayGuard01`. Si devuelve HTTP 404, créala desde la carpeta `FIWARE`:

```bash
curl -i -X POST http://localhost:1026/v2/entities \
  -H 'Content-Type: application/json' -d @entidad.json
```

Consulta las suscripciones con `curl -s http://localhost:1026/v2/subscriptions | python3 -m json.tool`. Si no sale la de StayGuard, créala:

```bash
curl -i -X POST http://localhost:1026/v2/subscriptions \
  -H 'Content-Type: application/json' -d @suscripcion.json
```

Ambas deben devolver HTTP 201. La suscripción envía las actualizaciones a `http://quantumleap:8668/v2/notify` dentro de Docker. No las repitas si ya existen. Los ceros iniciales de la entidad son valores de inicialización: hay que esperar a que el ESP32 envíe datos reales.

### 5.3. Configurar la red WiFi

En Windows 11 usamos la zona con cobertura inalámbrica móvil, con nombre `StayGuard`, banda de 2,4 GHz y contraseña propia. Con `ipconfig` se ve la IP del adaptador; en nuestro caso es `192.168.137.1`.

La máquina virtual usa NAT, así que en la configuración de red de VirtualBox añadimos una regla de reenvío de puertos:

| Parámetro | Valor |
|---|---|
| Nombre | StayGuard-Orion |
| Protocolo | TCP |
| IP anfitrión | 192.168.137.1 |
| Puerto anfitrión | 1026 |
| IP invitado | 10.0.2.15 |
| Puerto invitado | 1026 |

En el cortafuegos de Windows hay que permitir el acceso TCP al puerto 1026 solo desde la subred de la zona WiFi (`192.168.137.0/24`). Mantén el cortafuegos activado y usa los servicios solo en un entorno local de pruebas; no los expongas a Internet.

Desde el navegador de Windows comprueba que responde `http://192.168.137.1:1026/version`. Si cambian las IP, adapta el reenvío y la URL del código Arduino.

### 5.4. Programar el ESP32

Abre `StayGuard_/StayGuard_.ino` en Arduino IDE. Instala el soporte de placas ESP32 y la biblioteca Adafruit HTU21DF (con sus dependencias). Selecciona la placa **ESP32 Dev Module** y el puerto COM.

Escribe el nombre y la contraseña de tu WiFi en tu copia local del programa. La dirección a la que enviamos los datos es:

```text
http://192.168.137.1:1026/v2/entities/StayGuard01/attrs
```

Compila y sube el código. Abre el Monitor Serie a 115200 baudios y comprueba que salen las mediciones y el código HTTP 204, que significa que Orion ha aceptado la actualización. Una vez cargado, el ESP32 ejecuta el programa cada vez que se alimenta, sin necesidad de tener Arduino IDE abierto.

### 5.5. Configurar Grafana

Abre `http://localhost:3000` desde Ubuntu. Para una instalación nueva, crea un origen de datos PostgreSQL desde Connections → Data sources. Estos son los parámetros de nuestra instalación local:

| Campo | Valor |
|---|---|
| Nombre | AirQuality (nombre del origen que usamos) |
| Host | `crate:5432` |
| Base de datos | `doc` |
| Usuario | `crate` |
| Contraseña | Vacía en nuestra instalación local |
| TLS/SSL Mode | `disable` |
| Versión PostgreSQL | 9.3 |
| TimescaleDB | Desactivado |

Las credenciales iniciales del Compose (`admin/admin`) son solo para pruebas locales; cámbialas si lo usas fuera de ese entorno.

Pulsa Save & test e importa `Grafana/dashboard.json` desde Dashboards → New → Import. Si el identificador del origen de datos (UID) no coincide con el de la exportación, edita los cinco paneles y selecciona el origen que acabas de crear (también en las consultas si hace falta). Guarda el dashboard.

QuantumLeap crea la tabla del histórico cuando recibe las primeras notificaciones. Por ejemplo, para la temperatura usamos:

```sql
SELECT CAST(time_index AS TIMESTAMP) AS "time", temperature
FROM ethomemonitoring
ORDER BY time_index ASC;
```

Hay dos gráficos (temperatura y humedad) y tres indicadores (puerta, fuga y lectura de agua), con actualización cada cinco segundos. Para ver las mediciones recientes se pueden seleccionar los últimos cinco minutos.

### 5.6. Ejecutar el bot de Telegram

El bot consulta la entidad de Orion y envía un aviso cuando cambia el estado de un sensor, tanto al detectar un problema como al volver a la normalidad. Si cambian varios estados a la vez, los agrupa en un solo mensaje. Criterios de alerta:

| Parámetro | Cuándo se genera una alerta |
|---|---|
| Puerta | Abierta (`doorOpen = 1`) |
| Agua | Lectura mayor o igual a 200 |
| Temperatura | Fuera del intervalo de 15 a 30 °C |
| Humedad | Fuera del intervalo del 30 al 70 % |

Con `/estado` se consultan las últimas lecturas de Orion y con `/start` sale un mensaje de bienvenida. El bot solo atiende al chat autorizado.

Para configurarlo:

1. Crea un bot con `@BotFather` en Telegram (`/newbot`) y guarda el token de forma privada. Si un token se ha compartido, revócalo y genera otro.
2. Abre el chat privado del bot y envía `/start`. En Ubuntu instala `requests`:

   ```bash
   sudo apt install python3-requests
   ```

3. Para obtener el ID del chat, detén cualquier otra instancia del bot y ejecuta `python3` en la terminal. Introduce este código en el intérprete:

   ```python
   from getpass import getpass
   import requests
   token = getpass("Token del bot: ")
   r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15)
   r.raise_for_status()
   for u in r.json().get("result", []):
       chat = u.get("message", {}).get("chat", {})
       if chat.get("type") == "private":
           print(chat["id"])
   ```

   Sal con `Ctrl+D`. Si no aparece ningún ID, envía un mensaje nuevo al bot y repite.
4. Guarda el ID del chat en una variable de entorno, en la misma terminal donde vas a arrancar el bot:

   ```bash
   export TELEGRAM_CHAT_ID=tu_id
   ```

5. Arranca FIWARE, conecta el ESP32 y comprueba que llegan mediciones recientes. Ubuntu necesita Internet para hablar con Telegram.
6. Desde la carpeta `Telegram`, ejecuta:

   ```bash
   python3 stayguard_bot.py
   ```

   Escribe el token cuando lo pida (no se verán caracteres en pantalla). También se puede usar la variable de entorno `TELEGRAM_BOT_TOKEN`.

Deja el programa en ejecución mientras uses el sistema; se detiene con `Ctrl+C`. Solo debe haber una instancia del bot con el mismo token. El token y el ID del chat no se guardan en el código.

## 6. Pruebas y resultados

![Grafana en estado normal y con fuga](img/grafana_normal_fuga.png)

Con los tres sensores conectados, Grafana mostraba la puerta cerrada y una lectura de agua de 0 en estado normal. Al abrir la puerta y mojar el sensor, los indicadores cambiaron y la lectura de agua llegó a 959. La temperatura se mantuvo en torno a 20,6 °C y la humedad en torno al 63 %. En el Monitor Serie comprobamos que Orion devolvía HTTP 204.

![Avisos y comando /estado en Telegram](img/telegram.png)

Probamos Telegram con el montaje real y recibimos los avisos de apertura, fuga, recuperación del sensor de agua y cierre de la puerta. `/estado` devolvió una lectura de agua de 0 en estado normal y de 1531 durante la incidencia (la alerta de fuga había mostrado 1138 un instante antes). Las alertas de temperatura y humedad las probamos con datos simulados.

Para repetir las pruebas, deja pasar unos segundos entre cada cambio de estado y comprueba Grafana y Telegram. Al probar el agua, mantén secos los conectores y el resto del circuito.

## 7. Posibles ampliaciones

- Añadir más sensores y configurar modos según la ocupación de la vivienda.
- Mejorar la detección de agua para evitar avisos repetidos cerca del umbral.
- Detectar cuándo el ESP32 deja de enviar datos: ahora el sistema conserva las últimas mediciones y el bot no comprueba su antigüedad.

StayGuard es un prototipo académico, no un sistema de seguridad certificado. Si quieres más detalle, la memoria completa está en [Memoria_StayGuard.pdf](Memoria_StayGuard.pdf).