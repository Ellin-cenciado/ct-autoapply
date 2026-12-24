import argparse
import sys

from playwright.sync_api import sync_playwright

from . import flujo, listado
from .config import Config
from .envio import EnvioBloqueado
from .navegador import conectar, verificar_sesion
from .registro import Registro


def _obtener(sesion):
    return lambda url: sesion.contexto.request.get(url, timeout=30000).text()


def cmd_pendientes(args, cfg: Config) -> int:
    registro = Registro(cfg.ruta_registro)
    try:
        with sync_playwright() as p:
            sesion = conectar(p, cfg.cdp_url)
            verificar_sesion(sesion)
            for termino in args.termino:
                ofertas = listado.buscar_todas(sesion.listado, termino, cfg)
                pendientes = [o for o in ofertas if not o.postulada]
                print(f"\n[{termino}] {len(pendientes)} pendientes de {len(ofertas)}")
                for oferta in pendientes:
                    estado = registro.estado(oferta.oi)
                    marca = f"  [{estado}]" if estado else ""
                    print(f"  {oferta.oi}  {oferta.titulo[:90]}{marca}")
        return 0
    finally:
        registro.cerrar()


def cmd_postular(args, cfg: Config) -> int:
    registro = Registro(cfg.ruta_registro)
    try:
        with sync_playwright() as p:
            sesion = conectar(p, cfg.cdp_url)
            verificar_sesion(sesion)
            oferta = flujo.revisar(sesion.listado, args.oi, cfg, registro)
            print(f"Oferta: {oferta.titulo}")
            print(f"Estado en registro: {registro.estado(args.oi)}")
            print(f"Descripción: {len(oferta.descripcion)} caracteres")
            if registro.estado(args.oi) == "omitida":
                print("Omitida: ya postulada.")
                return 0
            if cfg.modo_simulacion:
                print("Modo simulación: no se hace clic en Postularme.")
                return 0
            respuesta = input("Escribe APROBAR para postularte a esta oferta: ").strip()
            if respuesta != "APROBAR":
                registro.fijar(args.oi, oferta.titulo, "omitida", "No aprobada por el usuario")
                print("No aprobada. Nada se envió.")
                return 0
            resultado = flujo.postular(
                sesion.listado, args.oi, oferta.titulo, cfg, registro, True, _obtener(sesion)
            )
            print(f"Resultado: {resultado.estado} — {resultado.nota}")
            return 0
    except EnvioBloqueado as error:
        print(f"Bloqueado: {error}")
        return 1
    finally:
        registro.cerrar()


def cmd_test(args, cfg: Config) -> int:
    from . import evaluaciones

    return evaluaciones.ejecutar(cfg)


def _configurar_salida() -> None:
    """Evita UnicodeEncodeError con tildes o símbolos en consolas/redirecciones de Windows."""
    for flujo in (sys.stdout, sys.stderr):
        configurar = getattr(flujo, "reconfigure", None)
        if callable(configurar):
            configurar(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _configurar_salida()
    parser = argparse.ArgumentParser(prog="ct_autoapply")
    sub = parser.add_subparsers(dest="comando", required=True)

    pendientes = sub.add_parser("pendientes", help="Lista ofertas sin postular por palabra clave")
    pendientes.add_argument("termino", nargs="+")

    postular = sub.add_parser("postular", help="Revisa una oferta y, si apruebas, postula")
    postular.add_argument("oi")

    ejecutar = sub.add_parser("ejecutar", help="Recorre ofertas por palabra clave con aprobación por oferta")
    ejecutar.add_argument("termino", nargs="+")

    test = sub.add_parser("test", help="Resuelve el test de Computrabajo abierto en Chromium")
    test.add_argument("--real", action="store_true", help="Sale de simulación y permite iniciar, responder y avanzar el test")
    test.add_argument("--asr", metavar="RUTA", help="Ejecutable del transcriptor local para las secciones de audio")
    test.add_argument("--asr-dir", metavar="RUTA", help="Directorio de trabajo del transcriptor")

    for subparser in (pendientes, postular, ejecutar):
        subparser.add_argument(
            "--real",
            action="store_true",
            help="Desactiva el modo simulación y permite clics reales (requiere confirmación por oferta)",
        )
        subparser.add_argument(
            "--max",
            type=int,
            metavar="N",
            help="Tope de postulaciones por día (por defecto 3)",
        )

    args = parser.parse_args(argv)
    opciones: dict = {"modo_simulacion": not args.real}
    if args.comando == "test":
        if args.asr:
            opciones["asr_ejecutable"] = args.asr
        if args.asr_dir:
            opciones["asr_directorio"] = args.asr_dir
        cfg = Config(**opciones)
        if args.real:
            print("⚠ Modo REAL activo: el test se inicia o avanza con confirmación inicial (EMPEZAR o RESOLVER).")
        else:
            print("Modo simulación: no se marca ninguna respuesta ni se avanza el test. Usa --real para resolverlo de verdad.")
        return cmd_test(args, cfg)
    if args.max is not None:
        if args.max < 0:
            parser.error("--max no puede ser negativo")
        opciones["max_postulaciones"] = args.max
    cfg = Config(**opciones)
    if args.real:
        print(f"⚠ Modo REAL activo: tope de {cfg.max_postulaciones} por día, confirmación antes de cada envío.")
    else:
        print("Modo simulación: no se envía nada. Usa --real para postular de verdad.")
    if args.comando == "pendientes":
        return cmd_pendientes(args, cfg)
    if args.comando == "ejecutar":
        from . import orquestador

        orquestador.ejecutar(args.termino, cfg)
        return 0
    return cmd_postular(args, cfg)


if __name__ == "__main__":
    sys.exit(main())
