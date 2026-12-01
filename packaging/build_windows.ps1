# Construye el ejecutable y el instalador de Windows.
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
# Requisitos: .venv con requirements-app.txt + pyinstaller, e Inno Setup 6.
# Resultado: dist\Andamios\Andamios.exe y dist\Andamios-<versión>-Setup.exe
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
$version = & $py -c "import andamios_core; print(andamios_core.__version__)"
Write-Host "Andamios $version"

& $py -m PyInstaller packaging\andamios.spec --noconfirm --distpath dist --workpath build\pyinstaller
if ($LASTEXITCODE -ne 0) { throw "PyInstaller ha fallado" }

# Autotest del ejecutable congelado (importa el ejemplo, genera y calcula).
# En servidores de compilación (CI) no hay tarjeta gráfica ni OpenGL: allí se
# hace sin ventana.
$st = Join-Path $root "build\selftest"
$mode = if ($env:CI) { "--selftest-headless" } else { "--selftest" }
$p = Start-Process -FilePath "dist\Andamios\Andamios.exe" -ArgumentList $mode, "`"$st`"" -Wait -PassThru
$log = Join-Path $st "selftest.log"
if (Test-Path $log) { Get-Content $log } else { Write-Host "(el autotest no escribió log; código $($p.ExitCode))" }
if ($p.ExitCode -ne 0) { throw "El autotest del ejecutable ha fallado" }

$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "No encuentro Inno Setup 6 (ISCC.exe)" }
& $iscc "/DAppVersion=$version" "/DSourceDir=$root\dist\Andamios" "/O$root\dist" packaging\windows\andamios.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup ha fallado" }
Write-Host "Instalador: dist\Andamios-$version-Setup.exe"
