# Builds the Windows one-dir bundle for ClaudeUsageBar, smoke-tests it and zips it.
#
#   .\packaging\build.ps1               build, smoke-test, zip
#   .\packaging\build.ps1 -SkipTests    build and zip only
#   .\packaging\build.ps1 -Clean        also wipe PyInstaller's cache first
#   .\packaging\build.ps1 -Installer    also compile packaging\installer.iss (Inno Setup)
#
# Output (dist\ is gitignored; releases go to GitHub Releases):
#   dist\ClaudeUsageBar\ClaudeUsageBar.exe
#   dist\ClaudeUsageBar-<version>-win64.zip  and  .zip.sha256
#   dist\ClaudeUsageBar-<version>-setup.exe   (with -Installer)
#
# PyInstaller's work and staging directories are in %TEMP%, not the repo: the repo lives in
# OneDrive, and PyInstaller deletes and rewrites thousands of files, which sync fights.
# The finished bundle is moved into dist\ at the end.

#Requires -Version 5.1
[CmdletBinding()]
param(
    [switch]$SkipTests,
    [switch]$Clean,
    [switch]$Installer
)

$ErrorActionPreference = 'Stop'

$AppName = 'ClaudeUsageBar'
$Package = 'claudeusagebar'

$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

$python = Join-Path $repo '.venv\Scripts\python.exe'
$spec = Join-Path $PSScriptRoot "$Package.spec"
$distDir = Join-Path $repo 'dist'
$appDir = Join-Path $distDir $AppName
$exe = Join-Path $appDir "$AppName.exe"
$tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) "$AppName-build"
$workDir = Join-Path $tempRoot 'work'
$stageDir = Join-Path $tempRoot 'stage'

function Write-Step($message) { Write-Host "`n=== $message ===" -ForegroundColor Cyan }
function Write-Pass($message) { Write-Host "  PASS  $message" -ForegroundColor Green }
function Write-Fail($message) { Write-Host "  FAIL  $message" -ForegroundColor Red }

if (-not (Test-Path $python)) { throw "No .venv. Run:  py -m venv .venv; .\.venv\Scripts\pip install -e `".[dev,build]`"" }
& $python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) { throw "PyInstaller isn't installed. Run:  .\.venv\Scripts\pip install -e `".[build]`"" }

# The version lives in one place only: src\<package>\__init__.py.
$versionFile = Join-Path $repo "src\$Package\__init__.py"
$versionMatch = Select-String -Path $versionFile -Pattern '__version__\s*=\s*"([^"]+)"'
if (-not $versionMatch) { throw "Couldn't read __version__ from $versionFile" }
$version = $versionMatch.Matches[0].Groups[1].Value
$zipPath = Join-Path $distDir "$AppName-$version-win64.zip"
$hashPath = "$zipPath.sha256"

Write-Step "Building $AppName $version"

# Remove only this build's own output; anything else in dist\ is left alone.
foreach ($stale in @($stageDir, $appDir, $zipPath, $hashPath)) {
    if (Test-Path $stale) { Remove-Item -Recurse -Force $stale }
}
if ($Clean -and (Test-Path $workDir)) { Remove-Item -Recurse -Force $workDir }

$pyiArgs = @($spec, '--noconfirm', '--log-level', 'WARN', '--workpath', $workDir, '--distpath', $stageDir)
if ($Clean) { $pyiArgs += '--clean' }
# PyInstaller logs to stderr; under 'Stop', Windows PowerShell 5.1 turns that into a
# terminating error whenever stderr is redirected. Judge it by its exit code instead.
$ErrorActionPreference = 'Continue'
& $python -m PyInstaller @pyiArgs
$ErrorActionPreference = 'Stop'
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (exit $LASTEXITCODE)" }

New-Item -ItemType Directory -Force -Path $distDir | Out-Null
Move-Item (Join-Path $stageDir $AppName) $appDir
if (-not (Test-Path $exe)) { throw "Build finished but $exe is missing" }

# End-user files that ship beside the exe.
foreach ($extra in @((Join-Path $PSScriptRoot 'README.txt'), (Join-Path $repo 'LICENSE'), (Join-Path $repo 'NOTICE'))) {
    if (Test-Path $extra) { Copy-Item $extra $appDir }
}

$failures = @()
if ($SkipTests) {
    Write-Step 'Smoke tests skipped (-SkipTests)'
} else {
    # The exe is windowed, so run it with Start-Process -Wait and redirect its output to a
    # file: that's the only way to see what it printed.
    Write-Step 'Smoke test: --selfcheck'
    $outFile = Join-Path $tempRoot 'selfcheck.out'
    $errFile = Join-Path $tempRoot 'selfcheck.err'
    $proc = Start-Process -FilePath $exe -ArgumentList '--selfcheck' `
        -RedirectStandardOutput $outFile -RedirectStandardError $errFile `
        -PassThru -Wait -WindowStyle Hidden
    $output = Get-Content $outFile -Raw -ErrorAction SilentlyContinue
    if ($proc.ExitCode -eq 0 -and $output -match 'self-check OK') {
        Write-Pass 'the packaged app starts and passes its self-check'
    } else {
        Write-Fail "exit $($proc.ExitCode)"
        Get-Content $errFile -ErrorAction SilentlyContinue | Select-Object -Last 15
        $failures += 'selfcheck'
    }
    # Project-specific smoke tests go here.
}

# Zipped even when a smoke test failed, so the bundle is there to investigate.
Write-Step 'Packaging'
Compress-Archive -Path $appDir -DestinationPath $zipPath -CompressionLevel Optimal
# "<hash> *<file>" is sha256sum format; ASCII, LF, no BOM, so either tool can check it.
$hash = (Get-FileHash $zipPath -Algorithm SHA256).Hash.ToLower()
[System.IO.File]::WriteAllText($hashPath, "$hash *$(Split-Path -Leaf $zipPath)`n", [System.Text.Encoding]::ASCII)

if ($Installer) {
    $iss = Join-Path $PSScriptRoot 'installer.iss'
    if (-not (Test-Path $iss)) { throw "-Installer given but $iss doesn't exist" }
    $iscc = @(
        (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source,
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if (-not $iscc) { throw 'Inno Setup 6 (ISCC.exe) not found' }
    Write-Step 'Installer'
    $ErrorActionPreference = 'Continue'
    & $iscc "/DAppVersion=$version" "/DSourceDir=$appDir" "/O$distDir" `
        "/F$AppName-$version-setup" /Qp $iss
    $ErrorActionPreference = 'Stop'
    if ($LASTEXITCODE -ne 0) { throw "ISCC failed (exit $LASTEXITCODE)" }
}

Remove-Item -Recurse -Force $stageDir -ErrorAction SilentlyContinue

Write-Step 'Done'
$zipMb = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
Write-Host "  folder  $appDir"
Write-Host "  zip     $zipPath  ($zipMb MB)"
Write-Host "  sha256  $hash"

if ($failures.Count -gt 0) {
    Write-Host "`nBuilt, but these smoke tests failed: $($failures -join ', ')" -ForegroundColor Red
    exit 1
}
Write-Host "`nBuild OK." -ForegroundColor Green
