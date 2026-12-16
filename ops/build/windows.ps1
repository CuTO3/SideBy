param([string]$Python = "python", [string]$Target = "both", [string]$Dest = "dist")
$ErrorActionPreference = 'Stop'
Push-Location (Resolve-Path (Join-Path $PSScriptRoot '../..'))
try {
    if ($Target -in 'client','both') {
        & $Python -m PyInstaller --noconfirm --log-level WARN --windowed --onedir --name SidebyPy --icon assets/icons/icon.ico --add-data 'assets;assets' --add-data 'var/config;var/config' --collect-data soundcard --hidden-import _cffi_backend --distpath $Dest --specpath . main.py
        if ($LASTEXITCODE) { throw 'client build failed' }
    }
    if ($Target -in 'relay','both') {
        & $Python -m PyInstaller --noconfirm --log-level WARN --console --onedir --name SidebyRelay --icon assets/icons/icon.ico --add-data 'var/config/src/backend;var/config/src/backend' --distpath $Dest --specpath . relay.py
        if ($LASTEXITCODE) { throw 'relay build failed' }
    }
} finally { Pop-Location }

