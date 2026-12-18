param([string]$Python = "python", [string]$Target = "both", [string]$Dest = "dist")
$ErrorActionPreference = 'Stop'
Push-Location (Resolve-Path (Join-Path $PSScriptRoot '../..'))
try {
    $projectRoot = (Get-Location).Path
    if ($Target -in 'client','both') {
        & $Python -m PyInstaller --noconfirm --log-level WARN --windowed --onedir --name SidebyPy --icon "$projectRoot/assets/icons/icon.ico" --add-data "$projectRoot/assets;assets" --add-data "$projectRoot/var/config;var/config" --collect-data soundcard --hidden-import _cffi_backend --distpath $Dest --specpath var/cache/spec --workpath var/cache/pyinstaller main.py
        if ($LASTEXITCODE) { throw 'client build failed' }
    }
    if ($Target -in 'relay','both') {
        & $Python -m PyInstaller --noconfirm --log-level WARN --console --onedir --name SidebyRelay --icon "$projectRoot/assets/icons/icon.ico" --add-data "$projectRoot/var/config/src/backend;var/config/src/backend" --distpath $Dest --specpath var/cache/spec --workpath var/cache/pyinstaller relay.py
        if ($LASTEXITCODE) { throw 'relay build failed' }
    }
} finally { Pop-Location }
