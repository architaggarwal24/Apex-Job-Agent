# desktop/scripts/build-engine.ps1 - build the Apex engine for the desktop app (Windows).
# Run from anywhere, with the Python environment you use for Apex activated:
#   .\desktop\scripts\build-engine.ps1
# Builds the web UI, packages the engine with PyInstaller, and copies it into
# desktop\src-tauri\engine\, where the Tauri build picks it up.
$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..\..')
Push-Location $root
try {
    python -m pip install --quiet --upgrade pyinstaller
    Push-Location frontend; npm ci; npm run build; Pop-Location

    python -m PyInstaller --noconfirm --clean `
        --distpath desktop\build\dist --workpath desktop\build\work `
        desktop\engine\apex-engine.spec

    $target = 'desktop\src-tauri\engine'
    Get-ChildItem $target -Exclude README.txt | Remove-Item -Recurse -Force
    Copy-Item -Recurse -Force 'desktop\build\dist\apex-engine\*' $target
    Write-Host "Engine ready in $target"
} finally { Pop-Location }
