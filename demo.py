"""Demostración guiada para el video. Requiere el servidor corriendo:
    python -m uvicorn app.main:app --port 8000
y luego:
    python demo.py            (todos los casos seguidos)
    python demo.py --pausa    (espera Enter antes de cada caso)
"""
import json
import sys

import httpx

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
URL = ARGS[0] if ARGS else "http://localhost:8000"
PAUSA = "--pausa" in sys.argv
ITEMS = [{"sku": "CAPUCHINO", "categoria": "bebida_caliente", "precio": 9000},
         {"sku": "AMERICANO", "categoria": "bebida_caliente", "precio": 6000}]


def caso(titulo, metodo, ruta, body=None, campos=None, headers=None):
    if PAUSA:
        input(f"\n[Enter] {titulo} ")
    print("\n" + "=" * 78 + f"\n{titulo}\n" + "=" * 78)
    r = httpx.request(metodo, URL + ruta, json=body, headers=headers, timeout=10)
    d = r.json()
    print(f"HTTP {r.status_code}  trace_id={r.headers.get('X-Trace-ID')}")
    mostrar = {k: d.get(k) for k in campos} if campos else d
    print(json.dumps(mostrar, ensure_ascii=False, indent=2))
    return d


def base(rid, **c):
    b = {"request_id": rid, "tienda_id": "T01", "canal": "POS", "fecha_hora": "2026-03-10T10:00:00-05:00",
         "cliente_ref": "CLI-0001", "cliente_activo": False, "codigo_promo": "CAFE2", "items": ITEMS}
    b.update(c)
    return b


if __name__ == "__main__":
    sufijo = httpx.get(URL + "/v1/metricas").json()["decisiones_totales"]  # request_id nuevos en cada corrida
    CAMPOS = ["decision_id", "request_id", "resultado", "razon_codigo", "explicacion", "reglas_aplicadas",
              "descuento_cop", "requiere_humano", "alertas"]

    caso("1. CASO VÁLIDO: 10 de marzo, dos bebidas calientes (solo POL-01 vigente)",
         "POST", "/v1/decisiones", base(f"REQ-VID-{sufijo}-1"), CAMPOS)

    caso("2. ENTRADA INVÁLIDA: tienda T99, fecha mal escrita, sin productos",
         "POST", "/v1/decisiones",
         {"request_id": f"REQ-VID-{sufijo}-2", "tienda_id": "T99", "canal": "POS", "fecha_hora": "ayer",
          "cliente_ref": "CLI-0001", "codigo_promo": "CAFE2", "items": []})

    d = caso("3. CONFLICTO DEL CASO: 20 de marzo, cliente NO activo. POL-01 dice sí, POL-02 dice no",
             "POST", "/v1/decisiones",
             base(f"REQ-VID-{sufijo}-3", fecha_hora="2026-03-20T10:00:00-05:00",
                  compensacion_solicitada={"monto": 15000, "motivo": "La caja no reconoció el beneficio de la app"}),
             CAMPOS + ["evaluacion_por_version", "compensacion"])

    caso("4. LINTER: el sistema reporta el defecto de política a su dueño", "GET", "/v1/politicas/conflictos")

    p = caso("5. PROMESA FIRMADA: la app emite el beneficio del 10 de marzo", "POST", "/v1/promesas",
             {"request_id": f"REQ-VID-{sufijo}-5", "codigo_promo": "CAFE2", "cliente_ref": "CLI-0001",
              "fecha_hora": "2026-03-10T08:00:00-05:00"}, ["promesa_id", "explicacion"])
    token = p["token"]
    caso("6. LA CAJA VERIFICA LA PROMESA", "POST", "/v1/promesas/verificar",
         {"token": token, "tienda_id": "T03", "fecha_hora": "2026-03-10T11:00:00-05:00"},
         ["resultado", "motivo_codigo", "explicacion"])
    alterado = token[:-6] + ("AAAAAA" if not token.endswith("AAAAAA") else "BBBBBB")
    caso("7. ALGUIEN ALTERA EL QR", "POST", "/v1/promesas/verificar",
         {"token": alterado, "tienda_id": "T03", "fecha_hora": "2026-03-10T11:00:00-05:00"},
         ["resultado", "motivo_codigo", "explicacion"])

    caso("8. INDICADORES DEL PILOTO", "GET", "/v1/metricas")
