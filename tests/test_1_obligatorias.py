"""Las tres pruebas que exige la guía: caso válido, entrada inválida y conflicto del caso."""
import pytest

from conftest import compra


def test_caso_valido_acepta_con_pol01(client):
    """10 de marzo: solo POL-01 está vigente. Dos bebidas calientes -> ACEPTA con 20 % en la segunda."""
    r = client.post("/v1/decisiones", json=compra(request_id="REQ-VALIDO-01"))
    assert r.status_code == 201
    d = r.json()
    assert d["resultado"] == "ACEPTA"
    assert d["razon_codigo"] == "REGLA_UNICA"
    assert d["reglas_aplicadas"][0]["politica"] == "POL-01"   # fuente / regla usada
    assert d["descuento_cop"] == 1200                         # 20 % de $6.000
    assert d["request_id"] == "REQ-VALIDO-01"                 # identificador de solicitud
    assert d["decision_id"].startswith("DEC-")
    assert "POL-01" in d["explicacion"]
    assert d["requiere_humano"] is False
    assert r.headers["X-Trace-ID"]
    # el recibo se puede consultar después
    assert client.get(f"/v1/decisiones/{d['decision_id']}").json()["resultado"] == "ACEPTA"


@pytest.mark.parametrize("cambio, campo", [
    ({"tienda_id": None}, "tienda_id"),
    ({"tienda_id": "T99"}, "tienda_id"),                  # solo existen T01..T65
    ({"fecha_hora": "20-03-2026"}, "fecha_hora"),
    ({"items": []}, "items"),
    ({"items": [{"sku": "X", "categoria": "bebida_caliente", "precio": -5}]}, "items.0.precio"),
    ({"campo_extra": "x"}, "campo_extra"),
])
def test_entrada_invalida_devuelve_422_sin_crear_decision(client, cambio, campo):
    body = compra(request_id="REQ-INVALIDO-01", **cambio)
    if cambio.get("tienda_id", "") is None:
        body.pop("tienda_id")
    r = client.post("/v1/decisiones", json=body)
    assert r.status_code == 422
    e = r.json()
    assert e["error"]["codigo"] == "ENTRADA_INVALIDA"
    assert e["request_id"] == "REQ-INVALIDO-01"
    assert e["trace_id"]
    assert any(campo in det["campo"] for det in e["error"]["detalles"])
    assert client.get("/v1/metricas").json()["decisiones_totales"] == 0


def test_conflicto_pol01_vs_pol02_es_indeterminado(client):
    """20 de marzo, cliente NO activo, dos bebidas calientes: POL-01 dice sí, POL-02 dice no (E07).
    Sin precedencia, el sistema no adivina: INDETERMINADO, revisión humana y defecto al dueño."""
    r = client.post("/v1/decisiones", json=compra(request_id="REQ-CONFLICTO-01", fecha_hora="2026-03-20T10:00:00-05:00"))
    assert r.status_code == 201
    d = r.json()
    assert d["resultado"] == "INDETERMINADO"
    assert d["razon_codigo"] == "CONFLICTO_VERSIONES_SIN_PRECEDENCIA"
    assert d["requiere_humano"] is True
    assert d["estado"] == "EN_REVISION_HUMANA"
    assert d["descuento_cop"] == 0
    por_version = {e["politica"]: e["aplica"] for e in d["evaluacion_por_version"]}
    assert por_version == {"POL-01": True, "POL-02": False}
    defectos = client.get("/v1/politicas/defectos").json()
    assert defectos["total"] == 1 and defectos["defectos"][0]["decision_id"] == d["decision_id"]
