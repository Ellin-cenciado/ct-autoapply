# Respuestas curadas (plantilla)

Copia este archivo como `data/respuestas.md` y completa tus datos.
`data/respuestas.md` está en `.gitignore` para no versionar datos personales.

Formato de cada entrada (`### Titulo`):
- `alias`: palabras clave separadas por coma. Se usan para emparejar la pregunta de la página.
- `tipo`: `si_no`, `texto` u `opcion`.
- `respuesta`: lo que se responde.
- `revisar_cada_vez`: `si` para datos que pueden cambiar o que conviene confirmar en cada postulación.
- `nota`: contexto libre.

## Perfil
- Nombre: Nombre Apellido
- Correo: correo@ejemplo.com
- Ubicación: Ciudad, Provincia
- Idiomas: Español (nativo), Inglés (avanzado)

## Preguntas filtro

### Disponibilidad lunes a viernes de 16 a 00 hs
- alias: disponibilidad, lunes, viernes, 16 a 00, horario
- tipo: si_no
- respuesta: Sí
- revisar_cada_vez: no
- nota: ejemplo

### Zona de residencia
- alias: zona, residencia, residis, vivis
- tipo: texto
- respuesta: Tu zona
- revisar_cada_vez: si
- nota: ejemplo

### Remuneración bruta pretendida
- alias: remuneracion, pretendida, salario, sueldo
- tipo: texto
- respuesta: $0
- revisar_cada_vez: si
- nota: ejemplo

## Experiencia destacada

### Experiencia de ejemplo
- alias: palabra, clave
- tipo: texto
- respuesta: Descripción breve de tu experiencia.
- revisar_cada_vez: no
- nota: ejemplo

## Currículums

Cada entrada define el archivo que corresponde según palabras del título.
Si el título coincide con dos reglas por igual, no se aplica ninguna y solo se avisa.

### Español / soporte
- archivo: Curriculum_08-07-26_Foto.pdf
- ruta: /ruta/al/curriculum.pdf
- alias: soporte, mesa de ayuda, help desk, service desk

### Inglés / desarrollo
- archivo: Javier_Benitez_Resume_EN.pdf
- ruta: /ruta/al/resume.pdf
- alias: desarrollo, developer, frontend, backend, software

## Carta base
- Idioma: español.
- Tono: profesional y directo.
- Datos obligatorios: los que quieras destacar siempre.
- Prohibido inventar experiencia: solo usar lo que figura en esta base.

## Carta
Párrafos de la carta previa, en orden. `{puesto}` se reemplaza por el título de la oferta.

### Apertura
- respuesta: Me dirijo a ustedes para postularme al puesto de {puesto} en [ciudad]. ...

### Experiencia
- respuesta: ...

### Proyecto
- respuesta: ...

### Disponibilidad
- respuesta: Cuento con disponibilidad full time para trabajar de forma híbrida en [ciudad]. ...

### Cierre
- respuesta: Quedo a disposición para una entrevista y agradezco la oportunidad de ser considerado para este puesto.

### Firma
- respuesta: Atentamente,\nNombre Apellido
