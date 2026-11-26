# PLAN.md: instrucciones para Claude Code

> **Para Claude Code:** lee este archivo completo y ejecuta los pasos en orden. Es el repositorio del
> proyecto final de **Transformación Digital y Sistemas Empresariales (TDSE)** de **Marlio Charry**,
> **variación A · Confianza**, caso ficticio Café Origen. El prototipo se llama **Sello Origen**.
>
> Reglas generales:
> - **No cambies la lógica de negocio** de `app/` ni el contenido de las pruebas en `tests/`. Si una prueba falla, detente, explica la causa y propón la corrección antes de aplicarla.
> - **No inventes datos, resultados ni cifras.** Todo lo que escribas debe salir de ejecutar comandos en este repositorio.
> - **Nunca subas llaves:** la carpeta `llaves/` (contiene `privada.pem`) y los archivos `canjes_*.json` no deben quedar en git.
> - Usa comandos que funcionen en Windows y en macOS/Linux; si el sistema es Windows, usa PowerShell.
> - Pide confirmación antes de hacer `git push`.

---

## Paso 1. Ubicar y descomprimir el código

1. En la raíz del repositorio debe haber un ZIP llamado `MarlioCharry_VarA_SelloOrigen_codigo.zip`, o un nombre parecido.
2. Descomprímelo. El ZIP trae una carpeta `sello-origen/`. **Mueve su contenido a la raíz del repositorio**, de modo que `app/`, `tests/`, `data/`, `docs/`, `README.md`, `requirements.txt`, `demo.py`, `verificador_tienda.py`, `pytest.ini` y `.gitignore` queden en la raíz.
3. Borra la carpeta vacía `sello-origen/` y el ZIP: el código ya queda versionado.
4. Si el repositorio ya tenía un `README.md` o un `.gitignore` creados por GitHub, **reemplázalos** por los del ZIP. Del `.gitignore` anterior conserva solo las reglas que no choquen.

Estructura esperada al terminar:

```
app/  data/  docs/  tests/
demo.py  verificador_tienda.py  requirements.txt  pytest.ini  README.md  .gitignore  PLAN.md
```

## Paso 2. Asegurar el `.gitignore`

Verifica que `.gitignore` contenga, como mínimo:

```
llaves/
canjes_*.json
__pycache__/
*.pyc
.pytest_cache/
.venv/
venv/
.idea/
.DS_Store
```

Si `llaves/` o algún `canjes_*.json` ya estaban rastreados por git, sácalos del índice con `git rm -r --cached llaves canjes_*.json`, sin borrarlos del disco.

## Paso 3. Entorno e instalación

1. Crea un entorno virtual `.venv` en la raíz con Python 3.10 o superior.
2. Actívalo e instala las dependencias: `pip install -r requirements.txt`
3. Si la instalación falla, reporta el error exacto; no cambies versiones sin explicarlo.

## Paso 4. Verificar que todo funciona (obligatorio)

1. Ejecuta `python -m pytest -v`. Se esperan **28 pruebas aprobadas**. Copia el resumen final (la línea `28 passed`).
2. Levanta el servidor: `python -m uvicorn app.main:app --port 8000`
3. Con el servidor arriba, en otra terminal:
   - `GET http://localhost:8000/v1/salud` debe responder `{"estado":"ok", ...}`.
   - Ejecuta `python demo.py` y confirma que aparezcan, en este orden: caso válido `ACEPTA` (HTTP 201), entrada inválida (HTTP 422), conflicto `INDETERMINADO` con compensación `PENDIENTE_APROBACION_HUMANA`, linter con 1 conflicto, promesa emitida, promesa `VALIDA` y QR alterado `INVALIDA`.
4. Regenera el contrato de la API: guarda la respuesta de `GET http://localhost:8000/openapi.json`, con formato legible, en `docs/openapi.json`.
5. Detén el servidor y borra `llaves/` y los `canjes_*.json` generados localmente, o asegúrate de que estén ignorados.

## Paso 5. Integración continua (evidencia de reproducibilidad)

Crea `.github/workflows/pruebas.yml` con este contenido:

```yaml
name: Pruebas Sello Origen
on:
  push:
  pull_request:
  workflow_dispatch:
jobs:
  pruebas:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt
      - run: python -m pytest -v
```

## Paso 6. Ajustar el README

Sin borrar nada del README actual:

1. Debajo del título, agrega una insignia (badge) del workflow:
   `![Pruebas](https://github.com/<USUARIO>/<REPO>/actions/workflows/pruebas.yml/badge.svg)`
   Reemplaza `<USUARIO>/<REPO>` con los valores de `git remote get-url origin`.
2. Agrega, justo después del bloque de estudiante y variación, una sección **"Inicio rápido"** con estos tres comandos:
   ```bash
   pip install -r requirements.txt
   python -m pytest -v
   python -m uvicorn app.main:app --port 8000   # y luego: python demo.py
   ```
3. Agrega una sección **"Entregables del proyecto"** con esta lista. Usa solo enlaces a archivos que existan de verdad en el repo; lo que no esté, márcalo como *"se entrega por correo"*:
   - Informe principal (máx. 12 páginas)
   - Documento ejecutivo (1 página)
   - Archivo de costos e indicadores (Excel)
   - Código, datos y pruebas (este repositorio)
   - Video de 2 a 4 minutos (MP4)
4. En la sección de pruebas, confirma que diga 28 pruebas y que coincida con lo que obtuviste en el paso 4.

## Paso 7. Registro de uso de IA

Crea `docs/USO_IA.md` con la plantilla de abajo. **No llenes las secciones marcadas "(completa Marlio)"**: son su análisis propio y la guía exige que sean suyas.

```markdown
# Declaración de uso de IA (borrador de trabajo)

Proyecto final TDSE, Marlio Charry, variación A · Confianza

## Herramientas
- Claude (claude.ai): análisis del caso, lluvia de ideas, generación del prototipo, README y plan del repositorio.
- Claude Code: organización del repositorio, verificación de pruebas e integración continua (PLAN.md).

## Usos significativos
- Generación inicial del código del prototipo Sello Origen (app/, tests/, demo.py, verificador_tienda.py).
- Comparación de alternativas de solución y crítica de una asesoría generada por un agente.
- Verificación de cálculos de costos (Alfa / Beta, reserva del 15 %, TCO de 12 meses).

## Aportes aceptados
- (completa Marlio)

## Aportes rechazados o modificados
- Ejemplo registrado: se rechazó la afirmación "no existe respuesta correcta" para las 1.000 decisiones, por sobreafirmar; se reformuló como hipótesis.
- (completa Marlio)

## Verificaciones personales
- (completa Marlio: qué ejecutó, qué leyó y entendió del código, qué cifras revisó a mano)

## Fuentes
- Expediente Café Origen (E01–E10), 05_Datos_Cafe_Origen.xlsx, guía del proyecto y variaciones.
- (completa Marlio: fuentes externas consultadas, p. ej. Ley 1581 de 2012, Ley 1480 de 2011 con artículo verificado)
```

## Paso 8. Commits y push

Haz commits pequeños y descriptivos, en español, en este orden:

1. `Agrega prototipo Sello Origen (API, motor, promesas firmadas)`, con el código descomprimido.
2. `Ajusta .gitignore y excluye llaves locales`
3. `Agrega integración continua con pytest`
4. `Actualiza README con inicio rápido y entregables`
5. `Agrega borrador de declaración de uso de IA`

Antes de `git push`, muestra `git status` y `git log --oneline` y **pide confirmación**. Después del push, revisa que el workflow de GitHub Actions haya corrido en verde (`gh run list` si `gh` está disponible) y reporta el resultado.

## Paso 9. Reporte final

Termina con un resumen corto que incluya:
- la URL del repositorio,
- el resultado de pytest (número de pruebas aprobadas),
- el estado del workflow de GitHub Actions,
- confirmación de que `llaves/` no está en git (`git ls-files | grep llaves` debe salir vacío),
- cualquier problema encontrado y cómo se resolvió.
