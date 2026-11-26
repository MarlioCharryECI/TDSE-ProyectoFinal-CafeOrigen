"""Verificador de tienda SIN CONEXIÓN.

No llama al servidor: solo usa la llave pública (llaves/publica.pem) y un archivo local de canjes.
Simula la tablet de caja durante una caída de internet.

Uso:
    python verificador_tienda.py --token <TOKEN> --tienda T01 [--fecha 2026-03-10T10:00:00] [--canjes canjes_T01.json]
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from app.promesas import KID, Verificador, cargar_publica


def main() -> int:
    p = argparse.ArgumentParser(description="Verifica una promesa de Café Origen sin conexión.")
    p.add_argument("--token", required=True)
    p.add_argument("--tienda", required=True)
    p.add_argument("--fecha", default=None, help="Reloj de la caja (ISO). Por defecto: ahora.")
    p.add_argument("--llave", default="llaves/publica.pem")
    p.add_argument("--canjes", default=None, help="Archivo local de canjes (por defecto canjes_<tienda>.json)")
    a = p.parse_args()

    canjes_path = Path(a.canjes or f"canjes_{a.tienda}.json")
    canjes = set(json.loads(canjes_path.read_text())) if canjes_path.exists() else set()
    v = Verificador({KID: cargar_publica(a.llave)}, canjes)
    ahora = datetime.fromisoformat(a.fecha) if a.fecha else datetime.now()
    r = v.verificar(a.token, a.tienda, ahora)
    canjes_path.write_text(json.dumps(sorted(v.canjes)))  # se sincroniza al volver la conexión
    print(json.dumps(r.a_dict(), ensure_ascii=False, indent=2))
    return 0 if r.resultado == "VALIDA" else 1


if __name__ == "__main__":
    raise SystemExit(main())
