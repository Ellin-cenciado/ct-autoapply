# Limpieza del perfil de candidato (`cleanup profile`)

Este documento describe el proceso para agregar al programa un comando u opción
de **limpieza del perfil de Computrabajo** (por ejemplo `limpiar-perfil`) que
sincronice el currículum publicado en el sitio con la información canónica local
(`data/perfil.md` y `data/respuestas.md`).

La limpieza manual que se hizo el 2026-12-24 sobre la cuenta de Javier Benítez se
usa como referencia del flujo real, los formularios y las trampas de la página.
El comando todavía no está implementado; esta guía es el plano para hacerlo.

---

## 1. Alcance de la limpieza

El perfil de candidato vive en:

```
https://candidato.ar.computrabajo.com/candidate/cv/edit/
```

Se accede con la misma sesión de Chromium que usa el resto del programa
(`cdp_url`, por defecto `http://localhost:9222`), sin iniciar sesión ni resolver
captchas.

### Qué se limpia

- **Título breve (`JobTitle`)** y **descripción profesional (`JobDescription`)**.
- **Experiencias profesionales**: cargo, empresa, descripción y fechas.
- **Estudios**: institución, especialización, nivel y fechas.
- Opcionalmente **conocimientos/habilidades** y **documentos adjuntos**, siempre
  con confirmación explícita porque pueden requerir decisiones del usuario.

### Qué NO se toca sin confirmación

- Correo de la cuenta (en la página figura `ellinsb2k21@gmail.com`, mientras
  `data/perfil.md` usa `javierbenitez850@gmail.com`; el formulario de datos
  personales no expone el campo de correo).
- Teléfono, fecha de nacimiento, documento, nacionalidad, imagen.
- Eliminación de experiencias, estudios o documentos adjuntos (la página tiene
  botones `Eliminar`; una limpieza automática no debe usarlos por defecto).
- Cartas de presentación y plantillas de CV.
- Tests de idioma y su visibilidad.

Las diferencias entre la cuenta y `data/perfil.md` (correo, teléfono, PDFs
viejos) se deben mostrar como advertencias para que las decida el usuario.

---

## 2. Datos canónicos de origen

- `data/perfil.md`: fuente única de hechos. IDs usados para la limpieza:
  - `DAT-01..04` contacto y localidad.
  - `FOR-01`: Ciencias de la Computación en FaMAF (UNC), desde enero 2022,
    tercer año.
  - `FOR-02`: Técnico Electrónico, IPET N° 266 "Gral. Savio", marzo 2014 –
    noviembre 2021.
  - `EXP-01`: Voluntario en Taller de Reparación de Equipos Electrónicos, desde
    noviembre 2025 (3-4 equipos por turno, 2-3 veces por semana, 6-12
    dispositivos semanales).
  - `EXP-02`: Freelancer, desarrollo de software y soporte técnico, desde marzo
    2022. Sistema full-stack en Java para gestión de turnos y clientes; soporte
    a clientes (instalación de software, diagnóstico de fallas, configuración
    de entornos).
  - `EXP-03`: Refactorización y saneamiento de sitio WordPress, marzo 2026
    (más de 600 descripciones, más de 400 productos cargados, más de 1000
    productos operativos en 2 semanas, equipo de 3 personas).
  - `PRY-01`, `PRY-02`, `DEV-01..05`, `SOP-01..04`, `IDI-01..02`.
- `data/respuestas.md`:
  - `## Perfil`: nombre, correo, ubicación, idiomas.
  - `## Carta`: plantilla de carta (no se usa para el perfil del sitio).
- Regla importante: el perfil del sitio no debe decir `"Desarrollador web"` ni
  afirmar tecnologías no respaldadas por `data/perfil.md` (por ejemplo NodeJs,
  TailwindCSS, NextJs, Spring Boot o PostgreSQL no están en el perfil
  consolidado).

### Limpieza aplicada manualmente (referencia)

- `JobTitle`:
  `Técnico en Electrónica y estudiante de Ciencias de la Computación`
- `JobDescription` (485/500 caracteres):
  `Técnico en Electrónica (IPET N° 266 "Gral. Savio") y estudiante de tercer año de Ciencias de la Computación en FaMAF (UNC). Inglés avanzado y disponibilidad full time. Experiencia en diagnóstico y reparación de equipos electrónicos e informáticos, y soporte técnico a usuarios (Windows y Linux). Como freelancer desde 2022 desarrollo software y brindo soporte: sistema full-stack en Java, React, JavaScript y MySQL, y mantenimiento de sitios WordPress. Manejo Python, Git y WebSockets.`
- Experiencia 1 (`experienceform_846D056336FAFE3161373E686DCF3405`):
  - Cargo: `Desarrollador de software y soporte técnico`
  - Empresa: `Freelance`
  - Desde: marzo 2022, actualmente
  - Descripción: sistema full-stack Java + soporte a clientes + WordPress
    marzo 2026 (446 caracteres).
- Experiencia 2 (`experienceform_5CEE42F3D09E4A6861373E686DCF3405`):
  - Cargo: `Voluntario en reparación de equipos electrónicos`
  - Empresa: `Taller de Reparación de Equipos Electrónicos`
  - Desde: noviembre 2025, actualmente
  - Descripción: diagnóstico/reparación, 3-4 equipos por turno, 6-12
    dispositivos semanales, donación tecnológica (271 caracteres).
- Estudio 1 (`educationform_8776D99E422D322361373E686DCF3405`):
  - Institución: `Universidad Nacional de Córdoba (FaMAF)`
  - Especialización: `Ciencias de la Computación`
  - Nivel: Universitario; enero 2022 – actualmente.
- Estudio 2 (`educationform_9C7655D566BB9B7361373E686DCF3405`):
  - Institución: `IPET N° 266 "Gral. Savio"`
  - Especialización: `Técnico Electrónico`
  - Nivel: Secundaria; marzo 2014 – noviembre 2021.

---

## 3. Cómo funciona la página de edición del CV

### 3.1 Formularios y endpoints

Cada sección tiene un ícono de edición con
`data-open-popup-form="<idForm>"`. Al hacer clic se abre un popup que contiene un
`<form id="<idForm>">` que hace POST y recarga la página:

| Sección | Formulario | Acción POST |
|---|---|---|
| Datos personales | `personaldataform` | `/candidate/cv/edit/personaldata` |
| Perfil profesional | `jobdescriptionform` | `/candidate/cv/edit/jobdescription` |
| Experiencia | `experienceform_<id>` | `/candidate/cv/edit/experience` |
| Estudios | `educationform_<id>` | `/candidate/cv/edit/education` |
| Movilidad | `additionalinfoform` | `/candidate/cv/edit/additionalinfo` |
| Documentos | `form-attached-cv` (archivo) | `/candidate/cv/edit/` |
| Habilidades | `popup-add-skills` | (popup propio) |

Los IDs de experiencia y estudios son específicos de cada currículum y cambian
si se recrean las entradas. El comando debe descubrirlos desde los atributos
`data-open-popup-form` de la página, no hardcodearlos.

### 3.2 Campos y límites

| Formulario | Campo | Límite / notas |
|---|---|---|
| `jobdescriptionform` | `JobTitle` | 100 caracteres |
| | `JobDescription` | 500 caracteres (validación server-side) |
| | `IdCategories`, `IdLocations`, `EmploymentStatus` | hidden / selects; no tocar salvo pedido |
| | `WishedJobId`, `WishedJob` | hidden con categoría anterior (`Desarrollador web`); revisar si conviene actualizarlos |
| `experienceform_*` | `Position` | 99 caracteres |
| | `CompanyName` | 99 caracteres |
| | `Description` | 500 caracteres |
| | `StartMonth`, `StartYear` | selects; meses `1..12` |
| | `CurrentStatus` | radios con value `"True"` / `"False"` |
| | `EndMonth`, `EndYear` | selects; ignorados si `CurrentStatus=True` |
| | hidden `PositionId`, `IdMasterCompany` | poner en `0` si se reemplaza un cargo/empresa por texto libre |
| `educationform_*` | `Institution` | requerido |
| | `StudyLevelId` | select: `1` Primaria, `2` Secundaria, `3` Terciario, `4` Universitario |
| | `SpecializationName` | texto; `SpecializationId` hidden en `0` si es texto libre |
| | `StartMonth`, `StartYear` | selects |
| | `CurrentStatus` | radios `"True"` / `"False"` |
| | `EndMonth`, `EndYear` | selects |

### 3.3 Trampas de la UI (aprendidas en la limpieza manual)

1. **El `<form>` puede tener rectángulo 0 / `offsetParent` raro** aunque sus
   inputs estén visibles en el popup. No esperar `form#id` visible: esperar un
   `input[type=text]:visible` o `textarea:visible` dentro del form.
2. **Selector del ícono de edición**: en el perfil profesional es un `<a>`, pero
   en experiencias/estudios el `data-open-popup-form` está en un `<span>` dentro
   de un `<a>`. Usar `[data-open-popup-form="..."]:visible`, no
   `a[data-open-popup-form=...]`.
3. **Selects ocultos**: los `<select>` están estilizados con un combo custom y no
   son visibles para `select_option()` de Playwright. Hay que asignar
   `e.value = v` por JS y disparar `change` e `input` con `bubbles: true`.
4. **Radios**: usar `input[name="CurrentStatus"]` y hacer click en el que tenga
   `value="True"` o `"False"` (los valores reales son strings).
5. **Botón Guardar deshabilitado**: arranca `disabled` y se habilita al disparar
   `input` con `fill()`. Verificar estado antes de enviar.
6. **Estudios tiene dos `input[type=submit]`**: primero `Eliminar` y después
   `Guardar`. Seleccionar siempre
   `input[type=submit][value="Guardar"]`; nunca el primero por posición.
7. **Cerrar popup**: usar `[data-close-popup-form]` visible; `Escape` no siempre
   cierra el popup.
8. **Después de guardar** hay navegación completa a
   `/candidate/cv/edit/?&s=true`; usar `expect_navigation` y luego verificar el
   texto de la sección en la página recargada.
9. **No confiar en el texto visible truncado** (`...ver más`): verificar los
   valores abriendo de nuevo el formulario o consultando los inputs.
10. **No ejecutar mientras hay un `ejecutar`/`test` activo** usando la misma
    pestaña de Chromium. Antes de escribir, comprobar que no haya otro proceso
    del programa en curso; idealmente usar una pestaña nueva del mismo contexto.

---

## 4. Diseño propuesto para el comando

### 4.1 Interfaz CLI

Agregar un subcomando, por ejemplo:

```bash
# Simulación (por defecto): lee el CV actual y muestra el diff propuesto, sin guardar
.venv/bin/python -m ct_autoapply limpiar-perfil

# Aplicar de verdad: pide confirmación explícita (APLICAR) antes de guardar
.venv/bin/python -m ct_autoapply limpiar-perfil --real

# Limitar secciones
.venv/bin/python -m ct_autoapply limpiar-perfil --real --solo titulo,descripcion,experiencia,estudios
```

Reglas de seguridad coherentes con el resto del programa:

- Sin `--real` no se hace ningún POST ni clic en Guardar.
- En modo real se muestra el diff por sección y se pide `APLICAR` (una vez por
  corrida o por sección; definir al implementar, preferentemente una vez por
  sección si hay cambios de experiencias/estudios).
- Antes de modificar, guardar un backup JSON/HTML de los valores actuales en
  `data/capturas/` (o directorio temporal) para poder auditar o revertir a mano.
- Si el usuario no responde `APLICAR`, no se toca nada.
- Nunca usar el botón `Eliminar` ni borrar archivos adjuntos en la primera
  versión.
- No tocar correo, teléfono, documento, nacimiento ni contraseña.

### 4.2 Módulos y funciones sugeridas

1. **`src/ct_autoapply/perfil_cv.py`** (nuevo, lógica pura testeable):
   - `@dataclass PerfilDeseado`: título, descripción, experiencias, estudios,
     habilidades (opcional).
   - `construir_perfil_deseado(perfil_md: Path, respuestas: Path, cfg: Config)`
     que arme los textos desde `data/perfil.md`/`data/respuestas.md` y aplique
     límites de caracteres (100/500/99). Los textos que no se puedan derivar
     automáticamente (título breve y resumen profesional) pueden venir de una
     nueva sección `## Perfil público` en `data/perfil.md` o de constantes en
     `config.py`, documentadas.
   - `leer_cv_actual(page) -> PerfilActual`: abre cada popup en modo lectura o
     lee los inputs ocultos del DOM para obtener valores actuales.
   - `planificar(actual, deseado) -> list[Cambio]`: diff por campo, con
     `seccion`, `form_id`, `campos`, `descripcion`; ignora campos ya iguales.
   - `validar_plan(plan)`: longitudes, que no quede `Desarrollador web`, que no
     haya tecnologías fuera de `perfil.md`, que no se vacíen campos requeridos.

2. **`src/ct_autoapply/selectores.py`**:
   - Selectores y JS para el CV: esperar campo visible dentro de un form,
     obtener IDs de experiencia/estudios (`[data-open-popup-form^="experienceform_"]`,
     etc.), setear selects/radios/hidden, leer valores de formularios, cerrar
     popups.
   - Mantener todo el conocimiento del DOM en este archivo.

3. **`src/ct_autoapply/navegador.py`**:
   - Helper para abrir/obtener la pestaña `candidato.ar.computrabajo.com/candidate/cv/edit/`
     en el `BrowserContext` existente, verificando sesión. Si ya hay una pestaña,
     reutilizarla; si no, abrir una nueva y cerrarla al terminar (o dejarla
     abierta según preferencia).

4. **`src/ct_autoapply/perfil_cv_flujo.py`** (o dentro de `orquestador.py` si se
   prefiere): aplicación de cambios con Playwright:
   - por cada `Cambio`: abrir popup con `[data-open-popup-form="..."]:visible`,
     esperar campo visible, llenar textos con `fill`, selects/radios/hidden por
     JS, click en `Guardar`, `expect_navigation`, verificar texto/valores.
   - si una sección falla, detenerse e informar sin seguir con las siguientes.
   - registrar resultado en consola (sección, campos cambiados, estado).

5. **`src/ct_autoapply/__main__.py`**:
   - subparser `limpiar-perfil` con `--real`, `--solo ...`, `--backup ...`.
   - mensaje de modo simulación/real igual que los otros comandos.
   - tests de parsing de flags.

### 4.3 Tests sugeridos

- `tests/test_perfil_cv.py`:
  - textos generados respetan límites (`JobTitle <= 100`, `JobDescription <= 500`,
    `Position <= 99`, `CompanyName <= 99`, `Description <= 500`);
  - no contienen `"Desarrollador web"` ni tecnologías no respaldadas;
  - `planificar` detecta cambios y no marca como cambio campos iguales;
  - fechas meses/años correctos (`3/2022`, `11/2025`, `3/2014`, `11/2021`).
- `tests/test_selectores.py` o fixture `tests/fixtures/cv_edit.html`:
  - apertura de popups por `data-open-popup-form`, detección de campo visible,
    lectura de inputs, selects/radios con JS, selección de botón Guardar (no
    Eliminar).
- Prueba manual controlada (simulación primero) contra la cuenta real; después
  `--real` con confirmación y verificación visual.

---

## 5. Pasos concretos para implementar la opción

1. Crear `perfil_cv.py` con los datos deseados y validaciones; agregar tests
   puros.
2. Agregar selectores/JS del CV en `selectores.py` y un fixture HTML mínimo para
   probar apertura/lectura de formularios.
3. Implementar lectura del CV actual en modo simulación y mostrar el diff.
4. Implementar la aplicación de cambios con backup previo y confirmación
   `APLICAR`.
5. Agregar el subcomando CLI y documentarlo en `README.md` y `docs/GUIA.md`.
6. Correr `pytest -q` (suite actual: 212 tests) y hacer una corrida de
   simulación contra el perfil real antes de usar `--real`.
7. Revisar pendientes que requieren decisión humana: correo de cuenta vs correo
   de `perfil.md`, teléfono, PDF viejo adjunto (`Curriculum28-03-2026_1_.pdf`)
   y categoría oculta `WishedJob` (`Desarrollador web`).

---

## 6. Referencia rápida de la sesión de limpieza manual

Para reproducir la limpieza se usó Playwright conectado por CDP al Chromium
existente y se ejecutaron estos pasos (script de referencia en
`C:\Users\Lin\AppData\Local\Temp\opencode\cv_cleanup_apply.py` durante la
sesión):

1. Abrir `https://candidato.ar.computrabajo.com/candidate/cv/edit/`.
2. `jobdescriptionform`: completar `JobTitle` y `JobDescription`; click en
   `Guardar`; esperar navegación; verificar que el encabezado muestra el nuevo
   título.
3. `experienceform_<id>`: completar `Position`, `CompanyName`, `Description`,
   `StartMonth`/`StartYear`, `CurrentStatus`, hidden `PositionId=0` e
   `IdMasterCompany=0`; guardar y verificar.
4. `educationform_<id>`: completar `Institution`, `SpecializationName`,
   `StudyLevelId`, fechas, `CurrentStatus`; guardar y verificar. Recordar que el
   primer `input[type=submit]` del form de estudios es `Eliminar`.
5. Confirmar que la página muestre las secciones actualizadas y que los
   documentos adjuntos, idiomas, tests y movilidad sigan intactos.
