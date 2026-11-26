"""API HTTP de Sello Origen (FastAPI). Documentación interactiva en /docs (OpenAPI)."""
from __future__ import annotations

import json
import logging
import os
import sys
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse

from . import VERSION_MOTOR
from .almacen import Almacen, ConflictoIdempotencia, huella
from .modelos import (CandidataPolitica, SolicitudAprobacion, SolicitudDecision, SolicitudObjecion,
                      SolicitudPromesa, SolicitudVerificacion)
from .motor import INDETERMINADO, decidir
from .politicas import Registro, VersionPolitica
from .promesas import KID, Emisor, Verificador, calcular_vencimiento, cargar_o_crear_llaves, construir_contenido

RAIZ = Path(__file__).resolve().parent.parent
ROL_APROBADOR = "supervisor_servicio"
PLAZO_OBJECION_HORAS = 48

log = logging.getLogger("sello_origen")
if not log.handlers:
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)


def log_json(**campos: Any) -> None:
    log.info(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), **campos}, ensure_ascii=False, default=str))


class ErrorApi(Exception):
    def __init__(self, status: int, codigo: str, mensaje: str, detalles: Any = None, request_id: str | None = None):
        self.status, self.codigo, self.mensaje, self.detalles, self.request_id = status, codigo, mensaje, detalles, request_id


def _error(status: int, codigo: str, mensaje: str, trace_id: str, request_id: str | None = None, detalles: Any = None):
    return JSONResponse(status_code=status, headers={"X-Trace-ID": trace_id}, content={
        "request_id": request_id, "trace_id": trace_id,
        "error": {"codigo": codigo, "mensaje": mensaje, "detalles": detalles},
    })


def _publico(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def create_app(registro: Registro | None = None, emisor: Emisor | None = None) -> FastAPI:
    registro = registro or Registro.desde_json(os.environ.get("SELLO_POLITICAS", RAIZ / "data" / "politicas.json"))
    emisor = emisor or Emisor(cargar_o_crear_llaves(os.environ.get("SELLO_LLAVES", RAIZ / "llaves")))
    almacen = Almacen()
    # El verificador solo recibe la llave PÚBLICA, igual que la tablet de una tienda.
    verificador = Verificador({KID: emisor.publica})

    app = FastAPI(
        title="Sello Origen API",
        version="0.1.0",
        description=(
            "Prototipo académico (caso ficticio Café Origen, variación A · Confianza). Decisiones de tres salidas "
            "(ACEPTA / RECHAZA / INDETERMINADO) con recibo explicable, compensaciones solo con aprobación humana, "
            "linter de políticas y promesas firmadas verificables sin conexión."
        ),
    )
    app.state.registro, app.state.almacen, app.state.verificador = registro, almacen, verificador

    # ---------------- observabilidad ----------------
    @app.middleware("http")
    async def trazas(request: Request, call_next):
        trace_id = request.headers.get("X-Trace-ID") or f"tr-{uuid.uuid4().hex[:12]}"
        request.state.trace_id = trace_id
        t0 = time.perf_counter()
        try:
            resp = await call_next(request)
        except Exception as exc:  # error inesperado: nunca se expone el stack al cliente
            log_json(nivel="ERROR", trace_id=trace_id, ruta=request.url.path, error=repr(exc))
            resp = _error(500, "ERROR_INTERNO", "Error inesperado. Se registró con el trace_id para revisión.", trace_id)
        resp.headers["X-Trace-ID"] = trace_id
        log_json(nivel="INFO", trace_id=trace_id, metodo=request.method, ruta=request.url.path,
                 estado=resp.status_code, ms=round((time.perf_counter() - t0) * 1000, 2))
        return resp

    @app.exception_handler(ErrorApi)
    async def _h_api(request: Request, exc: ErrorApi):
        return _error(exc.status, exc.codigo, exc.mensaje, request.state.trace_id, exc.request_id, exc.detalles)

    @app.exception_handler(RequestValidationError)
    async def _h_val(request: Request, exc: RequestValidationError):
        body = exc.body if isinstance(exc.body, dict) else {}
        detalles = [{"campo": ".".join(str(x) for x in e["loc"] if x != "body"), "problema": e["msg"]} for e in exc.errors()]
        return _error(422, "ENTRADA_INVALIDA", "La solicitud no cumple el contrato. No se creó ninguna decisión.",
                      request.state.trace_id, body.get("request_id"), detalles)

    # ---------------- salud ----------------
    @app.get("/v1/salud", tags=["operación"])
    def salud():
        return {"estado": "ok", "motor": VERSION_MOTOR, "politicas_cargadas": sum(len(p.versiones) for p in registro.promociones.values())}

    # ---------------- decisiones ----------------
    @app.post("/v1/decisiones", status_code=201, tags=["decisiones"],
              summary="Evalúa un beneficio y devuelve una decisión explicable con su recibo")
    def crear_decision(sol: SolicitudDecision, request: Request):
        payload = sol.model_dump(mode="json")
        h = huella(payload)
        try:
            previo = almacen.buscar_idempotente("decision", sol.request_id, h)
        except ConflictoIdempotencia:
            raise ErrorApi(409, "IDEMPOTENCIA_CONFLICTO",
                           "Ese request_id ya se usó con un contenido distinto. Use un request_id nuevo.",
                           request_id=sol.request_id)
        if previo:
            return JSONResponse(status_code=200, headers={"Idempotent-Replay": "true"},
                                content=_publico(almacen.decisiones[previo]))

        nucleo = decidir(registro, sol)
        decision_id = f"DEC-{uuid.uuid4().hex[:10].upper()}"
        compensacion = None
        if sol.compensacion_solicitada:
            compensacion = {
                "estado": "PENDIENTE_APROBACION_HUMANA",
                "monto_recomendado_cop": sol.compensacion_solicitada.monto,
                "motivo": sol.compensacion_solicitada.motivo,
                "ejecutada": False,
                "regla": "Ninguna compensación monetaria se ejecuta automáticamente (variación A; E09).",
                "aprobar_en": f"/v1/decisiones/{decision_id}/compensacion/aprobacion",
            }
        recibo = {
            "decision_id": decision_id,
            "request_id": sol.request_id,
            "trace_id": request.state.trace_id,
            **{k: v for k, v in nucleo.items() if k != "defecto_politica"},
            "requiere_humano": nucleo["resultado"] == INDETERMINADO or compensacion is not None,
            "compensacion": compensacion,
            "como_objetar": {"endpoint": f"/v1/decisiones/{decision_id}/objeciones",
                             "plazo_respuesta_horas": PLAZO_OBJECION_HORAS},
            "estado": "EN_REVISION_HUMANA" if nucleo["resultado"] == INDETERMINADO else "DECIDIDA",
            "objeciones": [],
            "tienda_id": sol.tienda_id,
            "canal": sol.canal,
            "fecha_hora": sol.fecha_hora.isoformat(),
            "creada_en": datetime.now(timezone.utc).isoformat(),
            "version_motor": VERSION_MOTOR,
            "_mostrada": sol.promocion_mostrada is not None,
            "_entrada": payload,  # se guarda para poder re-ejecutar y auditar la decisión
        }
        almacen.guardar_decision(recibo)
        almacen.registrar_idempotente("decision", sol.request_id, h, decision_id)
        if nucleo["defecto_politica"]:
            almacen.defectos.append({"decision_id": decision_id, "promocion": sol.codigo_promo,
                                     "razon_codigo": nucleo["razon_codigo"], "fecha": sol.fecha_hora.date().isoformat(),
                                     "versiones": [e["politica"] for e in nucleo["evaluacion_por_version"]],
                                     "asignado_a": "dueño de la política (comercial + operaciones)"})
        almacen.auditar("DECISION_CREADA", decision_id=decision_id, request_id=sol.request_id,
                        resultado=nucleo["resultado"], razon=nucleo["razon_codigo"])
        log_json(nivel="INFO", evento="decision", trace_id=request.state.trace_id, decision_id=decision_id,
                 resultado=nucleo["resultado"], razon=nucleo["razon_codigo"])
        return _publico(recibo)

    def _decision(decision_id: str) -> dict[str, Any]:
        d = almacen.decisiones.get(decision_id)
        if not d:
            raise ErrorApi(404, "DECISION_NO_EXISTE", f"No existe la decisión {decision_id}.")
        return d

    @app.get("/v1/decisiones/{decision_id}", tags=["decisiones"], summary="Consulta el recibo de una decisión")
    def ver_decision(decision_id: str):
        return _publico(_decision(decision_id))

    @app.post("/v1/decisiones/{decision_id}/objeciones", status_code=201, tags=["decisiones"],
              summary="El cliente objeta la decisión: se abre revisión humana con plazo")
    def objetar(decision_id: str, obj: SolicitudObjecion):
        d = _decision(decision_id)
        o = {"objecion_id": f"OBJ-{uuid.uuid4().hex[:8].upper()}", "motivo": obj.motivo, "canal": obj.canal,
             "estado": "EN_REVISION_HUMANA", "plazo_respuesta_horas": PLAZO_OBJECION_HORAS,
             "creada_en": datetime.now(timezone.utc).isoformat()}
        d["objeciones"].append(o)
        d["estado"] = "EN_REVISION_HUMANA"
        almacen.auditar("OBJECION", decision_id=decision_id, objecion_id=o["objecion_id"])
        return {"decision_id": decision_id, **o}

    @app.post("/v1/decisiones/{decision_id}/compensacion/aprobacion", tags=["decisiones"],
              summary="Un humano con rol autorizado aprueba o rechaza la compensación recomendada")
    def aprobar_compensacion(decision_id: str, ap: SolicitudAprobacion, x_rol: str | None = Header(default=None)):
        d = _decision(decision_id)
        if x_rol != ROL_APROBADOR:
            raise ErrorApi(403, "ROL_NO_AUTORIZADO",
                           f"Solo el rol '{ROL_APROBADOR}' puede aprobar compensaciones.", request_id=d["request_id"])
        c = d.get("compensacion")
        if not c:
            raise ErrorApi(409, "SIN_COMPENSACION", "Esta decisión no tiene compensación solicitada.", request_id=d["request_id"])
        if c["estado"] != "PENDIENTE_APROBACION_HUMANA":
            raise ErrorApi(409, "COMPENSACION_YA_RESUELTA", f"La compensación ya está en estado {c['estado']}.",
                           request_id=d["request_id"])
        c.update({
            "estado": "APROBADA_PENDIENTE_EJECUCION" if ap.aprobada else "RECHAZADA_POR_HUMANO",
            "aprobador": ap.aprobador, "nota": ap.nota, "resuelta_en": datetime.now(timezone.utc).isoformat(),
            "siguiente_paso": "Servicio ejecuta el pago en CRM/ERP con este decision_id como referencia." if ap.aprobada else None,
        })
        almacen.auditar("COMPENSACION_RESUELTA", decision_id=decision_id, aprobador=ap.aprobador, aprobada=ap.aprobada)
        return {"decision_id": decision_id, "compensacion": c}

    # ---------------- políticas ----------------
    @app.get("/v1/politicas", tags=["políticas"], summary="Registro único de políticas versionadas")
    def politicas():
        out = {}
        for c, p in registro.promociones.items():
            out[c] = {
                "nombre": p.nombre,
                "precedencia": None if not p.precedencia else {"prevalece": p.precedencia.prevalece,
                                                                "desde": p.precedencia.desde.isoformat()},
                "versiones": [{**v.ref(), "vigente_desde": v.vigente_desde.isoformat(),
                               "vigente_hasta": v.vigente_hasta.isoformat(), "aprobada": v.aprobada,
                               "nota": v.nota, "supuestos": list(v.supuestos)} for v in p.versiones],
            }
        return out

    @app.get("/v1/politicas/conflictos", tags=["políticas"], summary="Linter: versiones solapadas sin precedencia")
    def conflictos():
        cs = registro.conflictos()
        return {"total": len(cs), "conflictos": cs}

    @app.post("/v1/politicas/validar", tags=["políticas"],
              summary="Revisa una versión nueva ANTES de publicarla (no la guarda)")
    def validar(c: CandidataPolitica):
        if not registro.existe(c.promo):
            raise ErrorApi(404, "PROMOCION_DESCONOCIDA", f"La promoción {c.promo} no existe.")
        datos = c.model_dump(mode="json")
        promo = datos.pop("promo")
        v = VersionPolitica.desde_dict(promo, datos)
        cs = registro.validar_candidata(v)
        faltan = sorted({"comercial", "operaciones"} - set(c.aprobaciones))
        return {"publicable": not cs and not faltan, "conflictos": cs, "aprobaciones_faltantes": faltan}

    @app.get("/v1/politicas/defectos", tags=["políticas"],
             summary="Defectos de política detectados por decisiones INDETERMINADO")
    def defectos():
        return {"total": len(almacen.defectos), "defectos": almacen.defectos}

    # ---------------- promesas firmadas ----------------
    @app.post("/v1/promesas", status_code=201, tags=["promesas"],
              summary="Emite una promesa firmada (QR) solo para versiones aprobadas y sin conflicto")
    def emitir(sol: SolicitudPromesa):
        payload = sol.model_dump(mode="json")
        h = huella(payload)
        try:
            previo = almacen.buscar_idempotente("promesa", sol.request_id, h)
        except ConflictoIdempotencia:
            raise ErrorApi(409, "IDEMPOTENCIA_CONFLICTO", "Ese request_id ya se usó con un contenido distinto.",
                           request_id=sol.request_id)
        if previo:
            return JSONResponse(status_code=200, headers={"Idempotent-Replay": "true"}, content=almacen.promesas[previo])

        if not registro.existe(sol.codigo_promo):
            raise ErrorApi(404, "PROMOCION_DESCONOCIDA", f"La promoción {sol.codigo_promo} no existe.", request_id=sol.request_id)
        dia: date = sol.fecha_hora.date()
        vigentes = registro.vigentes(sol.codigo_promo, dia, sol.tienda_id)
        if not vigentes:
            raise ErrorApi(409, "SIN_POLITICA_VIGENTE", f"No hay versión vigente de {sol.codigo_promo} el {dia}.",
                           request_id=sol.request_id)
        if len(vigentes) > 1:
            prec = registro.precedencia_aplicable(sol.codigo_promo, dia)
            elegida = next((v for v in vigentes if prec and v.id == prec.prevalece), None)
            if elegida is None:
                raise ErrorApi(409, "POLITICA_EN_CONFLICTO",
                               "No se firma: hay versiones vigentes sin precedencia definida. La app no debe mostrar este beneficio.",
                               detalles=registro.conflictos(sol.codigo_promo), request_id=sol.request_id)
            version = elegida
        else:
            version = vigentes[0]
        if not version.aprobada:
            raise ErrorApi(409, "POLITICA_SIN_APROBACION",
                           f"No se firma {version.id}: no consta aprobación de comercial y operaciones (E09). "
                           "Nadie firma lo que no tiene dueño.", request_id=sol.request_id)
        futuros = [date.fromisoformat(c["ventana_sin_precedencia"]["desde"]) for c in registro.conflictos(sol.codigo_promo)
                   if version.id in c["versiones"] and date.fromisoformat(c["ventana_sin_precedencia"]["desde"]) > dia]
        hasta = calcular_vencimiento(version, sol.fecha_hora, sol.horas_validez, min(futuros) if futuros else None)
        contenido = construir_contenido(version, sol.cliente_ref, sol.fecha_hora, hasta, sol.tienda_id)
        resp = {
            "promesa_id": contenido["pid"], "request_id": sol.request_id, "token": emisor.firmar(contenido),
            "contenido": contenido,
            "explicacion": f"Promesa firmada de {version.id} v{version.version}, válida hasta {hasta.isoformat()}. "
                           "La caja la verifica con la llave pública, incluso sin conexión.",
        }
        almacen.promesas[contenido["pid"]] = resp
        almacen.registrar_idempotente("promesa", sol.request_id, h, contenido["pid"])
        almacen.auditar("PROMESA_EMITIDA", promesa_id=contenido["pid"], politica=version.id)
        return resp

    @app.post("/v1/promesas/verificar", tags=["promesas"],
              summary="Verifica una promesa con la llave pública (lo mismo que hace la tablet sin conexión)")
    def verificar(sol: SolicitudVerificacion):
        r = verificador.verificar(sol.token, sol.tienda_id, sol.fecha_hora, sol.registrar_canje)
        almacen.auditar("PROMESA_VERIFICADA", resultado=r.resultado, motivo=r.motivo_codigo, tienda=sol.tienda_id)
        return r.a_dict()

    @app.get("/v1/promesas/llave-publica", tags=["promesas"], response_class=PlainTextResponse,
             summary="Llave pública que se instala en las tiendas")
    def llave_publica():
        return emisor.publica.public_bytes(serialization.Encoding.PEM,
                                           serialization.PublicFormat.SubjectPublicKeyInfo).decode()

    # ---------------- indicadores ----------------
    @app.get("/v1/metricas", tags=["operación"], summary="Indicadores del piloto calculados en vivo")
    def metricas():
        return almacen.metricas()

    return app


app = create_app()
