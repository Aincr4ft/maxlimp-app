# MAX LIMP - Instalador para Windows 10/11 (64 bits)
# Ejecutar desde PowerShell: powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
$ErrorActionPreference = "Stop"
$RepoZip = "https://github.com/Aincr4ft/maxlimp-app/archive/refs/heads/main.zip"
$InstallDir = Join-Path $env:LOCALAPPDATA "MAX-LIMP"
$TempZip = Join-Path $env:TEMP "maxlimp-main.zip"
$TempDir = Join-Path $env:TEMP "maxlimp-extract"

Write-Host "=== INSTALADOR DE MAX LIMP ===" -ForegroundColor Green
if (-not [Environment]::Is64BitOperatingSystem) { throw "MAX LIMP requiere Windows de 64 bits." }

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "Instala Python 3.12 desde https://www.python.org/downloads/windows/ y vuelve a ejecutar."
    }
    winget install --id Python.Python.3.12 --exact --scope user --accept-package-agreements --accept-source-agreements
    $env:Path += ";$env:LOCALAPPDATA\Programs\Python\Python312;$env:LOCALAPPDATA\Programs\Python\Python312\Scripts"
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw "Reinicia PowerShell y vuelve a ejecutar para detectar Python." }
}

Write-Host "Descargando MAX LIMP..." -ForegroundColor Yellow
Invoke-WebRequest -Uri $RepoZip -OutFile $TempZip
if (Test-Path $TempDir) { Remove-Item $TempDir -Recurse -Force }
Expand-Archive -Path $TempZip -DestinationPath $TempDir -Force
$SourceDir = Join-Path $TempDir "maxlimp-app-main"
if (-not (Test-Path (Join-Path $SourceDir "main.py"))) { throw "No se encontró main.py." }

if (Test-Path $InstallDir) {
    $Backup = "$InstallDir-backup-$(Get-Date -Format yyyyMMdd-HHmmss)"
    Move-Item $InstallDir $Backup
    Write-Host "Copia anterior guardada en $Backup" -ForegroundColor Cyan
}
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
Copy-Item (Join-Path $SourceDir "*") $InstallDir -Recurse -Force

$EnvPath = Join-Path $InstallDir ".env"
if (-not (Test-Path $EnvPath)) {
    Write-Host "CONFIGURACION MYSQL / RAILWAY" -ForegroundColor Cyan
    $DbHost = Read-Host "DB_HOST (host de Railway)"
    $DbPort = Read-Host "DB_PORT (puerto publico)"
    $DbUser = Read-Host "DB_USER (normalmente root)"
    $DbPasswordSecure = Read-Host "DB_PASSWORD" -AsSecureString
    $DbPassword = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($DbPasswordSecure))
    $DbName = Read-Host "DB_NAME (por ejemplo maxlimp)"
    if ([string]::IsNullOrWhiteSpace($DbHost) -or [string]::IsNullOrWhiteSpace($DbPort) -or [string]::IsNullOrWhiteSpace($DbUser) -or [string]::IsNullOrWhiteSpace($DbName)) { throw "Faltan datos obligatorios de conexión." }
    $nl = [Environment]::NewLine
    $Config = "DB_HOST=$DbHost" + $nl + "DB_PORT=$DbPort" + $nl + "DB_USER=$DbUser" + $nl + "DB_PASSWORD=$DbPassword" + $nl + "DB_NAME=$DbName" + $nl
    Set-Content -Path $EnvPath -Value $Config -Encoding UTF8
    $DbPassword = $null
}

Write-Host "Instalando dependencias..." -ForegroundColor Yellow
& py -3.12 -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "No se pudo actualizar pip." }
& py -3.12 -m pip install -r (Join-Path $InstallDir "requisitos.txt")
if ($LASTEXITCODE -ne 0) { throw "No se pudieron instalar las dependencias." }

$Desktop = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $Desktop "MAX LIMP.lnk"
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = (Get-Command py).Source
$Shortcut.Arguments = '-3.12 "' + $InstallDir + '\main.py"'
$Shortcut.WorkingDirectory = $InstallDir
$Shortcut.Description = "Panel de inventario y pedidos MAX LIMP"
$Shortcut.Save()

Remove-Item $TempZip -Force -ErrorAction SilentlyContinue
Remove-Item $TempDir -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "Instalación completada. Acceso directo creado: $ShortcutPath" -ForegroundColor Green
Start-Process -FilePath (Get-Command py).Source -ArgumentList @("-3.12", (Join-Path $InstallDir "main.py")) -WorkingDirectory $InstallDir
