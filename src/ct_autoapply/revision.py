from .plan import Plan


def enmascarar(texto: str, sensibles: list[str]) -> str:
    for valor in sensibles:
        if valor:
            texto = texto.replace(valor, "•••")
    return texto


def resumen(titulo: str, oi: str, plan: Plan, carta_previa: str) -> str:
    lineas = [f"Oferta: {titulo}", f"oi: {oi}", "", "Respuestas propuestas:"]
    for respuesta in plan.respuestas:
        marca = "  (revisar)" if respuesta.revisar else ""
        lineas.append(f"- {respuesta.pregunta.texto}")
        lineas.append(f"    → {respuesta.valor} [{respuesta.origen}]{marca}")
    if plan.pendientes:
        lineas.append("")
        lineas.append("Sin respuesta en el archivo (requiere tu decisión):")
        lineas.extend(f"- {pregunta.texto}" for pregunta in plan.pendientes)
    lineas.extend(["", "Carta previa:", carta_previa])
    return "\n".join(lineas)
