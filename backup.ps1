# Copia de seguridad de la base de datos de la Batería (PowerShell).
#
# Uso (desde la carpeta del proyecto, con Docker encendido):
#     powershell -ExecutionPolicy Bypass -File .\backup.ps1
#
# Genera backups\backup_AAAA-MM-DD_HHMM.sql sin pasar por la terminal de Windows
# (se crea dentro del contenedor y se copia con docker cp, para no dañar tildes ni eñes).
# Conserva los últimos 30 archivos.
#
# Para programarlo a diario: Programador de tareas de Windows -> Crear tarea básica ->
#   Programa: powershell.exe   Argumentos: -ExecutionPolicy Bypass -File "RUTA\backup.ps1"
#   Iniciar en: RUTA (la carpeta del proyecto)

$ErrorActionPreference = "Stop"
$contenedor = "bateria_db"
$carpeta = Join-Path $PSScriptRoot "backups"
$fecha = Get-Date -Format "yyyy-MM-dd_HHmm"
$archivo = "backup_$fecha.sql"

New-Item -ItemType Directory -Force -Path $carpeta | Out-Null

docker exec $contenedor pg_dump -U postgres -d bateria_db -f "/tmp/$archivo"
if ($LASTEXITCODE -ne 0) { throw "pg_dump falló. ¿Está encendido el contenedor $contenedor?" }

docker cp "${contenedor}:/tmp/$archivo" (Join-Path $carpeta $archivo)
if ($LASTEXITCODE -ne 0) { throw "No se pudo copiar el backup desde el contenedor." }
docker exec $contenedor rm -f "/tmp/$archivo" | Out-Null

$destino = Join-Path $carpeta $archivo
if ((Get-Item $destino).Length -lt 1000) { throw "El backup parece vacío: $destino" }

# Rotación: conservar los 30 más recientes
Get-ChildItem $carpeta -Filter "backup_*.sql" | Sort-Object LastWriteTime -Descending |
    Select-Object -Skip 30 | Remove-Item -Force

Write-Host "Backup creado: $destino"
