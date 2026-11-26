# Sello Origen: prototipo funcional

![Pruebas](https://github.com/MarlioCharryECI/TDSE-ProyectoFinal-CafeOrigen/actions/workflows/pruebas.yml/badge.svg)

**Estudiante:** Marlio Charry · **Variación:** A · Confianza
**Curso:** Transformación Digital y Sistemas Empresariales · Proyecto final Café Origen (caso ficticio)

## Inicio rápido

```bash
pip install -r requirements.txt
python -m pytest -v
python -m uvicorn app.main:app --port 8000   # y luego: python demo.py
```

## Entregables del proyecto

- Informe principal (máx. 12 páginas): [`MarlioCharry_VarA_Informe.pdf`](MarlioCharry_VarA_Informe.pdf)
- Documento ejecutivo (1 página): [`MarlioCharry_VarA_Ejecutivo.pdf`](MarlioCharry_VarA_Ejecutivo.pdf)
- Archivo de costos e indicadores (Excel): [`MarlioCharry_VarA_Costos_Indicadores.xlsx`](MarlioCharry_VarA_Costos_Indicadores.xlsx)
- Código, datos y pruebas: [este repositorio](https://github.com/MarlioCharryECI/TDSE-ProyectoFinal-CafeOrigen) ([`app/`](app/), [`data/`](data/), [`tests/`](tests/))
- Video de 2 a 4 minutos (MP4)

> Todos los datos son ficticios y salen del expediente (E07) y de la hoja `Reglas` de `05_Datos_Cafe_Origen.xlsx`.
> Lo que no consta en el expediente está marcado como **supuesto** en `data/politicas.json`.

## Qué demuestra

Café Origen no puede probar qué regla aplicó en cada decisión, ni por qué: POL-01 y POL-02 de CAFÉ2
circulan a la vez sin precedencia (E07), y la app y la caja se actualizan a destiempo (E04, INC-01).
Este prototipo muestra la capacidad central de la propuesta:

| Capacidad | Qué hace | Evidencia del caso |
|---|---|---|
| **Motor de tres salidas** | `ACEPTA`, `RECHAZA` o `INDETERMINADO`. Si la política no permite decidir, el sistema no adivina | E07, variación A |
| **Recibo explicable** | Regla y versión usadas, razón en lenguaje claro, datos usados, `request_id`, `trace_id` y cómo objetar | Variación A ("clientes desconocen la razón") |
| **Compensación con humano** | Una compensación en dinero solo se recomienda; la aprueba un rol autorizado | Variación A, E09 |
| **Linter de políticas** | Detecta versiones solapadas sin precedencia y bloquea publicar versiones nuevas en conflicto | E04, E07 |
| **Defectos de política** | Cada `INDETERMINADO` por conflicto se reporta al dueño de la política | E04 (no hay dueño) |
| **Promesa firmada** | Lo que la app muestra va firmado (Ed25519). La caja lo verifica **sin conexión**, solo con la llave pública | INC-01, E06 |
| **Idempotencia** | El mismo `request_id` reenviado no crea duplicados | INC-03 |
| **Indicadores en vivo** | Tasa de objeción, coherencia canal–caja y tasa de indeterminación | Indicadores del informe |

Las decisiones usan **reglas deterministas, no IA**: la misma entrada da siempre la misma salida, y por eso
se puede auditar. La justificación está en la sección 3 del informe.

## Requisitos

- Python 3.10 o superior
- Dependencias en `requirements.txt`: FastAPI, Uvicorn, Pydantic, cryptography, httpx y pytest

## Instalación

```bash
git clone https://github.com/MarlioCharryECI/TDSE-ProyectoFinal-CafeOrigen
cd TDSE-ProyectoFinal-CafeOrigen
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Ejecución

```bash
python -m uvicorn app.main:app --port 8000
```

- Documentación interactiva (OpenAPI/Swagger): http://localhost:8000/docs
- Contrato exportado: `docs/openapi.json`
- La primera vez se crean `llaves/privada.pem` y `llaves/publica.pem`. Son **solo para desarrollo** y no se entregan.

### Demostración guiada (la del video)

Con el servidor corriendo, en otra terminal:

```bash
python demo.py
```

Recorre en orden: caso válido, entrada inválida, conflicto POL-01/POL-02 con compensación pendiente,
linter, promesa firmada, verificación, QR alterado e indicadores.

### Verificador de tienda sin conexión

No llama al servidor: solo usa la llave pública y un archivo local de canjes.

```bash
python verificador_tienda.py --token <TOKEN> --tienda T03 --fecha 2026-03-10T11:00:00
```

## Pruebas

```bash
python -m pytest -v
```

Resultado: **28 pruebas, todas pasan.**

### Las tres que exige la guía (`tests/test_1_obligatorias.py`)

| Prueba | Entrada | Resultado esperado |
|---|---|---|
| **Caso válido** | 10 de marzo, dos bebidas calientes ($9.000 y $6.000), tienda T01 | `201`, `ACEPTA`, regla `POL-01 v1`, descuento $1.200 |
| **Entrada inválida** (6 variantes) | Falta `tienda_id`, tienda `T99`, fecha mal escrita, sin productos, precio negativo, campo extra | `422`, `ENTRADA_INVALIDA` con `request_id`, `trace_id` y detalle por campo. No se crea ninguna decisión |
| **Conflicto del caso** | 20 de marzo, cliente **no** activo, dos bebidas calientes | `201`, `INDETERMINADO`, `CONFLICTO_VERSIONES_SIN_PRECEDENCIA`: POL-01 dice sí, POL-02 dice no. Va a revisión humana y se registra el defecto |

### Complementarias

- Versiones que coinciden: el conflicto solo importa cuando cambia el resultado.
- El té solo cuenta en POL-02, lo que genera un conflicto inverso.
- Dato faltante (`cliente_activo = null`, como "Sin dato" en T005/T009) da `INDETERMINADO`.
- La promoción mostrada antes de publicarse (reproduce T001) genera una alerta.
- Fuera de vigencia da `RECHAZA`.
- Con precedencia aprobada, el mismo caso conflictivo queda resuelto.
- Una compensación nunca se ejecuta sola: `403` sin el rol, `200` con `X-Rol: supervisor_servicio`, y no se aprueba dos veces.
- Idempotencia: un reenvío devuelve la misma decisión (`200`, `Idempotent-Replay`); el mismo `request_id` con otro contenido da `409`.
- Una objeción abre revisión humana con plazo de 48 h.
- El linter bloquea publicar una POL-03 solapada sin aprobación de operaciones.
- Promesas: válida, alterada (firma inválida), canje doble (revisión humana), otra tienda, vencida, no cruza el inicio del conflicto, no se firma durante un conflicto, y "nadie firma lo que no tiene dueño" (POL-02 sin aprobaciones).
- El verificador de tienda funciona como proceso aparte, solo con la llave pública.

## Endpoints

| Método | Ruta | Uso |
|---|---|---|
| POST | `/v1/decisiones` | Evalúa un beneficio y devuelve decisión + recibo |
| GET | `/v1/decisiones/{id}` | Consulta el recibo |
| POST | `/v1/decisiones/{id}/objeciones` | El cliente objeta y se abre revisión humana |
| POST | `/v1/decisiones/{id}/compensacion/aprobacion` | Un humano con rol aprueba o rechaza la compensación |
| GET | `/v1/politicas` | Registro único de políticas |
| GET | `/v1/politicas/conflictos` | Linter de conflictos |
| POST | `/v1/politicas/validar` | Revisa una versión antes de publicarla |
| GET | `/v1/politicas/defectos` | Defectos detectados por decisiones `INDETERMINADO` |
| POST | `/v1/promesas` | Emite una promesa firmada |
| POST | `/v1/promesas/verificar` | Verifica una promesa con la llave pública |
| GET | `/v1/promesas/llave-publica` | Llave pública para instalar en las tiendas |
| GET | `/v1/metricas` | Indicadores del piloto |
| GET | `/v1/salud` | Estado del servicio |

### Ejemplo: `POST /v1/decisiones`

```json
{
  "request_id": "REQ-DEMO-001",
  "tienda_id": "T01",
  "canal": "POS",
  "fecha_hora": "2026-03-20T10:00:00-05:00",
  "cliente_ref": "CLI-0001",
  "cliente_activo": false,
  "codigo_promo": "CAFE2",
  "items": [
    {"sku": "CAPUCHINO", "categoria": "bebida_caliente", "precio": 9000},
    {"sku": "AMERICANO", "categoria": "bebida_caliente", "precio": 6000}
  ],
  "promocion_mostrada": {"politica": "POL-02", "version": 2},
  "compensacion_solicitada": {"monto": 15000, "motivo": "La caja no reconoció el beneficio"}
}
```

Respuesta (resumida): `resultado: INDETERMINADO`, `razon_codigo: CONFLICTO_VERSIONES_SIN_PRECEDENCIA`,
`evaluacion_por_version` (POL-01 aplica, POL-02 no), `requiere_humano: true`,
`compensacion.estado: PENDIENTE_APROBACION_HUMANA`, `compensacion.ejecutada: false` y `como_objetar`.

### Formato de errores

Todos los errores tienen la misma forma y nunca exponen el detalle interno:

```json
{"request_id": "...", "trace_id": "tr-...", "error": {"codigo": "ENTRADA_INVALIDA", "mensaje": "...", "detalles": [...]}}
```

Códigos: `ENTRADA_INVALIDA` (422), `ROL_NO_AUTORIZADO` (403), `DECISION_NO_EXISTE` (404),
`PROMOCION_DESCONOCIDA` (404), `IDEMPOTENCIA_CONFLICTO` (409), `POLITICA_EN_CONFLICTO` (409),
`POLITICA_SIN_APROBACION` (409), `SIN_POLITICA_VIGENTE` (409), `COMPENSACION_YA_RESUELTA` (409),
`SIN_COMPENSACION` (409) y `ERROR_INTERNO` (500, registrado con `trace_id`).

## Supuestos (no son hechos del expediente)

1. POL-02 hereda de POL-01 el descuento del 20 % y el vencimiento del 31 de marzo; E07 no lo dice explícitamente.
2. El 20 % se aplica una vez por transacción, a la más barata de las dos bebidas elegibles más caras.
3. POL-01 figura como aprobada por comercial y operaciones **solo para poder demostrar la firma**. POL-02 figura sin aprobaciones porque no consta acta (E07).
4. Los precios y los clientes son inventados para las pruebas.
5. `X-Rol` simplifica la autenticación. En producción se usaría OAuth 2.0 / OIDC con roles del directorio corporativo.
6. Las fechas sin zona horaria se interpretan en hora de Bogotá (UTC-5).

## Observabilidad y manejo de fallas

- Cada respuesta lleva `X-Trace-ID` (se propaga si el cliente lo envía).
- Logs estructurados en JSON por solicitud (ruta, estado, latencia en ms) y por decisión (resultado, razón).
- Bitácora de auditoría en memoria: decisiones, objeciones, aprobaciones, emisiones y verificaciones.
- Se guarda la **entrada completa** de cada decisión, para poder re-ejecutarla y auditarla más adelante (el piloto original no lo hacía).
- Idempotencia por `request_id`: un reintento seguro devuelve la misma respuesta.
- Los errores inesperados devuelven `500` genérico con `trace_id`, sin stack.

## Limitaciones del prototipo

- El almacenamiento es en memoria y se pierde al reiniciar.
- No hay integración real con POS, CRM ni ERP: la "ejecución" de una compensación aprobada queda como siguiente paso.
- El registro de canjes de cada tienda es local. La sincronización al reconectar se describe en el informe, pero no está implementada.
- La revocación de llaves solo se modela con `kid`.

## Diseño de despliegue en nube (no implementado)

- **API:** contenedor en un servicio administrado (por ejemplo AWS App Runner o ECS Fargate) detrás de un API Gateway con autenticación y límite de solicitudes.
- **Datos:** base relacional administrada (por ejemplo Amazon RDS PostgreSQL) para el registro de políticas, las decisiones, los recibos y la auditoría; respaldos automáticos y réplica para recuperación.
- **Llaves:** la privada vive en AWS KMS con una llave asimétrica Ed25519 o ECDSA. Firma solo el servicio, con permiso del rol del dueño de la política. La pública y la lista de revocación se distribuyen a las tiendas.
- **Tienda:** el verificador corre como aplicación web sin conexión (PWA) en una tablet de caja, con la llave pública y los canjes locales. Al reconectar, sincroniza por cola (por ejemplo SQS) con idempotencia por `pid`.
- **Observabilidad:** logs y métricas en CloudWatch y trazas con el `trace_id`. Alarmas sobre la tasa de `INDETERMINADO`, los errores 5xx y la latencia p95.
- **Datos personales (Ley 1581 de 2012):** solo seudónimos con hash y sal; no se crea una base de clientes nueva (E09).

## Estructura

```
TDSE-ProyectoFinal-CafeOrigen/
├── app/
│   ├── main.py          API, errores, trazas, endpoints
│   ├── modelos.py       contratos de entrada (Pydantic)
│   ├── motor.py         motor de tres salidas y explicaciones
│   ├── politicas.py     registro versionado y linter
│   ├── promesas.py      firma y verificación Ed25519
│   └── almacen.py       memoria, idempotencia, auditoría, métricas
├── data/
│   ├── politicas.json   POL-01 y POL-02 (E07) con supuestos marcados
│   └── transacciones_muestra.csv   muestra del Excel (12 registros, no representativa)
├── docs/openapi.json    contrato de la API
├── tests/               28 pruebas
├── demo.py              demostración para el video
├── verificador_tienda.py   verificador sin conexión
├── requirements.txt
├── .github/workflows/pruebas.yml   integración continua (pytest en cada cambio)
├── MarlioCharry_VarA_Informe.pdf
├── MarlioCharry_VarA_Ejecutivo.pdf
└── MarlioCharry_VarA_Costos_Indicadores.xlsx
```

## Uso de IA

Ver la declaración de uso de IA en el informe principal.
