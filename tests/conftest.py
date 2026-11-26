import copy
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("SELLO_LLAVES", tempfile.mkdtemp(prefix="llaves_test_"))  # no toca llaves/ del proyecto

from app.main import create_app  # noqa: E402
from app.politicas import Registro  # noqa: E402
from app.promesas import Emisor  # noqa: E402

DATOS = json.loads((RAIZ / "data" / "politicas.json").read_text(encoding="utf-8"))


def _cliente(datos):
    return TestClient(create_app(Registro.desde_dict(datos), Emisor(Ed25519PrivateKey.generate())))


@pytest.fixture
def client():
    """API con el registro real del caso (POL-01 y POL-02 en conflicto, sin precedencia)."""
    return _cliente(DATOS)


@pytest.fixture
def client_con_precedencia():
    """Escenario futuro: el dueño de la política aprobó que POL-02 prevalece desde el 15 de marzo."""
    d = copy.deepcopy(DATOS)
    d["promociones"]["CAFE2"]["precedencia"] = {"prevalece": "POL-02", "desde": "2026-03-15",
                                                "aprobada_por": ["comercial", "operaciones"]}
    return _cliente(d)


def compra(**cambios):
    """Solicitud base: dos bebidas calientes en la tienda T01."""
    base = {
        "request_id": "REQ-BASE-0001",
        "tienda_id": "T01",
        "canal": "POS",
        "fecha_hora": "2026-03-10T10:00:00-05:00",
        "cliente_ref": "CLI-0001",
        "cliente_activo": False,
        "codigo_promo": "CAFE2",
        "items": [
            {"sku": "CAPUCHINO", "categoria": "bebida_caliente", "precio": 9000},
            {"sku": "AMERICANO", "categoria": "bebida_caliente", "precio": 6000},
        ],
    }
    base.update(cambios)
    return base
