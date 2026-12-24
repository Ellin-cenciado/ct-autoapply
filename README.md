# ct-autoapply

Automatización de postulaciones en Computrabajo Argentina con Playwright, modelo
local (Ollama) y transcripción local para tests de idioma.

El programa trabaja sobre un navegador Chromium ya abierto con depuración remota
y una sesión iniciada en Computrabajo. Nunca inicia sesión ni resuelve captchas.

## Características

- Recorre todas las páginas del listado para cada término de búsqueda.
- Revisa cada oferta y pide confirmación antes de postularse (`APROBAR`) y antes
  de enviar el currículum (`ENVIAR`).
- Redacta la carta de presentación con el modelo local a partir de la plantilla,
  el perfil del candidato y la descripción de la oferta.
- Responde preguntas filtro con `respuestas.md`, la sugerencia del sitio y/o una
  propuesta del modelo local basada en el perfil; permite escribir una respuesta
  propia y la pasa por el modelo para corregir redacción.
- Ejecuta tests de idioma (reading, listening, gramática, vocabulario) con el
  modelo local y transcribe el audio con un transcriptor local.
- Registra el estado de cada oferta en SQLite, con tope diario configurable.
- Detecta envíos o adjuntos de carta hechos manualmente desde el navegador y los
  registra sin romper el flujo.

## Requisitos

| Componente | Detalle |
|---|---|
| Python | 3.11 o superior |
| Playwright | Se instala con el proyecto |
| Navegador | Chromium, Chrome o Edge con `--remote-debugging-port=9222` y sesión iniciada en Computrabajo |
| Ollama (recomendado) | Para cartas, propuestas de respuestas y tests; modelo `qwen3.5:9b` |
| Transcriptor local (opcional) | Para las secciones de audio de los tests; por defecto se usa el CLI de `subtitle-app-win` configurado en `config.py` |

Sin Ollama, las cartas usan la plantilla y las preguntas filtro se responden con
la sugerencia del sitio o manualmente. El comando `test` necesita el modelo local.

## Puesta en marcha (setup)

### 1. Clonar e instalar dependencias

Linux/macOS:

```bash
git clone git@github.com:Ellin-cenciado/ct-autoapply.git
cd ct-autoapply
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/playwright install chromium
```

Windows (PowerShell):

```powershell
git clone git@github.com:Ellin-cenciado/ct-autoapply.git
cd ct-autoapply
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

En Windows, usá `.\.venv\Scripts\python.exe` en lugar de `.venv/bin/python` en
todos los comandos de este README. El `playwright install chromium` descarga el
Chromium que usan las pruebas con HTML guardado; no es el navegador que se
controla por CDP.

### 2. Abrir el navegador con depuración remota

Linux (Chromium):

```bash
chromium --remote-debugging-port=9222 --user-data-dir="$HOME/.config/ct-autoapply-profile"
```

Windows (Edge o Chrome):

```powershell
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" `
  --remote-debugging-port=9222 --user-data-dir="$HOME\ct-autoapply-profile"
```

En Windows también podés usar Chrome:

```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-port=9222 --user-data-dir="$HOME\ct-autoapply-profile"
```

Ingresá a Computrabajo en ese navegador y dejalo abierto. Para `pendientes` y
`ejecutar` tiene que haber una pestaña del listado de `ar.computrabajo.com`; para
`test`, la pestaña del test en `candidato.ar.computrabajo.com/candidate/quiz/...`.

### 3. Crear los archivos de datos personales

Los datos personales no se versionan. Copiá las plantillas y completalas:

Linux/macOS:

```bash
cp data/respuestas.example.md data/respuestas.md
cp data/perfil.example.md data/perfil.md
```

Windows:

```powershell
Copy-Item data\respuestas.example.md data\respuestas.md
Copy-Item data\perfil.example.md data\perfil.md
```

- `data/respuestas.md`: respuestas filtro curadas, alias, currículums y párrafos
  de la carta plantilla.
- `data/perfil.md`: hechos consolidados con identificadores (`EXP-01`, `SOP-01`,
  `DEV-01`, etc.) que el modelo debe citar.

### 4. Activar el hook de pruebas

```bash
git config core.hooksPath .githooks
```

El hook `.githooks/pre-commit` corre las pruebas antes de cada commit y lo
cancela si fallan. Para saltearlo en un caso puntual: `git commit --no-verify`.

### 5. Instalar y levantar Ollama (recomendado)

El modelo usado por defecto es `qwen3.5:9b`. En `config.py` se configura
`ollama_url` (`http://127.0.0.1:11434`) y `modelo_local`.

Linux:

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen3.5:9b
ollama list
```

Windows (instalación portable):

```powershell
# Descomprimir el release portable de Ollama en D:\WindowsPrograms\Ollama
# (ollama.exe + lib\), por ejemplo desde:
# https://github.com/ollama/ollama/releases/latest

[Environment]::SetEnvironmentVariable("OLLAMA_MODELS", "D:\Models", "User")
$env:OLLAMA_MODELS = "D:\Models"
Start-Process "D:\WindowsPrograms\Ollama\ollama.exe" -ArgumentList "serve" -WindowStyle Hidden
ollama list
```

Si el modelo no aparece en `ollama list`, descargarlo con `ollama pull qwen3.5:9b`.
Verificar que responde:

```bash
curl -s http://127.0.0.1:11434/api/generate \
  -d '{"model":"qwen3.5:9b","prompt":"Responde solo con Sí o No: ¿Sabés usar Linux?","stream":false,"think":false,"options":{"temperature":0,"num_predict":50}}'
```

El cliente agrega `"think": false` y `num_ctx: 16384` automáticamente. La primera
llamada puede tardar porque carga el modelo en memoria/VRAM.

### 6. Transcriptor local para tests con audio (opcional)

El comando `test` descarga el audio, lo decodifica a WAV 16 kHz mono con el
navegador y lo transcribe con el ejecutable configurado en `asr_ejecutable`
(por defecto el CLI de `subtitle-app-win` en Windows). Se puede cambiar por
corrida:

```bash
.venv/bin/python -m ct_autoapply test --asr "RUTA/SubtitleApp.Cli.exe" --asr-dir "RUTA/subtitle-app-win"
```

El transcriptor debe aceptar `asr transcribe --wav <archivo> --json` e imprimir
un JSON con la clave `transcript`. No hace falta `ffmpeg`.

### 7. Verificar la instalación

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m ct_autoapply pendientes "mesa de ayuda"
```

En Windows:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ct_autoapply pendientes "mesa de ayuda"
```

## Comandos

```bash
# Solo lectura: lista ofertas pendientes por palabra clave (recorre todas las páginas)
.venv/bin/python -m ct_autoapply pendientes "mesa de ayuda"

# Revisa una oferta puntual por su ID (oi)
.venv/bin/python -m ct_autoapply postular <oi>

# Simulación (por defecto): muestra resumen y carta, sin clics de postulación
.venv/bin/python -m ct_autoapply ejecutar "desarrollador" "mesa de ayuda"

# Modo real: pide APROBAR por oferta y ENVIAR antes de "Enviar mi CV"
.venv/bin/python -m ct_autoapply ejecutar --real "mesa de ayuda"

# Cambiar el tope diario solo para esta corrida
.venv/bin/python -m ct_autoapply ejecutar --real --max 15 "IT"

# Test de idioma abierto en Chromium: simulación (propone respuestas, no toca la página)
.venv/bin/python -m ct_autoapply test

# Resolver el test de verdad: pide EMPEZAR (inicio) o RESOLVER (en curso)
.venv/bin/python -m ct_autoapply test --real

# Indicar otro transcriptor local para las secciones de audio
.venv/bin/python -m ct_autoapply test --asr "D:\ruta\al\SubtitleApp.Cli.exe" --asr-dir "D:\ruta\al\proyecto"
```

Flags:

| Flag | Comandos | Efecto |
|---|---|---|
| `--real` | `postular`, `ejecutar`, `test` | Sale de simulación y permite clics/envíos reales con confirmaciones |
| `--max N` | `pendientes`, `postular`, `ejecutar` | Tope de postulaciones por día para esta corrida (por defecto 3) |
| `--asr RUTA` | `test` | Ejecutable del transcriptor local |
| `--asr-dir RUTA` | `test` | Directorio de trabajo del transcriptor |

`ejecutar` recorre todas las páginas del listado (`?p=1`, `?p=2`, ...) hasta que
no hay más páginas, se agota el cupo diario o elegís `SALIR`.

## Reglas de seguridad

- La simulación es el valor por defecto. El modo real solo se activa con `--real`.
- `APROBAR` es el único valor que hace clic en "Postularme".
- `ENVIAR` es el único valor que hace clic en "Enviar mi CV".
- Antes de `ENVIAR` se muestra el currículum que adjuntará el sitio. Si no
  coincide con la regla del título (español para soporte, inglés para
  desarrollo), el envío se detiene salvo que escribas `OTRO`.
- El registro (`data/registro.sqlite`) evita repetir ofertas y aplica el tope
  diario (`max_postulaciones` en `config.py` o `--max N`, por defecto 3). El
  tope cuenta la fecha en que se envió la postulación y se reinicia a medianoche
  local (las fechas internas se guardan en UTC).
- La simulación no consume ni respeta el tope: no envía nada.
- `test` también es simulación por defecto: no inicia el test, no marca
  respuestas ni avanza de página. En modo real pide `EMPEZAR` en la pantalla de
  inicio o `RESOLVER` en un test en curso.
- Si el modelo no devuelve respuestas válidas para todas las preguntas, el
  programa se detiene antes de marcar o avanzar.
- Si enviás la postulación o la carta desde el navegador en lugar de la terminal,
  el programa detecta la respuesta manual, verifica en `candidato/match` y
  registra el estado como completado en lugar de fallar.
- Avisa si ya existe una postulación con el mismo título (posibles duplicados).
- Nunca inicia sesión ni resuelve captchas: si la sesión caduca, se detiene.

## Archivos

- `data/respuestas.md` (no versionado): perfil, respuestas filtro curadas,
  regla de currículum y párrafos de la carta plantilla. Se crea copiando
  `data/respuestas.example.md`. Las entradas con `revisar_cada_vez: si`,
  ambiguas o sin coincidencia se preguntan en la terminal y muestran la
  sugerencia del sitio y/o la propuesta del modelo local.
- `data/perfil.md` (no versionado): hechos consolidados con identificadores para
  redactar cartas y respuestas. Se crea copiando `data/perfil.example.md`.
- `data/registro.sqlite` (no versionado): estado de cada oferta (`revision`,
  `omitida`, `enviada`, `confirmada`, `carta_adjunta`, `fallida`) y fecha de
  envío. `pendientes` muestra `[estado]` junto a las ofertas ya registradas.

## Flujo por oferta

1. Recorre las páginas del listado y abre el detalle de cada oferta pendiente.
2. Muestra descripción, currículum esperado y la carta redactada por el modelo
   local a partir de la plantilla, el perfil y la descripción de la oferta.
3. `APROBAR` / `OMITIR` / `SALIR`.
4. Clic en "Postularme". Si hay preguntas filtro:
   - las que tienen respuesta única en `respuestas.md` (`revisar_cada_vez: no`)
     se responden automáticamente;
   - las demás muestran las sugerencias disponibles y piden
     `SITIO`, `MODELO`, `ESCRIBIR` o `SALIR`;
   - el modelo local responde en primera persona como candidato, con hechos
     concretos del perfil;
   - `ESCRIBIR` pasa tu texto por el modelo local para corregir redacción y lo
     envía sin otra confirmación;
   - si la pregunta no tenía entrada en `respuestas.md`, se ofrece `GUARDAR` o
     `NO GUARDAR` para reutilizarla.
5. `ENVIAR` antes de "Enviar mi CV"; se verifica la postulación en
   `candidato.ar.computrabajo.com/candidate/match/`.
6. Abre la carta con IA y adjunta `PREVIA`, `SITIO` u `OMITIR`. El estado queda
   `carta_adjunta` si se adjunta carta o `confirmada` si se omite.

## Tests de idioma

`python -m ct_autoapply test [--real] [--asr RUTA] [--asr-dir RUTA]` trabaja
sobre la pestaña del test ya abierta en Chromium:

1. Detecta si el test está en la pantalla de inicio, en curso o ya finalizado.
2. En cada página extrae el título, el texto de lectura, las preguntas y sus
   opciones (radio, checkbox o respuesta abierta).
3. Si hay un `<audio>`, lo descarga, lo decodifica a WAV 16 kHz mono con el
   propio navegador y lo transcribe con `asr_ejecutable`.
4. Pide al modelo local las respuestas en JSON y las valida contra las opciones
   reales de la página.
5. En modo real marca las respuestas, verifica que no falte ninguna y hace clic
   en "Siguiente". Al terminar imprime el nivel informado por el sitio.

En simulación se muestra todo lo anterior (incluida la transcripción y las
respuestas propuestas) sin tocar la página.

## Cómo se arma la carta

- Se clasifica la oferta por palabras clave de soporte/desarrollo.
- Siempre que Ollama esté disponible, el modelo redacta la carta adaptada a la
  oferta usando: título y descripción, la carta plantilla de `## Carta` como
  base a adaptar, los hechos de `perfil.md` (Común + rol, o todos si el rol es
  ambiguo), las reglas de redacción y `respuestas.md`.
- El validador revisa que la propuesta cite hechos válidos, no invente cifras,
  nombres, tecnologías ni horarios, use frases permitidas, respete el largo
  (500–2200 caracteres) y termine con la firma `Javier Benitez`. Si falla o el
  modelo no está disponible, se usa la plantilla.

## Pruebas

```bash
.venv/bin/python -m pytest -q
```

La suite incluye pruebas puras y pruebas Playwright con fixtures HTML guardados
en `tests/fixtures/`.

## Repositorio y documentación

El repositorio tiene remoto en GitHub (`origin`,
`git@github.com:Ellin-cenciado/ct-autoapply.git`, privado). Los archivos con
datos personales (`data/respuestas.md`, `data/perfil.md`,
`data/registro.sqlite`), `.venv/`, `chrome/` y las capturas están en
`.gitignore` y no se publican.

Documentación adicional:

- `docs/GUIA.md`: guía detallada de instalación, configuración y uso.
- `docs/LIMPIEZA_PERFIL.md`: referencia de la limpieza manual del perfil de
  Computrabajo y diseño propuesto del comando `limpiar-perfil`.

## Modelo local (Ollama)

- Modelo usado: `qwen3.5:9b` (~6.5 GB en disco).
- En Linux el servicio systemd usa `OLLAMA_MODELS=/mnt/500GB/Models` definido en
  `/etc/systemd/system/ollama.service.d/override.conf`; al cambiar la ruta hay
  que recargar el servicio: `sudo systemctl daemon-reload && sudo systemctl restart ollama`.
- En Windows está instalado en `D:\WindowsPrograms\Ollama\ollama.exe`, con los
  modelos en `D:\Models` (`OLLAMA_MODELS`); se inicia con
  `Start-Process "D:\WindowsPrograms\Ollama\ollama.exe" -ArgumentList "serve" -WindowStyle Hidden`.
- `/mnt/500GB` es un volumen NTFS (`/dev/sdb2`, ntfs-3g en `/etc/fstab`). Si
  Windows quedó hibernado o con inicio rápido, el volumen monta en solo lectura
  y Ollama no puede escribir. Hay que apagar Windows por completo
  (`shutdown /s /t 0`) y desactivar el inicio rápido en las opciones de energía.
- Riesgo: el override fija `OLLAMA_HOST=0.0.0.0:11434`, así que la API queda
  accesible desde la red local sin autenticación. Lo recomendable es
  `OLLAMA_HOST=127.0.0.1:11434`; no se cambió todavía porque falta la aprobación
  del usuario.
