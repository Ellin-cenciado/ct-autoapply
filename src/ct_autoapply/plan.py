from dataclasses import dataclass

from .perfil import Perfil, Resultado, normalizar


@dataclass(frozen=True)
class Pregunta:
    texto: str
    tipo: str
    opciones: tuple[str, ...] = ()


@dataclass(frozen=True)
class Respuesta:
    pregunta: Pregunta
    valor: str
    origen: str
    revisar: bool


@dataclass(frozen=True)
class Plan:
    respuestas: tuple[Respuesta, ...]
    pendientes: tuple[Pregunta, ...]


def _opcion_para(valor: str, opciones: tuple[str, ...]) -> str | None:
    buscado = normalizar(valor)
    for opcion in opciones:
        if normalizar(opcion) == buscado:
            return opcion
    return None


def planificar(perfil: Perfil, preguntas: list[Pregunta]) -> Plan:
    respuestas: list[Respuesta] = []
    pendientes: list[Pregunta] = []
    for pregunta in preguntas:
        coincidencia = perfil.buscar_pregunta(pregunta.texto)
        if coincidencia.resultado is not Resultado.OK:
            pendientes.append(pregunta)
            continue
        entrada = coincidencia.entradas[0]
        valor = entrada.respuesta
        if pregunta.tipo == "si_no":
            opcion = _opcion_para(valor, pregunta.opciones)
            if opcion is None:
                pendientes.append(pregunta)
                continue
            valor = opcion
        respuestas.append(Respuesta(pregunta, valor, entrada.titulo, entrada.revisar_cada_vez))
    return Plan(tuple(respuestas), tuple(pendientes))
