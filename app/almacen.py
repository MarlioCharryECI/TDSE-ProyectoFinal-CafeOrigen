"""Almacén en memoria con idempotencia y bitácora de auditoría.

En el prototipo todo vive en memoria (se reinicia al reiniciar el servidor). En el diseño de nube
se reemplaza por una base de datos administrada con la misma interfaz.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from typing import Any


def huella(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


class ConflictoIdempotencia(Exception):
    """Mismo request_id con contenido distinto."""


class Almacen:
    def __init__(self):
        self._lock = threading.Lock()
        self.decisiones: dict[str, dict[str, Any]] = {}
        self._idem: dict[tuple[str, str], tuple[str, str]] = {}  # (tipo, request_id) -> (huella, id)
        self.promesas: dict[str, dict[str, Any]] = {}
        self.defectos: list[dict[str, Any]] = []
        self.auditoria: list[dict[str, Any]] = []

    def buscar_idempotente(self, tipo: str, request_id: str, h: str) -> str | None:
        with self._lock:
            previo = self._idem.get((tipo, request_id))
        if previo is None:
            return None
        if previo[0] != h:
            raise ConflictoIdempotencia(request_id)
        return previo[1]

    def registrar_idempotente(self, tipo: str, request_id: str, h: str, ident: str) -> None:
        with self._lock:
            self._idem[(tipo, request_id)] = (h, ident)

    def guardar_decision(self, d: dict[str, Any]) -> None:
        with self._lock:
            self.decisiones[d["decision_id"]] = d

    def auditar(self, evento: str, **datos: Any) -> None:
        with self._lock:
            self.auditoria.append({"ts": datetime.now(timezone.utc).isoformat(), "evento": evento, **datos})

    # ---------- indicadores ----------
    def metricas(self) -> dict[str, Any]:
        with self._lock:
            ds = list(self.decisiones.values())
        total = len(ds)
        por_resultado: dict[str, int] = {}
        for d in ds:
            por_resultado[d["resultado"]] = por_resultado.get(d["resultado"], 0) + 1
        objetadas = sum(1 for d in ds if d["objeciones"])
        con_mostrada = [d for d in ds if d.get("_mostrada")]
        coherentes = [d for d in con_mostrada if d["resultado"] != "INDETERMINADO" and not d["alertas"]]

        def tasa(a: int, b: int) -> float | None:
            return round(a / b, 4) if b else None

        return {
            "decisiones_totales": total,
            "por_resultado": por_resultado,
            "tasa_objecion": {"formula": "decisiones objetadas / decisiones", "valor": tasa(objetadas, total),
                              "linea_base_piloto": 0.12, "meta": 0.06},
            "coherencia_canal_caja": {
                "formula": "decisiones con promoción mostrada, determinadas y sin alertas de desajuste / decisiones con promoción mostrada",
                "valor": tasa(len(coherentes), len(con_mostrada)), "linea_base": "pendiente (medir semanas 1-2)",
                "meta": 0.95},
            "tasa_indeterminacion": {"formula": "decisiones INDETERMINADO / decisiones",
                                     "valor": tasa(por_resultado.get("INDETERMINADO", 0), total),
                                     "lectura": "debe bajar a medida que el dueño corrige las políticas"},
            "defectos_politica_abiertos": len(self.defectos),
        }
