# Guía de instalación, configuración y uso

Esta guía cubre la puesta en marcha completa de `ct-autoapply` y su operación diaria.
Para una descripción breve del proyecto, ver el `README.md`.

`ct-autoapply` automatiza el recorrido de postulaciones en Computrabajo Argentina
usando un Chromium real, controlado con Playwright. El programa nunca inicia sesión
ni resuelve captchas: trabaja sobre una sesión que ya existe en el navegador.

---

## 1. Alcance y advertencias

- **Uso personal.** El programa se ejecuta en tu máquina y actúa sobre tu propia
  cuenta de Computrabajo.
- **Envía postulaciones reales.** Una vez enviada, una postulación llega a la
  empresa y no se puede deshacer desde el programa. Por eso el modo real exige
  dos confirmaciones explícitas por oferta (`APROBAR` y `ENVIAR`).
- **La simulación es el valor por defecto.** Sin `--real`, el programa lee las
  ofertas y muestra los resúmenes, pero no hace clic en "Postularme".
- **Revisá los términos de uso del sitio.** La automatización puede estar
  restringida. Un bloqueo de cuenta es responsabilidad de quien usa la
  herramienta.
- **Ritmo bajo.** El tope por defecto es de 3 postulaciones por día y hay pausas
  aleatorias entre acciones. No está pensado para postular en masa.

---

## 2. Requisitos

| Componente | Versión / detalle |
|---|---|
| Sistema operativo | Linux (probado en Arch Linux) o Windows 10/11 |
| Python | 3.11 o superior |
| Chromium | Instalado en el sistema, con perfil propio para automatización |
| Playwright | Se instala con el proyecto; descarga su propio Chromium para pruebas |
| Ollama (opcional) | Para cartas, respuestas filtro y tests con modelo local |
| Modelo local (opcional) | `qwen3.5:9b` (unos 6.5 GB en disco) |

Si no usás el modelo local, las cartas usan la plantilla y las preguntas filtro
se responden con la sugerencia del sitio o en la terminal. El comando `test`
requiere el modelo local.

---

## 3. Instalación

Todos los comandos se ejecutan desde la raíz del proyecto (`ct-autoapply/`).

### 3.1 Entorno virtual y dependencias

```bash
cd ct-autoapply
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/playwright install chromium
```

En Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

En Windows usá `.\.venv\Scripts\python.exe` donde el resto de la guía dice
`.venv/bin/python`. El hook `.githooks/pre-commit` detecta ambas rutas.

El último comando descarga el Chromium que Playwright usa en las pruebas con HTML
guardado. No es el mismo navegador que se controla por CDP.

### 3.2 Hook de pruebas (recomendado)

El repositorio incluye un hook que corre la suite completa antes de cada commit y
cancela el commit si algo falla:

```bash
git config core.hooksPath .githooks
```

Para saltearlo en un caso puntual: `git commit --no-verify`.

### 3.3 Verificación de la instalación

```bash
.venv/bin/python -m pytest -q
```

Debe terminar con todas las pruebas en verde. Las pruebas no tocan el sitio real:
leen HTML guardado y usan archivos temporales.

---

## 4. Configurar el navegador y la sesión

El programa se conecta a un Chromium ya abierto mediante el protocolo de
depuración remota (CDP), en `http://localhost:9222`. Ese Chromium debe tener:

1. Un **perfil dedicado** (no el perfil personal).
2. La **sesión de Computrabajo iniciada**.
3. La pestaña del listado de ofertas abierta (cualquier búsqueda en
   `ar.computrabajo.com` sirve como punto de partida).

Comando de ejemplo:

```bash
chromium \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/.config/ct-autoapply-profile"
```

La primera vez, iniciá sesión a mano en esa ventana y dejá la pestaña del listado
abierta. En arranques siguientes, el perfil conserva la sesión. Si la sesión
caduca, el programa se detiene con un mensaje; hay que volver a iniciar sesión en
la misma ventana.

Notas:

- No cierres ese Chromium mientras el programa trabaja.
- El programa nunca llama a `browser.close()`: solo se desconecta del navegador.
- Si ves `ECONNREFUSED 127.0.0.1:9222`, el Chromium con depuración no está
  corriendo o se cerró.

---

## 5. Configuración del programa

La configuración vive en `src/ct_autoapply/config.py` (clase `Config`). Los
valores se pueden ajustar ahí; la CLI sobrescribe dos de ellos.

| Campo | Valor por defecto | Qué controla |
|---|---|---|
| `palabras_clave` | soporte, mesa de ayuda, help desk, service desk, desarrollador, software, backend, frontend | Términos sugeridos para `pendientes` y `ejecutar` |
| `palabras_soporte` | soporte, mesa de ayuda, help desk, service desk | Clasificación de la oferta como perfil de soporte |
| `palabras_desarrollo` | desarrollador, software, backend, frontend | Clasificación como perfil de desarrollo |
| `ubicacion` | `Córdoba` | Ciudad usada para armar la URL de búsqueda |
| `max_postulaciones` | `3` | Tope de postulaciones por día (se puede cambiar con `--max N`) |
| `modo_simulacion` | `True` | Si es `True`, no se hace ningún clic de postulación (la CLI lo controla con `--real`) |
| `retardo_accion` | `(0.8, 2.5)` s | Rango de pausas aleatorias entre acciones |
| `retardo_tecla` | `(0.04, 0.14)` s | Rango de retardo por carácter al escribir |
| `retencion_capturas_dias` | `7` | Retención prevista de capturas |
| `cdp_url` | `http://localhost:9222` | Endpoint de depuración de Chromium |
| `ruta_respuestas` | `data/respuestas.md` | Respuestas curadas y plantilla de carta |
| `ruta_perfil` | `data/perfil.md` | Hechos consolidados para redactar cartas |
| `ollama_url` | `http://127.0.0.1:11434` | API del modelo local |
| `modelo_local` | `qwen3.5:9b` | Modelo usado para proponer cartas y respuestas de tests |
| `usar_modelo_respuestas` | `True` | Propone respuestas para preguntas filtro con el modelo local y pule lo escrito con `ESCRIBIR` |
| `asr_ejecutable` | `D:\WindowsPrograms\subtitle-app-win\src\SubtitleApp.Cli\bin\Debug\net10.0\SubtitleApp.Cli.exe` | Transcriptor local para el audio de los tests (se puede cambiar con `--asr`) |
| `asr_directorio` | vacío | Directorio de trabajo del transcriptor (se puede cambiar con `--asr-dir`) |
| `asr_tiempo_limite` | `180` | Segundos máximos por transcripción |
| `dir_capturas` | `data/capturas` | Carpeta prevista para capturas |
| `ruta_registro` | `data/registro.sqlite` | Base local con el estado de cada oferta |

La búsqueda se hace por URL con el formato
`https://ar.computrabajo.com/trabajo-de-<término>-en-<ubicación>`, por ejemplo
`trabajo-de-mesa-de-ayuda-en-cordoba`. El término se normaliza (sin tildes,
minúsculas y guiones).

---

## 6. Archivos de datos personales

Hay dos archivos que describen tu perfil y que **no se versionan** (están en
`.gitignore`):

- `data/respuestas.md`: respuestas cortas para preguntas filtro y plantilla de
  carta.
- `data/perfil.md`: hechos consolidados de tu trayectoria, con identificadores,
  usados para redactar cartas.

Junto con `data/registro.sqlite` y `data/capturas/`, contienen datos personales.
No los publiques, no los subas a un remoto y no los compartas con terceros.

### 6.1 `data/respuestas.md`

Se crea copiando la plantilla:

```bash
cp data/respuestas.example.md data/respuestas.md
```

Formato general:

```markdown
## Perfil
- Nombre: Nombre Apellido
- Ubicación: Ciudad, Provincia

## Preguntas filtro

### Título de la pregunta
- alias: palabra1, palabra2, frase clave
- tipo: si_no
- respuesta: Sí
- revisar_cada_vez: no
- nota: contexto o fecha de confirmación
```

Reglas:

- **Solo la sección `## Preguntas filtro` se usa para responder.** Las demás
  secciones son contexto para la carta o información de perfil.
- `tipo` puede ser `si_no` o `texto`. En `si_no`, la respuesta tiene que
  coincidir con una de las opciones visibles ("Sí"/"Si", "No").
- `alias` son palabras o frases que se buscan dentro del texto de la pregunta.
  Se comparan sin tildes y como palabra completa. Cuanto más específicos, menos
  falsos positivos. Las palabras genéricas (`analista`, `experiencia`, `mesa`,
  `nivel`, `soporte`, `usuario`, entre otras) no alcanzan por sí solas: se
  ignoran si son la única coincidencia. Las frases de varias palabras pesan más
  que una palabra suelta.
- Si dos entradas empatan en alias, la pregunta se considera **ambigua** y se
  pregunta en la terminal.
- `revisar_cada_vez: si` obliga a preguntar siempre (útil para zona,
  remuneración o cualquier dato que pueda cambiar). En esas preguntas también se
  muestra la propuesta del modelo local.
- Los datos que cambian seguido se pueden dejar con `revisar_cada_vez: si` y
  responder en el momento.

La sección `## Carta` contiene los párrafos de la carta plantilla. `{puesto}` se
reemplaza por el nombre corto de la oferta (por ejemplo, "Mesa de Ayuda Service
Desk IT SSR"). Si el modelo local no está disponible o su propuesta es rechazada,
se usa esta plantilla.

La sección `## Currículums` define qué archivo corresponde según el título de la
oferta:

```markdown
## Currículums

### Español / soporte
- archivo: Curriculum_Soporte.pdf
- ruta: /ruta/al/archivo.pdf
- alias: soporte, mesa de ayuda, help desk, service desk

### Inglés / desarrollo
- archivo: Resume_EN.pdf
- ruta: /ruta/al/archivo.pdf
- alias: desarrollo, developer, frontend, backend, software
```

Cada entrada tiene un `archivo` (el nombre que muestra el sitio), una `ruta`
opcional y los `alias` que se buscan en el título. Si el título coincide con dos
reglas por igual, no se aplica ninguna y el programa solo avisa.

Las entradas de `## Experiencia destacada` no se usan para emparejar preguntas:
quedan como contexto adicional para el modelo cuando redacta cartas.

### 6.2 `data/perfil.md`

Es la fuente única de hechos para redactar cartas. Se crea copiando la
plantilla:

```bash
cp data/perfil.example.md data/perfil.md
```

Cada hecho tiene un identificador estable que el modelo debe citar:

```markdown
## Común

### Experiencia
- **EXP-01** Voluntario en taller de reparación, desde noviembre 2025...
- **EXP-02** Freelancer en desarrollo y soporte técnico, desde marzo 2022...

## Perfil soporte
- **SOP-01** Diagnóstico y reparación de hardware...

## Perfil desarrollo
- **DEV-01** Desarrollo full stack con Java y React...

## Reglas para redactar
- No mencionar empresas, títulos ni fechas que no figuren arriba.
```

Reglas:

- Los hechos de `## Común` aplican a cualquier rol.
- Los hechos de `## Perfil soporte` solo se usan en ofertas clasificadas como
  soporte; los de `## Perfil desarrollo`, en ofertas de desarrollo.
- El identificador va en negrita al inicio de la línea, con el formato
  `- **ID** texto`.
- La sección `## Reglas para redactar` se envía al modelo como instrucciones.
- Si dos fuentes se contradicen, el archivo debe resolverlo explícitamente. Por
  ejemplo, una localidad única y una fecha única, aunque los CV originales digan
  otra cosa.
- La primera versión se arma a partir de los CV y se revisa a mano. Un CV es una
  fuente, no la verdad: si corregís una fecha, dejala asentada en el archivo.
- Si el archivo no existe o no se puede leer, el programa usa la carta plantilla
  sin interrumpir la postulación.

---

## 7. Modelo local (Ollama), opcional

El modelo local propone cartas adaptadas a la descripción de la oferta y
respuestas para las preguntas filtro que requieren intervención (sin entrada en
`respuestas.md`, ambiguas o marcadas con `revisar_cada_vez: si`), citando hechos
de `perfil.md`. Las respuestas se redactan como el candidato, en primera
persona; en preguntas abiertas (habilidades, motivaciones, experiencia) usa
hechos concretos del perfil en lugar de una presentación genérica. El programa
valida las propuestas antes de mostrarlas. Si no está disponible, usa la
plantilla de carta y pide las respuestas en la terminal.

### 7.1 Instalación y servicio

En Linux, Ollama se instala aparte y corre como servicio de systemd:

```bash
systemctl status ollama
```

El servicio corre con el usuario `ollama`. Para cambiar la carpeta de modelos se
usa un override:

```bash
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo tee /etc/systemd/system/ollama.service.d/override.conf <<'EOF'
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
Environment="OLLAMA_MODELS=/ruta/a/Models"
EOF
sudo systemctl daemon-reload
sudo systemctl restart ollama
```

Recomendación de seguridad: dejar `OLLAMA_HOST=127.0.0.1:11434`. Con
`0.0.0.0`, la API queda expuesta en la red local sin autenticación.

En Windows, el binario portable se descomprime en
`D:\WindowsPrograms\Ollama` (`ollama.exe` + `lib\`) y se apuntan los modelos a
la carpeta existente `D:\Models`:

```powershell
[Environment]::SetEnvironmentVariable("OLLAMA_MODELS", "D:\Models", "User")
$env:OLLAMA_MODELS = "D:\Models"
Start-Process "D:\WindowsPrograms\Ollama\ollama.exe" -ArgumentList "serve" -WindowStyle Hidden
ollama list
```

La variable de usuario queda persistente; para probar el servidor en la sesión
actual hay que definir también `$env:OLLAMA_MODELS` antes de lanzarlo.

### 7.2 Descargar el modelo

```bash
ollama pull qwen3.5:9b
ollama list
```

### 7.3 Verificar que responde

```bash
curl -s http://127.0.0.1:11434/api/generate \
  -d '{"model":"qwen3.5:9b","prompt":"Responde solo con Sí o No: ¿Sabés usar Linux?","stream":false,"think":false,"options":{"temperature":0,"num_predict":50}}'
```

Detalles importantes:

- **`"think": false` es obligatorio** con este modelo. Si no, el razonamiento
  interno consume los tokens y la respuesta sale vacía.
- La primera llamada puede tardar uno o dos minutos porque el modelo se carga en
  memoria. Las siguientes responden en décimas de segundo.
- Si `ollama list` muestra el modelo pero la carpeta está vacía, revisá
  `OLLAMA_MODELS` y reiniciá el servicio.

### 7.4 Volumen NTFS compartido con Windows

Si la carpeta de modelos está en un volumen NTFS que Windows dejó hibernado o con
inicio rápido activo, Linux lo monta en **solo lectura** y Ollama no puede
escribir. Síntomas: `ollama pull` falla o el modelo no se guarda.

Solución:

1. En Windows, desactivar el inicio rápido (Panel de control → Opciones de
   energía → Elegir el comportamiento de los botones de apagado).
2. Apagar Windows por completo con `shutdown /s /t 0`.
3. Volver a montar el volumen en Linux. Debe aparecer como `rw`:

```bash
findmnt -no OPTIONS /ruta/del/volumen
```

No fuerces el montaje en lectura-escritura si el sistema lo rechaza: puede dañar
los datos de Windows.

---

## 8. Uso

Todos los comandos se ejecutan desde la raíz del proyecto, con el Chromium de
depuración abierto y la sesión iniciada.

### 8.1 Comandos disponibles

```bash
# Solo lectura: lista ofertas pendientes por palabra clave
.venv/bin/python -m ct_autoapply pendientes "mesa de ayuda"

# Postula a una oferta puntual por su ID (oi)
.venv/bin/python -m ct_autoapply postular <oi>

# Recorre todas las ofertas pendientes de uno o más términos
.venv/bin/python -m ct_autoapply ejecutar "desarrollador" "mesa de ayuda"

# Resuelve el test de Computrabajo abierto en Chromium
.venv/bin/python -m ct_autoapply test
```

Flags comunes:

| Flag | Efecto |
|---|---|
| `--real` | Desactiva la simulación y permite clics reales. Sin este flag no se envía nada. |
| `--max N` | Tope de postulaciones por día para esta corrida. |

Flags de `test`:

| Flag | Efecto |
|---|---|
| `--real` | Sale de la simulación: pide `EMPEZAR` o `RESOLVER` y después marca respuestas y avanza solo. |
| `--asr RUTA` | Ejecutable del transcriptor local para las secciones de audio. |
| `--asr-dir RUTA` | Directorio de trabajo del transcriptor. |

Ejemplos:

```bash
# Simulación: muestra todo, no envía
.venv/bin/python -m ct_autoapply ejecutar "mesa de ayuda"

# Prueba real controlada: una sola postulación como máximo
.venv/bin/python -m ct_autoapply ejecutar --real --max 1 "mesa de ayuda"

# Cambiar el tope diario a 5
.venv/bin/python -m ct_autoapply ejecutar --real --max 5 "backend"
```

Al empezar, la CLI informa el modo:

- `Modo simulación: no se envía nada. Usa --real para postular de verdad.`
- `⚠ Modo REAL activo: tope de N por día, confirmación antes de cada envío.`

### 8.2 Flujo interactivo por oferta

El programa recorre todas las páginas del listado (`?p=1`, `?p=2`, ...) hasta
que no hay más páginas, se agota el cupo diario o elegís `SALIR`. Para cada
oferta pendiente hace lo siguiente:

1. **Revisión del detalle.** Abre la oferta, verifica que el panel corresponda al
   `oi`, lee la descripción y muestra la carta previa con su origen:
   - `modelo qwen3.5:9b, validado` si el modelo propuso y el validador aceptó;
   - `plantilla (...)` con el motivo si el modelo no está disponible o la
     propuesta fue rechazada.
2. **Aprobación.** Pide:

   ```
   APROBAR para postular, OMITIR para saltar, SALIR para terminar:
   ```

   - `APROBAR` es el único valor que hace clic en "Postularme".
   - `OMITIR` registra la oferta como omitida y sigue con la siguiente.
   - `SALIR` termina la ejecución.
3. **Clic en "Postularme".** El servidor responde con un tipo:
   - `6`: postulación creada.
   - `4`: ya estaba postulada.
   - `5`: hay preguntas filtro (el programa se detiene para responderlas).
   - `1`, `2`, `3`: sin sesión, falta CV o falta validar el correo. El programa
     se detiene con el motivo.
4. **Preguntas filtro.** Si la oferta las tiene, el programa responde una por una:
   - **Con respuesta única en el archivo (`revisar_cada_vez: no`):** la usa
     directamente.
   - **Marcada para revisar, ambigua o sin coincidencia:** muestra la pregunta y
     el motivo, y arma las sugerencias disponibles:
     - **Sugerencia del sitio** ("Respuesta generada con IA"), si existe y tiene
       botón para usarla;
     - **Propuesta del modelo local**, si `usar_modelo_respuestas` está activado:
       se genera para toda pregunta interactiva (incluidas las marcadas con
       `revisar_cada_vez: si`) usando `perfil.md`, `respuestas.md`, el título y
       la descripción de la oferta. Se muestra con los IDs de los hechos citados.
     - Pide `SITIO`, `MODELO`, `ESCRIBIR` o `SALIR`:
       - `SITIO` hace clic en "Usar respuesta" del sitio;
       - `MODELO` escribe la propuesta local;
       - `ESCRIBIR` pide el texto a mano, lo pasa por el modelo local para
         corregir ortografía/redacción sin cambiar su sentido y lo escribe sin
         otra confirmación. Si el modelo falla o devuelve algo inválido, escribe
         la respuesta original;
       - `SALIR` detiene la postulación.
     - El modelo se abstiene si las fuentes no respaldan una respuesta; nunca
       inventa números, IDs ni opciones.
   - Si la pregunta no tiene ninguna entrada en `respuestas.md`, después de
     responder ofrece `GUARDAR` o `NO GUARDAR`. Al guardar:
     - propone alias automáticamente y permite aceptarlos con ENTER o reemplazarlos
       por una lista separada por comas;
     - verifica que los alias no choquen con otras preguntas; si hay conflicto,
       muestra las entradas y pide `CANCELAR GUARDADO` o `FORZAR`;
     - escribe la entrada de forma atómica al final de `## Preguntas filtro`, con
       la fecha y el origen (`sugerencia del sitio`, `propuesta del modelo local
       confirmada por el usuario`, `escrito por el usuario` o `escrito por el
       usuario y corregido por el modelo local`).
5. **Confirmación del envío.** Antes de "Enviar mi CV":

   ```
   Preguntas completas. Escribe ENVIAR para enviar mi CV:
   ```

   - Si el formulario muestra el currículum, se informa el nombre y se compara con
     la regla del archivo (español para soporte, inglés para desarrollo). Si no
     coincide, pide `OTRO` para enviar igual o ENTER para detener.
   - Si el formulario no muestra el currículum (habitual en la pantalla de
     preguntas), se avisa y se verifica después del envío.
   - Solo `ENVIAR` hace clic en "Enviar mi CV".
6. **Verificación.** Consulta la página de postulaciones
   (`candidato.ar.computrabajo.com/candidate/match/`) y busca el `oi`. Si aparece,
   el estado pasa a `confirmada`.
7. **Carta de presentación.** Abre la carta con IA del sitio, muestra tu carta
   previa y la que generó el sitio, y pide:

   ```
   Escribe PREVIA para adjuntar tu carta, SITIO para la de la página, u OMITIR:
   ```

   `PREVIA` adjunta la carta validada localmente; `SITIO`, la de la página;
   `OMITIR` deja la postulación sin carta y no cambia el estado.

Si enviás la postulación o la carta desde el navegador en lugar de la terminal,
el programa detecta el envío manual (respuesta `attachcoverletter` o
verificación en `candidato/match`), registra el estado como `confirmada` o
`carta_adjunta` según corresponda y continúa sin marcar la oferta como error.

Los errores en una oferta no cortan todo el programa con un traceback: la oferta
queda en `revision` con la nota del error y la ejecución se detiene con un mensaje
claro. La próxima corrida la retoma.

### 8.3 Estados del registro

`data/registro.sqlite` guarda una fila por oferta:

| Estado | Significado |
|---|---|
| `pendiente` | Reservado |
| `revision` | Vio la oferta, quedó a medias o falló; se puede retomar |
| `aprobada` | Reservado |
| `enviada` | El servidor confirmó la postulación |
| `carta_adjunta` | Postulación enviada y carta adjunta |
| `confirmada` | Verificada en la página de postulaciones |
| `fallida` | Error del servidor o de sesión |
| `omitida` | No aprobada o ya postulada |

`enviada`, `carta_adjunta` y `confirmada` cuentan como postulada: el programa no
vuelve a postular a esa oferta ni consume cupo dos veces. `revision` y `fallida`
se pueden retomar.

### 8.4 Tope diario

- Por defecto, 3 postulaciones por día.
- Se cuenta por fecha de **envío** y en día local. El reinicio es a medianoche
  local, no a las 21:00.
- La simulación no consume cupo.
- Si el cupo se agota, el programa se detiene antes de la siguiente oferta.

### 8.5 Resolver un test de idioma (`test`)

El comando `test` trabaja sobre la pestaña del test que ya está abierta en
Chromium (`candidato.ar.computrabajo.com/candidate/quiz/...`). No abre el test
por su cuenta ni navega a otra oferta.

```bash
# Simulación: detecta el estado y muestra las respuestas propuestas sin tocar la página
.venv/bin/python -m ct_autoapply test

# Modo real: pide confirmación y resuelve el test página por página
.venv/bin/python -m ct_autoapply test --real
```

Flujo:

1. **Detección.** Reconoce tres pantallas: inicio (`¡Empezar ahora!`), test en
   curso (`#LevelForm`) y test finalizado (`¡Felicidades!` / `Has completado`).
2. **Inicio.** En modo real muestra que el tiempo empieza a correr y que la
   prueba no se puede repetir hasta el próximo mes; solo con `EMPEZAR` hace clic
   en "¡Empezar ahora!".
3. **Test en curso.** Antes de la primera página pide `RESOLVER` (una sola vez).
   Después, por cada página:
   - extrae título, texto de lectura, preguntas, opciones y audio;
   - si hay audio, lo descarga, lo decodifica a WAV 16 kHz mono usando el
     `OfflineAudioContext` del navegador y lo transcribe con el transcriptor
     local (`asr_ejecutable`, por defecto el CLI de `subtitle-app-win`);
   - arma un prompt con el contexto (y la transcripción) y pide al modelo local
     un JSON con las opciones elegidas para cada pregunta; si la primera
     respuesta no es válida, reintenta una vez;
   - valida que estén todas las preguntas, marca las respuestas en la página,
     verifica que no falte ninguna y hace clic en "Siguiente".
4. **Final.** Cuando aparece la pantalla de resultado, imprime el nivel
   informado por el sitio (`Nivel: Alto`, `Nivel: Elevado`, etc.) y termina.

Seguridad:

- Sin `--real` no se hace ningún clic: ni empezar, ni marcar, ni avanzar.
- Si el modelo no está disponible o no devuelve respuestas válidas para todas
  las preguntas, el programa se detiene antes de marcar la página.
- Las preguntas abiertas (textarea) se responden con el texto breve que
  propone el modelo; las de opción múltiple (checkbox) aceptan varias opciones.
- El audio se convierte en el navegador, así que no hace falta `ffmpeg`; el
  transcriptor solo necesita recibir un WAV (el CLI incluido usa
  `asr transcribe --wav <archivo> --json`).

Ejemplo con otro transcriptor:

```bash
.venv/bin/python -m ct_autoapply test --real \
  --asr "D:\WindowsPrograms\subtitle-app-win\src\SubtitleApp.Cli\bin\Debug\net10.0\SubtitleApp.Cli.exe" \
  --asr-dir "D:\WindowsPrograms\subtitle-app-win"
```

---

## 9. Cómo se arma la carta

1. Se clasifica la oferta por título y descripción con `palabras_soporte` y
   `palabras_desarrollo`. Si cae en ambos grupos o en ninguno, el rol queda sin
   clasificar.
2. **Siempre que el modelo esté disponible** se le pide que redacte la carta
   adaptada a la oferta, incluso si el rol es ambiguo o el puesto no es de
   soporte/desarrollo (por ejemplo ventas o atención al público). En ese caso se
   usan todos los hechos del perfil y se destacan habilidades transferibles.
3. El modelo recibe:
   - la descripción y el título de la oferta;
   - la **carta plantilla** de `## Carta` como base a adaptar (no copiar literal);
   - los hechos del perfil (Común + el rol, o todos si el rol no está clasificado);
   - las reglas de redacción;
   - `respuestas.md`.
4. El modelo debe devolver solo un JSON:

   ```json
   {"carta": "...", "ids": ["EXP-01", "SOP-01"]}
   ```

   El prompt exige citar en `ids` solo códigos de hechos (`EXP-01`, `DEV-02`,
   etc.), nunca nombres de archivo, y terminar con la firma.

5. El **validador** revisa la propuesta y la rechaza si:
   - cita identificadores inexistentes o de otro rol (cuando el rol está clasificado);
   - incluye cifras, fechas, empresas o títulos que no estén en las fuentes;
   - incluye un horario que no coincide con la oferta;
   - usa frases prohibidas ("Desarrollador web", "no cuento con formación
     específica", etc.);
   - menciona nombres propios no respaldados;
   - no termina con la firma de Javier Benitez;
   - no cita ningún hecho;
   - queda fuera del largo permitido (500 a 2200 caracteres).

6. Si el validador acepta, se usa la propuesta. Si rechaza, se usa la plantilla y
   se muestra el motivo. Esto evita enviar textos con datos inventados.

La plantilla se define en `## Carta` de `respuestas.md` y siempre está disponible.

---

## 10. Pruebas y mantenimiento

### 10.1 Correr las pruebas

```bash
.venv/bin/python -m pytest -q
```

La suite cubre el parseo de perfiles, la decisión de respuestas, las reglas de
envío, el registro, la verificación de postulaciones, el cliente del modelo
(simulado, sin red real), el validador y la escritura de `respuestas.md`.

### 10.2 Cuando el sitio cambia

Todos los selectores de la página están en `src/ct_autoapply/selectores.py`. Si
el sitio cambia el HTML, es el único archivo de selectores que hay que ajustar.
Los HTML guardados en `tests/fixtures/` sirven como referencia y como base de las
pruebas de selectores.

Síntomas típicos de un cambio en el sitio:

| Síntoma | Causa probable | Qué revisar |
|---|---|---|
| "No aparecen más preguntas ni el botón Enviar mi CV" | La pregunta activa no se detecta | `JS_PREGUNTAS` en `selectores.py` |
| "El botón Enviar mi CV no está visible: quedan preguntas sin responder" | El botón cambió de selector o hay una pregunta pendiente | `boton_enviar_cv` |
| `DetalleNoCarga` | El panel de la oferta no corresponde al `oi` | `boton_postularme` y `detalle_oferta` |
| No encuentra la sugerencia del sitio | Cambió el contenedor o el botón | `contenedor_sugerencia`, `boton_usar_sugerencia` |
| "No hay una pestaña del test de Computrabajo abierta" | La pestaña no está en `/candidate/quiz/` | `es_pestana_test` en `navegador.py` |
| "No se reconoció la pantalla del test" o no lee preguntas | Cambió el HTML del quiz | `JS_LEER_TEST`, `JS_TEST_ESTADO` y `JS_TEST_FALTANTES` |

Después de ajustar un selector, agregá o actualizá un fixture y una prueba.

### 10.3 Estructura del proyecto

```
ct-autoapply/
├── data/
│   ├── respuestas.md           # respuestas curadas y plantilla (no versionado)
│   ├── respuestas.example.md   # plantilla de ejemplo
│   ├── perfil.md               # hechos consolidados (no versionado)
│   └── registro.sqlite         # estado de ofertas (no versionado)
├── src/ct_autoapply/
│   ├── __main__.py             # CLI
│   ├── config.py               # configuración
│   ├── navegador.py            # conexión CDP y verificación de sesión
│   ├── listado.py              # búsqueda y lectura de tarjetas
│   ├── detalle.py              # apertura y lectura del detalle
│   ├── selectores.py           # único lugar con selectores de la página
│   ├── kq.py                   # preguntas filtro y sugerencias
│   ├── humano.py               # pausas y escritura carácter por carácter
│   ├── flujo.py                # un paso de postulación (Postularme)
│   ├── orquestador.py          # recorrido completo por oferta
│   ├── envio.py                # reglas de envío y tope
│   ├── registro.py             # SQLite de estados
│   ├── verificacion.py         # verificación en /candidate/match/
│   ├── perfil.py               # lectura de respuestas.md
│   ├── plan.py                 # planificación de respuestas
│   ├── escritura.py            # guardado de respuestas nuevas
│   ├── modelo.py               # cliente Ollama y prompt de carta
│   ├── evaluaciones.py         # resolución automática de tests de idioma
│   └── validador.py            # validación de cartas contra perfil.md
└── tests/                      # pruebas y fixtures
```

El proceso detallado para agregar una opción de limpieza del perfil publicado en
Computrabajo (`limpiar-perfil`) está en
[`docs/LIMPIEZA_PERFIL.md`](LIMPIEZA_PERFIL.md): formularios y endpoints del CV,
límites de campos, trampas de la UI, diseño propuesto del comando, reglas de
seguridad y tests.

---

## 11. Resolución de problemas

| Problema | Causa | Solución |
|---|---|---|
| `ECONNREFUSED 127.0.0.1:9222` | Chromium sin depuración o cerrado | Volver a abrirlo con `--remote-debugging-port=9222` |
| `SesionCaducada` | La sesión de Computrabajo expiró | Iniciar sesión en la ventana del perfil |
| `No hay una pestaña del listado abierta` | La pestaña actual no es del listado | Abrir `ar.computrabajo.com` en una pestaña del mismo Chromium |
| Faltan preguntas o el botón de envío | Selector desactualizado | Ajustar `selectores.py` y actualizar fixtures |
| El modelo responde vacío | Falta `think: false` | Usar el cliente del proyecto o agregar `"think": false` a la petición |
| `error en 'X': ...` y la oferta queda en `revision` | Error de página o de red | Revisar la nota en `data/registro.sqlite` y volver a ejecutar |
| La postulación no aparece como `confirmada` | El sitio puede tardar en reflejarla | Verificar a mano en "Mis postulaciones"; el registro guarda el `oi` |
| `ollama pull` falla | Volumen NTFS en solo lectura | Apagar Windows por completo y remontar en `rw` |

Para inspeccionar el registro:

```bash
sqlite3 data/registro.sqlite \
  "select oi, substr(titulo,1,50), estado, nota from postulaciones order by actualizado desc limit 10;"
```

---

## 12. Privacidad y datos

- `data/respuestas.md`, `data/perfil.md`, `data/registro.sqlite` y
  `data/capturas/` contienen datos personales y no se versionan.
- El modelo local recibe tu perfil y la descripción de la oferta. Si corre en tu
  máquina, esos datos no salen de ella. No configures el modelo con un proveedor
  externo sin revisar antes qué datos se envían.
- El programa no guarda tu contraseña: la sesión vive en el perfil de Chromium.
- No publiques capturas de la terminal: pueden contener tu zona, remuneración o
  respuestas del formulario.
- Si mostrás este proyecto a alguien, hacelo con un `data/` vacío o con los
  archivos de ejemplo.

---

## 13. Uso responsable

- Empezá siempre en simulación: `pendientes` y `ejecutar` sin `--real`.
- Hacé la primera prueba real con `--max 1`.
- Revisá cada oferta antes de `APROBAR`.
- No aumentes el tope ni bajes las pausas de forma agresiva.
- Si el sitio muestra captchas o bloqueos, detené el uso y revisá la situación
  con la cuenta. El programa no intenta resolverlos.
