"""Promesas firmadas: lo que la app le muestra al cliente, la caja lo puede verificar sin conexión.

- El Emisor tiene la llave PRIVADA (en producción: KMS / gestor de secretos, custodiada por el dueño
  de la política). Solo firma versiones aprobadas y sin conflicto abierto.
- El Verificador solo necesita la llave PÚBLICA: puede correr en la tienda sin internet.

Formato del token: base64url(contenido_json) + "." + base64url(firma_ed25519)
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .modelos import ZONA_BOGOTA, a_bogota

KID = "k1"  # identificador de llave, permite rotación


def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def seudonimo(cliente_ref: str) -> str:
    """Nunca viaja el identificador del cliente: solo un hash con sal (Ley 1581 de 2012: minimización)."""
    sal = os.environ.get("SELLO_SAL", "sal-demo-no-usar-en-produccion")
    return hashlib.sha256(f"{sal}:{cliente_ref}".encode()).hexdigest()[:16]


# ---------------- llaves ----------------
def cargar_o_crear_llaves(carpeta: str | Path) -> Ed25519PrivateKey:
    """SOLO PARA DESARROLLO: guarda las llaves en disco. En nube la privada vive en KMS."""
    carpeta = Path(carpeta)
    priv_path, pub_path = carpeta / "privada.pem", carpeta / "publica.pem"
    if priv_path.exists():
        return serialization.load_pem_private_key(priv_path.read_bytes(), password=None)  # type: ignore[return-value]
    carpeta.mkdir(parents=True, exist_ok=True)
    priv = Ed25519PrivateKey.generate()
    priv_path.write_bytes(priv.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                             serialization.NoEncryption()))
    pub_path.write_bytes(priv.public_key().public_bytes(serialization.Encoding.PEM,
                                                        serialization.PublicFormat.SubjectPublicKeyInfo))
    return priv


def cargar_publica(ruta: str | Path) -> Ed25519PublicKey:
    return serialization.load_pem_public_key(Path(ruta).read_bytes())  # type: ignore[return-value]


# ---------------- emisión ----------------
class Emisor:
    def __init__(self, privada: Ed25519PrivateKey):
        self._priv = privada

    @property
    def publica(self) -> Ed25519PublicKey:
        return self._priv.public_key()

    def firmar(self, contenido: dict[str, Any]) -> str:
        cuerpo = json.dumps(contenido, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        return _b64e(cuerpo) + "." + _b64e(self._priv.sign(cuerpo))


def construir_contenido(version, cliente_ref: str, emision: datetime, hasta: datetime,
                        tienda_id: str | None) -> dict[str, Any]:
    tiendas = [tienda_id] if tienda_id else (list(version.tiendas) if version.tiendas else "TODAS")
    return {
        "pid": str(uuid.uuid4()),
        "kid": KID,
        "promo": version.promo,
        "politica": version.id,
        "version": version.version,
        "condiciones": {
            "categorias_elegibles": list(version.categorias_elegibles),
            "minimo_items": version.minimo_items,
            "descuento_segunda": version.descuento_segunda,
            "requiere_cliente_activo": version.requiere_cliente_activo,
        },
        "tiendas": tiendas,
        "cliente": seudonimo(cliente_ref),
        "emitida": emision.isoformat(),
        "valida_hasta": hasta.isoformat(),
    }


def calcular_vencimiento(version, emision: datetime, horas: int, inicio_conflicto=None) -> datetime:
    """La promesa vence lo primero que ocurra: horas pedidas, fin de vigencia o inicio de un conflicto."""
    fin_vigencia = datetime.combine(version.vigente_hasta, time(23, 59, 59), ZONA_BOGOTA)
    candidatos = [emision + timedelta(hours=horas), fin_vigencia]
    if inicio_conflicto is not None:
        candidatos.append(datetime.combine(inicio_conflicto, time(0, 0), ZONA_BOGOTA) - timedelta(seconds=1))
    return min(candidatos)


# ---------------- verificación (sin conexión) ----------------
@dataclass
class ResultadoVerificacion:
    resultado: str  # VALIDA | INVALIDA | REVISION_HUMANA
    motivo_codigo: str
    explicacion: str
    contenido: dict[str, Any] | None = None

    def a_dict(self) -> dict[str, Any]:
        return {"resultado": self.resultado, "motivo_codigo": self.motivo_codigo,
                "explicacion": self.explicacion, "contenido": self.contenido}


class Verificador:
    """Solo usa la llave pública y una lista local de canjes. Puede correr en la tablet de la tienda."""

    def __init__(self, publicas: dict[str, Ed25519PublicKey], canjes: set[str] | None = None):
        self.publicas = publicas
        self.canjes = canjes if canjes is not None else set()

    def verificar(self, token: str, tienda_id: str, ahora: datetime, registrar_canje: bool = True) -> ResultadoVerificacion:
        ahora = a_bogota(ahora)
        try:
            cuerpo_b64, firma_b64 = token.split(".")
            cuerpo, firma = _b64d(cuerpo_b64), _b64d(firma_b64)
            contenido = json.loads(cuerpo)
        except Exception:
            return ResultadoVerificacion("INVALIDA", "FORMATO_INVALIDO", "El código no tiene el formato de una promesa de Café Origen.")

        llave = self.publicas.get(contenido.get("kid", ""))
        if llave is None:
            return ResultadoVerificacion("INVALIDA", "LLAVE_DESCONOCIDA", "La promesa fue firmada con una llave que esta caja no reconoce (¿revocada o rotada?).")
        try:
            llave.verify(firma, cuerpo)
        except InvalidSignature:
            return ResultadoVerificacion("INVALIDA", "FIRMA_INVALIDA",
                                         "El sello no coincide: la promesa fue alterada o no la emitió Café Origen. No aplicar el beneficio.")

        tiendas = contenido["tiendas"]
        if tiendas != "TODAS" and tienda_id not in tiendas:
            return ResultadoVerificacion("INVALIDA", "TIENDA_FUERA_DE_ALCANCE",
                                         f"La promesa es auténtica pero no vale en la tienda {tienda_id}.", contenido)
        desde = datetime.fromisoformat(contenido["emitida"])
        hasta = datetime.fromisoformat(contenido["valida_hasta"])
        if ahora < desde or ahora > hasta:
            return ResultadoVerificacion("INVALIDA", "FUERA_DE_VIGENCIA",
                                         f"La promesa es auténtica pero solo valía entre {desde} y {hasta}.", contenido)
        if contenido["pid"] in self.canjes:
            return ResultadoVerificacion("REVISION_HUMANA", "POSIBLE_CANJE_DOBLE",
                                         "Esta promesa ya se usó. No se cobra ni se niega automáticamente: un supervisor revisa.",
                                         contenido)
        if registrar_canje:
            self.canjes.add(contenido["pid"])
        return ResultadoVerificacion("VALIDA", "FIRMA_VALIDA",
                                     f"Promesa auténtica de {contenido['politica']} v{contenido['version']}. "
                                     "Aplicar el beneficio según las condiciones incluidas.", contenido)
