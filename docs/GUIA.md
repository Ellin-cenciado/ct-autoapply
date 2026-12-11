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
| Sistema operativo | Linux (probado en Arch Linux) |
| Python | 3.11 o superior |
| Chromium | Instalado en el sistema, con perfil propio para automatización |
| Playwright | Se instala con el proyecto; descarga su propio Chromium para pruebas |
| Ollama (opcional) | Para cartas generadas por modelo local |
| Modelo local (opcional) | `qwen3.5:9b` (unos 6.5 GB en disco) |

Si no usás el modelo local, todo el flujo sigue funcionando con la carta
plantilla.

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
| `modelo_local` | `qwen3.5:9b` | Modelo usado para proponer cartas |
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
  falsos positivos.
- Si dos entradas empatan en alias, la pregunta se considera **ambigua** y se
  pregunta en la terminal.
- `revisar_cada_vez: si` obliga a preguntar siempre (útil para zona,
  remuneración o cualquier dato que pueda cambiar).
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

Es la fuente única de hechos para redactar cartas. Cada hecho tiene un
identificador estable que el modelo debe citar:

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

El modelo local propone cartas adaptadas a la descripción de la oferta. El
programa lo valida antes de usarlas. Si no está disponible, usa la plantilla.

### 7.1 Instalación y servicio

Ollama se instala aparte y corre como servicio de systemd:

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
```

Flags comunes:

| Flag | Efecto |
|---|---|
| `--real` | Desactiva la simulación y permite clics reales. Sin este flag no se envía nada. |
| `--max N` | Tope de postulaciones por día para esta corrida. |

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

Para cada oferta pendiente, el programa hace lo siguiente:

1. **Revisión del detalle.** Abre la oferta, verifica que el panel corresponda al
   `oi`, lee la descripción y muestra la carta previa con su origen:
   - `modelo qwen3.5:9b, validado` si el modelo propuso y el validador aceptó;
   - `plantilla (...)` con el motivo si el modelo no está disponible, el rol es
     ambiguo o la propuesta fue rechazada.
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
   - **Con respuesta en el archivo:** la usa directamente.
   - **Marcada para revisar o sin coincidencia:** la pregunta en la terminal.
   - **Con sugerencia del sitio ("Respuesta generada con IA"):** muestra la
     sugerencia y pide `USAR`, `ESCRIBIR` o `SALIR`. `USAR` hace clic en "Usar
     respuesta"; `ESCRIBIR` te deja escribir la respuesta.
   - Si la pregunta no tiene ninguna entrada en `respuestas.md`, después de
     responder ofrece `GUARDAR` o `NO GUARDAR`. Al guardar:
     - propone alias automáticamente y permite aceptarlos con ENTER o reemplazarlos
       por una lista separada por comas;
     - verifica que los alias no choquen con otras preguntas; si hay conflicto,
       muestra las entradas y pide `CANCELAR GUARDADO` o `FORZAR`;
     - escribe la entrada de forma atómica al final de `## Preguntas filtro`, con
       la fecha y el origen (`sugerencia del sitio` o `escrito por el usuario`).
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

---

## 9. Cómo se arma la carta

1. Se clasifica la oferta por título y descripción con `palabras_soporte` y
   `palabras_desarrollo`. Si cae en ambos grupos o en ninguno, el rol es ambiguo.
2. **Rol ambiguo:** se usa la plantilla y no se consulta al modelo.
3. **Rol definido:** se envía al modelo local:
   - la descripción y el título de la oferta;
   - los hechos del perfil (Común + el perfil del rol);
   - las reglas de redacción;
   - `respuestas.md`.
4. El modelo debe devolver solo un JSON:

   ```json
   {"carta": "...", "ids": ["EXP-01", "SOP-01"]}
   ```

   El prompt exige citar en `ids` solo códigos de hechos (`EXP-01`, `DEV-02`,
   etc.), nunca nombres de archivo, y terminar con la firma.

5. El **validador** revisa la propuesta y la rechaza si:
   - cita identificadores inexistentes o de otro rol;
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
│   └── validador.py            # validación de cartas contra perfil.md
└── tests/                      # pruebas y fixtures
```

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
