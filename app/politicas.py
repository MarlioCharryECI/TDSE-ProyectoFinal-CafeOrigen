"""Registro único de políticas versionadas y linter de conflictos.

Idea central: una promoción puede tener varias versiones. Si dos versiones están vigentes
al mismo tiempo y nadie definió cuál prevalece (precedencia), el registro lo detecta como
CONFLICTO. El motor nunca adivina cuál aplicar.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

APROBACIONES_REQUERIDAS = frozenset({"comercial", "operaciones"})  # E09


@dataclass(frozen=True)
class VersionPolitica:
    id: str
    version: int
    promo: str
    publicada: date
    vigente_desde: date
    vigente_hasta: date
    categorias_elegibles: tuple[str, ...]
    minimo_items: int
    descuento_segunda: float
    requiere_cliente_activo: bool
    tiendas: tuple[str, ...] | None  # None = todas las tiendas
    aprobaciones: tuple[str, ...] = ()
    fuente: str = ""
    nota: str = ""
    supuestos: tuple[str, ...] = ()

    def vigente_en(self, dia: date) -> bool:
        return self.vigente_desde <= dia <= self.vigente_hasta

    def cubre_tienda(self, tienda_id: str) -> bool:
        return self.tiendas is None or tienda_id in self.tiendas

    @property
    def aprobada(self) -> bool:
        """E09: los cambios de políticas requieren aprobación de comercial y operaciones."""
        return APROBACIONES_REQUERIDAS.issubset(set(self.aprobaciones))

    def ref(self) -> dict[str, Any]:
        return {"politica": self.id, "version": self.version, "fuente": self.fuente}

    @classmethod
    def desde_dict(cls, promo: str, d: dict[str, Any]) -> "VersionPolitica":
        tiendas = d.get("tiendas", "TODAS")
        return cls(
            id=d["id"],
            version=int(d["version"]),
            promo=promo,
            publicada=date.fromisoformat(d["publicada"]),
            vigente_desde=date.fromisoformat(d["vigente_desde"]),
            vigente_hasta=date.fromisoformat(d["vigente_hasta"]),
            categorias_elegibles=tuple(d["categorias_elegibles"]),
            minimo_items=int(d.get("minimo_items", 2)),
            descuento_segunda=float(d["descuento_segunda"]),
            requiere_cliente_activo=bool(d["requiere_cliente_activo"]),
            tiendas=None if tiendas == "TODAS" else tuple(tiendas),
            aprobaciones=tuple(d.get("aprobaciones") or ()),
            fuente=d.get("fuente", ""),
            nota=d.get("nota", ""),
            supuestos=tuple(d.get("supuestos") or ()),
        )


@dataclass(frozen=True)
class Precedencia:
    """Decisión explícita del dueño de la política: desde `desde`, prevalece la versión `prevalece`."""

    prevalece: str
    desde: date
    aprobada_por: tuple[str, ...] = ()

    @classmethod
    def desde_dict(cls, d: dict[str, Any] | None) -> "Precedencia | None":
        if not d:
            return None
        return cls(
            prevalece=d["prevalece"],
            desde=date.fromisoformat(d["desde"]),
            aprobada_por=tuple(d.get("aprobada_por") or ()),
        )


@dataclass
class Promocion:
    codigo: str
    nombre: str
    versiones: list[VersionPolitica] = field(default_factory=list)
    precedencia: Precedencia | None = None


class Registro:
    def __init__(self, promociones: dict[str, Promocion]):
        self.promociones = promociones

    # ---------- carga ----------
    @classmethod
    def desde_dict(cls, data: dict[str, Any]) -> "Registro":
        promos: dict[str, Promocion] = {}
        for codigo, p in data["promociones"].items():
            promos[codigo] = Promocion(
                codigo=codigo,
                nombre=p.get("nombre", codigo),
                versiones=[VersionPolitica.desde_dict(codigo, v) for v in p["versiones"]],
                precedencia=Precedencia.desde_dict(p.get("precedencia")),
            )
        return cls(promos)

    @classmethod
    def desde_json(cls, ruta: str | Path) -> "Registro":
        with open(ruta, encoding="utf-8") as f:
            return cls.desde_dict(json.load(f))

    # ---------- consultas ----------
    def existe(self, codigo: str) -> bool:
        return codigo in self.promociones

    def version(self, codigo: str, politica_id: str) -> VersionPolitica | None:
        for v in self.promociones[codigo].versiones:
            if v.id == politica_id:
                return v
        return None

    def vigentes(self, codigo: str, dia: date, tienda_id: str | None = None) -> list[VersionPolitica]:
        return [
            v
            for v in self.promociones[codigo].versiones
            if v.vigente_en(dia) and (tienda_id is None or v.cubre_tienda(tienda_id))
        ]

    def precedencia_aplicable(self, codigo: str, dia: date) -> Precedencia | None:
        p = self.promociones[codigo].precedencia
        if p and p.desde <= dia:
            return p
        return None

    # ---------- linter ----------
    def conflictos(self, codigo: str | None = None) -> list[dict[str, Any]]:
        """Detecta pares de versiones con vigencia solapada y sin precedencia que las resuelva."""
        hallazgos: list[dict[str, Any]] = []
        codigos = [codigo] if codigo else list(self.promociones)
        for c in codigos:
            promo = self.promociones[c]
            vs = promo.versiones
            for i in range(len(vs)):
                for j in range(i + 1, len(vs)):
                    h = _conflicto_par(vs[i], vs[j], promo.precedencia)
                    if h:
                        hallazgos.append(h)
        return hallazgos

    def validar_candidata(self, candidata: VersionPolitica) -> list[dict[str, Any]]:
        """Revisa una versión nueva ANTES de publicarla, contra las versiones existentes."""
        promo = self.promociones.get(candidata.promo)
        if not promo:
            return []
        out = []
        for v in promo.versiones:
            if v.id == candidata.id:
                continue
            h = _conflicto_par(v, candidata, promo.precedencia)
            if h:
                out.append(h)
        return out


def _conflicto_par(a: VersionPolitica, b: VersionPolitica, prec: Precedencia | None) -> dict[str, Any] | None:
    inicio = max(a.vigente_desde, b.vigente_desde)
    fin = min(a.vigente_hasta, b.vigente_hasta)
    if inicio > fin:
        return None  # no se solapan
    if a.tiendas is not None and b.tiendas is not None and not set(a.tiendas) & set(b.tiendas):
        return None  # se solapan en fechas pero no en tiendas
    resuelta_por_precedencia = prec is not None and prec.prevalece in (a.id, b.id)
    if resuelta_por_precedencia and prec.desde <= inicio:
        return None
    fin_sin_resolver = fin
    if resuelta_por_precedencia and prec.desde <= fin:
        fin_sin_resolver = prec.desde - timedelta(days=1)
    return {
        "promocion": a.promo,
        "versiones": [a.id, b.id],
        "ventana_sin_precedencia": {"desde": inicio.isoformat(), "hasta": fin_sin_resolver.isoformat()},
        "severidad": "BLOQUEANTE",
        "mensaje": (
            f"{a.id} v{a.version} y {b.id} v{b.version} están vigentes a la vez entre "
            f"{inicio.isoformat()} y {fin_sin_resolver.isoformat()} y ningún registro define cuál prevalece. "
            "El dueño de la política debe aprobar una precedencia (comercial + operaciones, E09)."
        ),
    }
