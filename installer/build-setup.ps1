# Build the small Windows installer (Tw1gss-Setup-<version>.exe).
#
# Called from .github/workflows/versioned-release.yml after PyInstaller has
# produced dist/Tw1gssDPI.exe. Requires Inno Setup 6 (choco install innosetup).
#
#   powershell -File installer/build-setup.ps1 -AppFile dist/Tw1gssDPI.exe
#
# The script is idempotent: running it twice simply rebuilds the installer.

param(
    [string]$AppFile = "dist/Tw1gssDPI.exe",
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

if (-not $Version) {
    $Version = (Get-Content (Join-Path $root "VERSION") -Raw).Trim()
}
if ($Version -notmatch '^\d+\.\d+\.\d+$') {
    throw "Invalid version '$Version'"
}
if (-not (Test-Path $AppFile)) {
    throw "Packaged executable not found: $AppFile (run PyInstaller first)"
}

$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $iscc) {
    throw "ISCC.exe (Inno Setup 6) not found. Install it with: choco install innosetup -y"
}

$appFull = (Resolve-Path $AppFile).Path
Push-Location $root
try {
    & $iscc "/DVersion=$Version" "/DAppFile=$appFull" "installer\tw1gss.iss"
    if ($LASTEXITCODE -ne 0) { throw "ISCC failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}

$output = Join-Path $root "dist\Tw1gss-Setup-$Version.exe"
if (-not (Test-Path $output)) { throw "Installer was not produced: $output" }
$size = [math]::Round((Get-Item $output).Length / 1MB, 2)
Write-Host "Built $output ($size MB)"
