# ct-autoapply

Automatización de postulaciones en Computrabajo Argentina con Playwright.

## Requisitos

- Python 3.11+
- Chromium abierto con depuración remota y sesión iniciada en Computrabajo:

```
chromium --remote-debugging-port=9222 --user-data-dir=/home/lin/.config/ct-autoapply-profile
```

## Instalación

```
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/playwright install chromium
```

## Comandos

```
# Solo lectura: lista ofertas pendientes por palabra clave
.venv/bin/python -m ct_autoapply pendientes "mesa de ayuda"

# Simulación (por defecto): muestra resumen y carta previa, sin clics de postulación
.venv/bin/python -m ct_autoapply ejecutar "desarrollador" "mesa de ayuda"

# Modo real: pide APROBAR por oferta y ENVIAR antes de "Enviar mi CV"
.venv/bin/python -m ct_autoapply ejecutar --real "mesa de ayuda"

# Cambiar el tope diario solo para esta corrida
.venv/bin/python -m ct_autoapply ejecutar --real --max 5 "backend"
```

## Reglas de seguridad

- La simulación es el valor por defecto. El modo real solo se activa con `--real`.
- `APROBAR` es el único valor que hace clic en "Postularme".
- `ENVIAR` es el único valor que hace clic en "Enviar mi CV".
- El registro (`data/registro.sqlite`) evita repetir ofertas y aplica el tope diario
  (`max_postulaciones` en `config.py` o `--max N`, por defecto 3). El tope cuenta
  la fecha en que se envió la postulación y se reinicia a medianoche local,
  no a las 21:00 (las fechas internas se guardan en UTC).
- La simulación no consume ni respeta el tope: no envía nada.
- Avisa si ya existe una postulación con el mismo título (posibles duplicados).
- Nunca inicia sesión ni resuelve captchas: si la sesión caduca, se detiene.

## Archivos

- `data/respuestas.md`: perfil, respuestas filtro curadas, regla de currículum y
  párrafos de la carta. Las entradas con `revisar_cada_vez: si` o sin coincidencia
  se preguntan en la terminal.
- Currículum: antes de `ENVIAR` se muestra el archivo que adjuntará el sitio. Si no
  coincide con la regla del título (español para soporte, inglés para desarrollo),
  el envío se detiene salvo que escribas `OTRO`.
- `data/registro.sqlite`: estado de cada oferta
  (`revision`, `omitida`, `enviada`, `confirmada`, `carta_adjunta`, `fallida`)
  y fecha de envío. `pendientes` muestra `[estado]` junto a las ofertas ya registradas.

## Flujo por oferta

1. Revisa el detalle y muestra descripción y carta previa.
2. `APROBAR` / `OMITIR` / `SALIR`.
3. Clic en "Postularme". Si hay preguntas filtro, las responde según el archivo.
   Lo que no esté claro se pregunta en la terminal.
4. `ENVIAR` antes de "Enviar mi CV".
5. Verifica la postulación en `candidato.ar.computrabajo.com/candidate/match/`.
6. Abre la carta con IA y adjunta `PREVIA`, `SITIO` u `OMITIR`.

## Pruebas

```
.venv/bin/python -m pytest -q
```

## Repositorio local

Este repositorio es exclusivamente local: no tiene remoto y no se publica.
`data/respuestas.md`, `data/registro.sqlite` y `.venv/` están en `.gitignore`.

El hook `.githooks/pre-commit` corre las pruebas antes de cada commit y lo
cancela si fallan. Se activa una sola vez con:

```
git config core.hooksPath .githooks
```

Para saltearlo en un caso puntual: `git commit --no-verify`.
