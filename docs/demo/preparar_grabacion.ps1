# Prepara la pantalla para grabar el video de Sello Origen.
# Uso, desde la raiz del repositorio:
#   powershell -ExecutionPolicy Bypass -File docs\demo\preparar_grabacion.ps1

$raiz = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $raiz
$python = Join-Path $raiz ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "No existe .venv. Crea el entorno e instala requirements.txt primero." }

# 1. Servidor limpio: se detiene el que este en el puerto 8000 (los datos viven en memoria).
$previo = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
foreach ($c in $previo) { Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue }

# 2. Servidor en su propia ventana, con UTF-8 para que los acentos se vean bien.
$cmd = "Set-Location '$raiz'; `$env:PYTHONIOENCODING='utf-8'; & '$python' -m uvicorn app.main:app --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd

# 3. Espera a que responda /v1/salud.
$listo = $false
for ($i = 0; $i -lt 40; $i++) {
    try { $r = Invoke-RestMethod http://localhost:8000/v1/salud; $listo = $true; break } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $listo) { throw "El servidor no respondio en http://localhost:8000/v1/salud" }
Write-Host "Servidor listo: $($r.estado), $($r.motor), politicas cargadas: $($r.politicas_cargadas)"

# 4. Pestanas del navegador: repositorio (nombre, variacion, insignia) y Swagger.
Start-Process "https://github.com/MarlioCharryECI/TDSE-ProyectoFinal-CafeOrigen"
Start-Process "http://localhost:8000/docs"

Write-Host ""
Write-Host "En ESTA terminal, antes de grabar, pega:"
Write-Host "  `$env:PYTHONIOENCODING='utf-8'; Set-ExecutionPolicy -Scope Process Bypass; .\.venv\Scripts\Activate.ps1; cls"
Write-Host "Despues: python -m pytest -q   y   python demo.py --pausa"
