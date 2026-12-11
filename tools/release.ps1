# Make the shareable installer: releases\WheretagoMacros-Setup-<version>.exe
#   1. tools\build.ps1          -> dist\WheretagoMacro\ (PyInstaller folder build, Python included)
#   2. WebView2 bootstrapper    -> installer\redist\ (downloaded once from Microsoft, ~2 MB)
#   3. Inno Setup               -> one compressed Setup.exe
#   4. Optional code signing    -> set $env:WMA_SIGN_PFX (+ $env:WMA_SIGN_PASS) and have signtool.exe on PATH
#   5. Windows Defender scan of the result
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

cmd /c "powershell -ExecutionPolicy Bypass -File tools\build.ps1 > build\build.log 2>&1"
if ($LASTEXITCODE) { Get-Content build\build.log -Tail 20; throw "build failed" }
Get-Content build\build.log -Tail 1
Remove-Item -Recurse -Force dist\WheretagoMacro\data, dist\WheretagoMacro\libs -ErrorAction SilentlyContinue
$version = (& .venv\Scripts\python -c "from core.version import VERSION; print(VERSION)").Trim()

function Sign($file) {
  if ($env:WMA_SIGN_PFX -and (Get-Command signtool -ErrorAction SilentlyContinue)) {
    signtool sign /f $env:WMA_SIGN_PFX /p $env:WMA_SIGN_PASS /fd sha256 /tr http://timestamp.digicert.com /td sha256 $file | Out-Null
    "signed $file"
  }
}
Sign "dist\WheretagoMacro\WheretagoMacro.exe"

$wv2 = "installer\redist\MicrosoftEdgeWebview2Setup.exe"
if (-not (Test-Path $wv2)) {
  New-Item -ItemType Directory -Force installer\redist | Out-Null
  Invoke-WebRequest "https://go.microsoft.com/fwlink/p/?LinkId=2124703" -OutFile $wv2 -UseBasicParsing
}
if ((Get-AuthenticodeSignature $wv2).Status -ne "Valid") { throw "WebView2 bootstrapper isn't validly signed by Microsoft" }

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup not found: winget install JRSoftware.InnoSetup" }
& $iscc /Q "/DAppVersion=$version" installer\setup.iss
if ($LASTEXITCODE) { throw "Inno Setup failed" }
$setup = "releases\WheretagoMacros-Setup-$version.exe"
Sign $setup

$mp = "$env:ProgramFiles\Windows Defender\MpCmdRun.exe"
if (Test-Path $mp) {
  $scan = & $mp -Scan -ScanType 3 -File (Resolve-Path $setup) -DisableRemediation
  "Defender: " + (($scan | Select-String "found no threats|threat") -join " ")
}
"{0}  {1:N1} MB" -f $setup, ((Get-Item $setup).Length / 1MB)
