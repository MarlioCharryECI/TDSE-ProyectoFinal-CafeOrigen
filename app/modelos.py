"""Contratos de entrada y salida de la API (validados con Pydantic)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ZONA_BOGOTA = timezone(timedelta(hours=-5), "America/Bogota")
PATRON_TIENDA = r"^T(0[1-9]|[1-5][0-9]|6[0-5])$"  # T01..T65
PATRON_REQUEST = r"^[A-Za-z0-9._:-]{6,64}$"


def a_bogota(v: datetime) -> datetime:
    """Fechas sin zona horaria se interpretan en hora de Bogotá (UTC-5, sin horario de verano)."""
    if v.tzinfo is None:
        return v.replace(tzinfo=ZONA_BOGOTA)
    return v.astimezone(ZONA_BOGOTA)


class Categoria(str, Enum):
    bebida_caliente = "bebida_caliente"
    te = "te"
    bebida_fria = "bebida_fria"
    alimento = "alimento"


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(min_length=1, max_length=40, examples=["CAPUCHINO"])
    categoria: Categoria
    precio: int = Field(gt=0, le=1_000_000, description="Precio unitario en COP")


class PoliticaRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    politica: str = Field(pattern=r"^POL-\d{2}$")
    version: int | None = Field(default=None, ge=1)


class CompensacionSolicitada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    monto: int = Field(gt=0, le=5_000_000, description="COP")
    motivo: str = Field(min_length=3, max_length=300)


class SolicitudDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(pattern=PATRON_REQUEST, description="Clave de idempotencia definida por el cliente")
    tienda_id: str = Field(pattern=PATRON_TIENDA, examples=["T01"])
    canal: Literal["APP", "POS", "WEB", "SERVICIO"]
    fecha_hora: datetime
    cliente_ref: str = Field(min_length=3, max_length=64, description="Seudónimo del cliente, nunca datos personales")
    cliente_activo: bool | None = Field(
        default=None, description="¿Cliente activo del programa? null = dato desconocido"
    )
    codigo_promo: str = Field(min_length=2, max_length=20, examples=["CAFE2"])
    items: list[Item] = Field(min_length=1, max_length=50)
    promocion_mostrada: PoliticaRef | None = Field(
        default=None, description="Qué versión le mostró el canal al cliente (para medir coherencia)"
    )
    compensacion_solicitada: CompensacionSolicitada | None = None

    @field_validator("fecha_hora")
    @classmethod
    def _zona(cls, v: datetime) -> datetime:
        return a_bogota(v)


class SolicitudObjecion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    motivo: str = Field(min_length=5, max_length=500)
    canal: Literal["APP", "POS", "WEB", "SERVICIO"] = "APP"


class SolicitudAprobacion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    aprobador: str = Field(min_length=3, max_length=64)
    aprobada: bool
    nota: str = Field(default="", max_length=300)


class SolicitudPromesa(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(pattern=PATRON_REQUEST)
    codigo_promo: str = Field(min_length=2, max_length=20)
    cliente_ref: str = Field(min_length=3, max_length=64)
    fecha_hora: datetime = Field(description="Momento de emisión")
    tienda_id: str | None = Field(default=None, pattern=PATRON_TIENDA, description="Opcional: restringe a una tienda")
    horas_validez: int = Field(default=12, ge=1, le=72)

    @field_validator("fecha_hora")
    @classmethod
    def _zona(cls, v: datetime) -> datetime:
        return a_bogota(v)


class SolicitudVerificacion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=10, max_length=4000)
    tienda_id: str = Field(pattern=PATRON_TIENDA)
    fecha_hora: datetime = Field(description="Reloj de la caja")
    registrar_canje: bool = True

    @field_validator("fecha_hora")
    @classmethod
    def _zona(cls, v: datetime) -> datetime:
        return a_bogota(v)


class CandidataPolitica(BaseModel):
    """Versión que se quiere publicar; el linter la revisa antes de publicarla."""

    model_config = ConfigDict(extra="forbid")
    promo: str
    id: str = Field(pattern=r"^POL-\d{2}$")
    version: int = Field(ge=1)
    publicada: str
    vigente_desde: str
    vigente_hasta: str
    categorias_elegibles: list[Categoria] = Field(min_length=1)
    minimo_items: int = Field(default=2, ge=1)
    descuento_segunda: float = Field(gt=0, le=1)
    requiere_cliente_activo: bool
    tiendas: list[str] | Literal["TODAS"] = "TODAS"
    aprobaciones: list[str] = []
