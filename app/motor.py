"""Motor de decisión de tres salidas: ACEPTA, RECHAZA o INDETERMINADO.

Reglas deterministas (no IA): la misma entrada produce siempre la misma salida, lo que permite
auditar y re-ejecutar decisiones. La explicación sale de plantillas, no de un modelo de lenguaje.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .modelos import SolicitudDecision
from .politicas import Registro, VersionPolitica

ACEPTA, RECHAZA, INDETERMINADO = "ACEPTA", "RECHAZA", "INDETERMINADO"


def cop(n: int) -> str:
    return "$" + f"{n:,}".replace(",", ".")


@dataclass
class EvaluacionVersion:
    politica: str
    version: int
    aplica: bool | None  # None = no se puede determinar con los datos recibidos
    motivo: str
    descuento_cop: int = 0


def evaluar_version(v: VersionPolitica, sol: SolicitudDecision) -> EvaluacionVersion:
    elegibles = [i for i in sol.items if i.categoria.value in v.categorias_elegibles]
    cats = " o ".join(v.categorias_elegibles).replace("bebida_caliente", "bebida caliente").replace("te", "té")
    if len(elegibles) < v.minimo_items:
        return EvaluacionVersion(
            v.id, v.version, False,
            f"{v.id} exige al menos {v.minimo_items} productos de tipo {cats}; la compra tiene {len(elegibles)}.",
        )
    if v.requiere_cliente_activo:
        if sol.cliente_activo is None:
            return EvaluacionVersion(
                v.id, v.version, None,
                f"{v.id} exige cliente activo del programa y ese dato no llegó en la solicitud.",
            )
        if sol.cliente_activo is False:
            return EvaluacionVersion(
                v.id, v.version, False, f"{v.id} exige cliente activo del programa y el cliente no lo es."
            )
    par = sorted(elegibles, key=lambda i: i.precio, reverse=True)[:2]
    segunda = par[1]
    descuento = round(segunda.precio * v.descuento_segunda)
    return EvaluacionVersion(
        v.id, v.version, True,
        f"{v.id} aplica: {len(elegibles)} productos elegibles; {int(v.descuento_segunda * 100)} % sobre la "
        f"segunda bebida ({segunda.sku}, {cop(segunda.precio)}).",
        descuento,
    )


def decidir(registro: Registro, sol: SolicitudDecision) -> dict[str, Any]:
    """Devuelve el núcleo de la decisión (sin IDs ni metadatos, que agrega la capa API)."""
    dia = sol.fecha_hora.date()
    datos_usados = ["tienda_id", "fecha_hora", "codigo_promo", "items"]
    alertas: list[dict[str, str]] = []

    if not registro.existe(sol.codigo_promo):
        return _nucleo(RECHAZA, "PROMOCION_DESCONOCIDA",
                       f"La promoción {sol.codigo_promo} no existe en el registro único de políticas.",
                       None, [], 0, datos_usados, alertas, defecto=False)

    vigentes = registro.vigentes(sol.codigo_promo, dia, sol.tienda_id)
    evals = [evaluar_version(v, sol) for v in vigentes]
    if any(v.requiere_cliente_activo for v in vigentes):
        datos_usados.append("cliente_activo")

    # 1) ¿Coincide lo que el canal le mostró al cliente con lo que está vigente? (INC-01, T001-T003, T010)
    if sol.promocion_mostrada:
        datos_usados.append("promocion_mostrada")
        mostrada = registro.version(sol.codigo_promo, sol.promocion_mostrada.politica)
        if mostrada is None:
            alertas.append({"codigo": "PROMOCION_MOSTRADA_DESCONOCIDA",
                            "mensaje": f"El canal mostró {sol.promocion_mostrada.politica}, que no está en el registro."})
        elif not mostrada.vigente_en(dia):
            alertas.append({"codigo": "PROMOCION_MOSTRADA_NO_VIGENTE",
                            "mensaje": f"El canal mostró {mostrada.id}, vigente desde {mostrada.vigente_desde}, "
                                       f"pero la transacción es del {dia}. El canal está desincronizado."})

    if not vigentes:
        return _nucleo(RECHAZA, "SIN_POLITICA_VIGENTE",
                       f"No hay ninguna versión de {sol.codigo_promo} vigente el {dia} en la tienda {sol.tienda_id}.",
                       None, evals, 0, datos_usados, alertas, defecto=False)

    # 2) Precedencia aprobada por el dueño: si existe, decide una sola versión.
    prec = registro.precedencia_aplicable(sol.codigo_promo, dia)
    if len(vigentes) > 1 and prec and any(v.id == prec.prevalece for v in vigentes):
        e = next(x for x in evals if x.politica == prec.prevalece)
        return _por_una_version(e, vigentes, evals, datos_usados, alertas, sol,
                                razon_extra=f" Prevalece {prec.prevalece} por precedencia aprobada desde {prec.desde}.",
                                codigo_ok="PRECEDENCIA_DEFINIDA")

    if len(vigentes) == 1:
        return _por_una_version(evals[0], vigentes, evals, datos_usados, alertas, sol)

    # 3) Varias versiones vigentes sin precedencia.
    nombres = ", ".join(f"{e.politica} v{e.version}" for e in evals)
    if any(e.aplica is None for e in evals):
        return _nucleo(INDETERMINADO, "DATO_FALTANTE",
                       f"Hay varias versiones vigentes ({nombres}) y falta un dato que cambia el resultado: "
                       + " ".join(e.motivo for e in evals if e.aplica is None)
                       + " Un humano revisa el caso.",
                       None, evals, 0, datos_usados, alertas, defecto=False)

    resultados = {e.aplica for e in evals}
    descuentos = {e.descuento_cop for e in evals if e.aplica}
    if resultados == {True} and len(descuentos) == 1:
        d = descuentos.pop()
        _alerta_desajuste(alertas, sol, aplicadas=[e.politica for e in evals])
        return _nucleo(ACEPTA, "VERSIONES_COINCIDEN",
                       f"Hay {len(evals)} versiones vigentes sin precedencia ({nombres}), pero para esta compra todas "
                       f"dan el mismo resultado, así que la decisión es determinable. Descuento: {cop(d)}.",
                       [v.ref() for v in vigentes], evals, d, datos_usados, alertas, defecto=False)
    if resultados == {False}:
        return _nucleo(RECHAZA, "VERSIONES_COINCIDEN",
                       f"Hay {len(evals)} versiones vigentes sin precedencia ({nombres}) y ninguna aplica a esta compra. "
                       + " ".join(e.motivo for e in evals),
                       [v.ref() for v in vigentes], evals, 0, datos_usados, alertas, defecto=False)

    si = [e for e in evals if e.aplica]
    no = [e for e in evals if not e.aplica]
    codigo = "CONFLICTO_VERSIONES_SIN_PRECEDENCIA" if no else "CONFLICTO_MONTO_SIN_PRECEDENCIA"
    detalle = (
        f"Según {', '.join(e.politica for e in si)} el beneficio aplica; según {', '.join(e.politica for e in no)} no. "
        if no else "Las versiones vigentes aplican pero con descuentos distintos. "
    )
    return _nucleo(INDETERMINADO, codigo,
                   detalle + "Ningún registro define cuál prevalece, así que el sistema no decide: un humano revisa "
                             "el caso y se reporta un defecto de política a su dueño.",
                   None, evals, 0, datos_usados, alertas, defecto=True)


def _por_una_version(e: EvaluacionVersion, vigentes, evals, datos_usados, alertas, sol,
                     razon_extra: str = "", codigo_ok: str = "REGLA_UNICA") -> dict[str, Any]:
    v = next(x for x in vigentes if x.id == e.politica)
    vig = f"(vigente del {v.vigente_desde} al {v.vigente_hasta})"
    if e.aplica is None:
        return _nucleo(INDETERMINADO, "DATO_FALTANTE", f"{e.motivo} Un humano revisa el caso.{razon_extra}",
                       [v.ref()], evals, 0, datos_usados, alertas, defecto=False)
    _alerta_desajuste(alertas, sol, aplicadas=[v.id])
    if e.aplica:
        return _nucleo(ACEPTA, codigo_ok,
                       f"Se aplicó {v.id} v{v.version} {vig}. {e.motivo} Descuento: {cop(e.descuento_cop)}.{razon_extra}",
                       [v.ref()], evals, e.descuento_cop, datos_usados, alertas, defecto=False)
    return _nucleo(RECHAZA, codigo_ok, f"Regla usada: {v.id} v{v.version} {vig}. {e.motivo}{razon_extra}",
                   [v.ref()], evals, 0, datos_usados, alertas, defecto=False)


def _alerta_desajuste(alertas, sol, aplicadas: list[str]) -> None:
    m = sol.promocion_mostrada
    if m and m.politica not in aplicadas and not any(a["codigo"].startswith("PROMOCION_MOSTRADA") for a in alertas):
        alertas.append({"codigo": "DESAJUSTE_CANAL",
                        "mensaje": f"El canal mostró {m.politica}, pero la decisión se tomó con {', '.join(aplicadas)}."})


def _nucleo(resultado, razon_codigo, explicacion, reglas, evals, descuento, datos_usados, alertas, defecto):
    return {
        "resultado": resultado,
        "razon_codigo": razon_codigo,
        "explicacion": explicacion,
        "reglas_aplicadas": reglas,
        "evaluacion_por_version": [asdict(e) for e in evals],
        "descuento_cop": descuento,
        "datos_usados": datos_usados,
        "alertas": alertas,
        "defecto_politica": defecto,
    }
