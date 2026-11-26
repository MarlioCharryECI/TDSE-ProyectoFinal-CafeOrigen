"""Promesas firmadas: emisión controlada y verificación sin conexión."""
import base64
import json
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization

RAIZ = Path(__file__).resolve().parent.parent


def emitir(client, **cambios):
    body = {"request_id": "REQ-PROM-0001", "codigo_promo": "CAFE2", "cliente_ref": "CLI-0001",
            "fecha_hora": "2026-03-10T08:00:00-05:00", "horas_validez": 12}
    body.update(cambios)
    return client.post("/v1/promesas", json=body)


def verificar(client, token, tienda="T01", fecha="2026-03-10T10:00:00-05:00"):
    return client.post("/v1/promesas/verificar",
                       json={"token": token, "tienda_id": tienda, "fecha_hora": fecha}).json()


def test_promesa_valida_se_verifica(client):
    r = emitir(client)
    assert r.status_code == 201
    p = r.json()
    assert p["contenido"]["politica"] == "POL-01"
    assert "CLI-0001" not in p["token"] and "CLI-0001" not in json.dumps(p["contenido"])  # sin datos personales
    v = verificar(client, p["token"])
    assert v["resultado"] == "VALIDA" and v["motivo_codigo"] == "FIRMA_VALIDA"


def test_promesa_alterada_se_rechaza(client):
    """Alguien edita el QR para subir el descuento del 20 % al 90 %: el sello deja de coincidir."""
    token = emitir(client).json()["token"]
    cuerpo_b64, firma = token.split(".")
    contenido = json.loads(base64.urlsafe_b64decode(cuerpo_b64 + "=" * (-len(cuerpo_b64) % 4)))
    contenido["condiciones"]["descuento_segunda"] = 0.9
    falso = base64.urlsafe_b64encode(json.dumps(contenido, sort_keys=True, separators=(",", ":")).encode()).rstrip(b"=").decode()
    v = verificar(client, falso + "." + firma)
    assert v["resultado"] == "INVALIDA" and v["motivo_codigo"] == "FIRMA_INVALIDA"
    assert verificar(client, "esto-no-es.un-token")["motivo_codigo"] in {"FORMATO_INVALIDO", "LLAVE_DESCONOCIDA"}


def test_segundo_uso_va_a_revision_humana(client):
    token = emitir(client).json()["token"]
    assert verificar(client, token)["resultado"] == "VALIDA"
    v2 = verificar(client, token, tienda="T02")
    assert v2["resultado"] == "REVISION_HUMANA" and v2["motivo_codigo"] == "POSIBLE_CANJE_DOBLE"


def test_promesa_vencida_o_de_otra_tienda(client):
    token = emitir(client, request_id="REQ-PROM-T05", tienda_id="T05").json()["token"]
    assert verificar(client, token, tienda="T01")["motivo_codigo"] == "TIENDA_FUERA_DE_ALCANCE"
    assert verificar(client, token, tienda="T05", fecha="2026-03-11T10:00:00-05:00")["motivo_codigo"] == "FUERA_DE_VIGENCIA"


def test_promesa_no_cruza_el_inicio_del_conflicto(client):
    """Emitida el 14 de marzo a las 20:00 por 12 h: vence el 14 a las 23:59:59, antes de que llegue POL-02."""
    p = emitir(client, request_id="REQ-PROM-1403", fecha_hora="2026-03-14T20:00:00-05:00").json()
    assert p["contenido"]["valida_hasta"] == "2026-03-14T23:59:59-05:00"


def test_no_se_firma_durante_un_conflicto(client):
    r = emitir(client, request_id="REQ-PROM-2003", fecha_hora="2026-03-20T08:00:00-05:00")
    assert r.status_code == 409 and r.json()["error"]["codigo"] == "POLITICA_EN_CONFLICTO"


def test_nadie_firma_lo_que_no_tiene_dueno(client_con_precedencia):
    """Con precedencia, prevalece POL-02, pero POL-02 no tiene aprobación de comercial + operaciones (E09)."""
    r = emitir(client_con_precedencia, request_id="REQ-PROM-POL02", fecha_hora="2026-03-20T08:00:00-05:00")
    assert r.status_code == 409 and r.json()["error"]["codigo"] == "POLITICA_SIN_APROBACION"


def test_verificador_de_tienda_funciona_solo_con_llave_publica(client, tmp_path):
    """El CLI no llama al servidor: simula la tablet de la tienda sin internet."""
    token = emitir(client).json()["token"]
    pub = tmp_path / "publica.pem"
    pub.write_text(client.get("/v1/promesas/llave-publica").text)
    serialization.load_pem_public_key(pub.read_bytes())  # es una llave pública válida
    canjes = tmp_path / "canjes.json"
    cmd = [sys.executable, str(RAIZ / "verificador_tienda.py"), "--token", token, "--tienda", "T01",
           "--fecha", "2026-03-10T10:00:00-05:00", "--llave", str(pub), "--canjes", str(canjes)]
    r1 = subprocess.run(cmd, capture_output=True, text=True, cwd=RAIZ)
    assert r1.returncode == 0, r1.stderr
    assert json.loads(r1.stdout)["resultado"] == "VALIDA"
    r2 = subprocess.run(cmd, capture_output=True, text=True, cwd=RAIZ)
    assert json.loads(r2.stdout)["motivo_codigo"] == "POSIBLE_CANJE_DOBLE"
