"""Pruebas adicionales: matices del motor, gobierno de compensaciones, idempotencia y linter."""
from conftest import compra

MARZO_20 = "2026-03-20T10:00:00-05:00"


def test_versiones_coinciden_entonces_es_determinable(client):
    """Cliente activo con dos bebidas calientes: ambas versiones dicen sí. No hay ambigüedad que importe."""
    d = client.post("/v1/decisiones", json=compra(request_id="REQ-COINC-01", fecha_hora=MARZO_20,
                                                  cliente_activo=True)).json()
    assert d["resultado"] == "ACEPTA"
    assert d["razon_codigo"] == "VERSIONES_COINCIDEN"


def test_te_solo_cuenta_en_pol02_genera_conflicto(client):
    items = [{"sku": "CAPUCHINO", "categoria": "bebida_caliente", "precio": 9000},
             {"sku": "TE_VERDE", "categoria": "te", "precio": 5000}]
    d = client.post("/v1/decisiones", json=compra(request_id="REQ-TE-01", fecha_hora=MARZO_20,
                                                  cliente_activo=True, items=items)).json()
    assert d["resultado"] == "INDETERMINADO"
    assert {e["politica"]: e["aplica"] for e in d["evaluacion_por_version"]} == {"POL-01": False, "POL-02": True}


def test_dato_faltante_no_se_adivina(client):
    """Como 'Sin dato' en T005/T009: si no se sabe si el cliente es activo y eso cambia el resultado."""
    d = client.post("/v1/decisiones", json=compra(request_id="REQ-FALTA-01", fecha_hora=MARZO_20,
                                                  cliente_activo=None)).json()
    assert d["resultado"] == "INDETERMINADO"
    assert d["razon_codigo"] == "DATO_FALTANTE"


def test_promocion_mostrada_antes_de_publicarse_genera_alerta(client):
    """Reproduce T001: el 12 de marzo la app mostró POL-02, que se publicó el 15."""
    d = client.post("/v1/decisiones", json=compra(request_id="REQ-T001-01", fecha_hora="2026-03-12T09:00:00-05:00",
                                                  canal="APP",
                                                  promocion_mostrada={"politica": "POL-02", "version": 2})).json()
    assert d["resultado"] == "ACEPTA"                      # decide con la regla vigente (POL-01)
    assert d["alertas"][0]["codigo"] == "PROMOCION_MOSTRADA_NO_VIGENTE"


def test_fuera_de_vigencia_rechaza(client):
    d = client.post("/v1/decisiones", json=compra(request_id="REQ-ABRIL-01", fecha_hora="2026-04-02T10:00:00-05:00")).json()
    assert d["resultado"] == "RECHAZA" and d["razon_codigo"] == "SIN_POLITICA_VIGENTE"


def test_precedencia_aprobada_resuelve_el_conflicto(client_con_precedencia):
    """Cuando el dueño define que POL-02 prevalece, el mismo caso deja de ser INDETERMINADO."""
    d = client_con_precedencia.post("/v1/decisiones", json=compra(request_id="REQ-PREC-01", fecha_hora=MARZO_20)).json()
    assert d["resultado"] == "RECHAZA"
    assert d["razon_codigo"] == "PRECEDENCIA_DEFINIDA"
    assert client_con_precedencia.get("/v1/politicas/conflictos").json()["total"] == 0


def test_compensacion_nunca_se_ejecuta_sola_y_requiere_rol(client):
    body = compra(request_id="REQ-COMP-01", fecha_hora=MARZO_20,
                  compensacion_solicitada={"monto": 15000, "motivo": "La caja no reconoció el beneficio de la app"})
    d = client.post("/v1/decisiones", json=body).json()
    assert d["compensacion"]["estado"] == "PENDIENTE_APROBACION_HUMANA"
    assert d["compensacion"]["ejecutada"] is False
    assert d["requiere_humano"] is True
    url = f"/v1/decisiones/{d['decision_id']}/compensacion/aprobacion"
    ap = {"aprobador": "sup.servicio.01", "aprobada": True, "nota": "Revisado con recibo"}
    assert client.post(url, json=ap).status_code == 403                       # sin rol
    assert client.post(url, json=ap, headers={"X-Rol": "agente"}).status_code == 403
    ok = client.post(url, json=ap, headers={"X-Rol": "supervisor_servicio"})
    assert ok.status_code == 200
    assert ok.json()["compensacion"]["estado"] == "APROBADA_PENDIENTE_EJECUCION"
    assert client.post(url, json=ap, headers={"X-Rol": "supervisor_servicio"}).json()["error"]["codigo"] == "COMPENSACION_YA_RESUELTA"


def test_idempotencia_reenvio_no_duplica(client):
    """INC-03: un reenvío por pérdida de confirmación no debe crear una segunda decisión."""
    b = compra(request_id="REQ-IDEM-01")
    r1, r2 = client.post("/v1/decisiones", json=b), client.post("/v1/decisiones", json=b)
    assert r1.status_code == 201 and r2.status_code == 200
    assert r2.headers["Idempotent-Replay"] == "true"
    assert r1.json()["decision_id"] == r2.json()["decision_id"]
    assert client.get("/v1/metricas").json()["decisiones_totales"] == 1
    b["cliente_activo"] = True
    r3 = client.post("/v1/decisiones", json=b)
    assert r3.status_code == 409 and r3.json()["error"]["codigo"] == "IDEMPOTENCIA_CONFLICTO"


def test_objecion_abre_revision_humana_con_plazo(client):
    d = client.post("/v1/decisiones", json=compra(request_id="REQ-OBJ-01")).json()
    o = client.post(f"/v1/decisiones/{d['decision_id']}/objeciones", json={"motivo": "No me aplicaron el descuento"})
    assert o.status_code == 201 and o.json()["plazo_respuesta_horas"] == 48
    assert client.get(f"/v1/decisiones/{d['decision_id']}").json()["estado"] == "EN_REVISION_HUMANA"
    assert client.get("/v1/metricas").json()["tasa_objecion"]["valor"] == 1.0


def test_decision_inexistente_404_con_formato_de_error(client):
    r = client.get("/v1/decisiones/DEC-NOEXISTE")
    assert r.status_code == 404 and r.json()["error"]["codigo"] == "DECISION_NO_EXISTE"


def test_linter_bloquea_publicar_version_solapada(client):
    candidata = {"promo": "CAFE2", "id": "POL-03", "version": 3, "publicada": "2026-03-25",
                 "vigente_desde": "2026-03-25", "vigente_hasta": "2026-04-30",
                 "categorias_elegibles": ["bebida_caliente"], "descuento_segunda": 0.3,
                 "requiere_cliente_activo": False, "aprobaciones": ["comercial"]}
    r = client.post("/v1/politicas/validar", json=candidata).json()
    assert r["publicable"] is False
    assert len(r["conflictos"]) == 2                      # choca con POL-01 y con POL-02
    assert r["aprobaciones_faltantes"] == ["operaciones"]


def test_metricas_reportan_indicadores(client):
    client.post("/v1/decisiones", json=compra(request_id="REQ-M-01"))
    client.post("/v1/decisiones", json=compra(request_id="REQ-M-02", fecha_hora=MARZO_20))
    m = client.get("/v1/metricas").json()
    assert m["decisiones_totales"] == 2
    assert m["tasa_indeterminacion"]["valor"] == 0.5
    assert m["defectos_politica_abiertos"] == 1
