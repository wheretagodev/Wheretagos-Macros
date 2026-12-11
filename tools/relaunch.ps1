# Dev: restart the app and optionally snap it. Usage: tools\relaunch.ps1 [out.jpg] [js to run after load]
param([string]$out, [string]$js, [string]$jsfile)
if ($jsfile) { $js = Get-Content $jsfile -Raw -Encoding utf8 }
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
  Where-Object { $_.CommandLine -match 'app\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Get-Process WheretagoMacro -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
$env:WMA_EVAL = $js
Start-Process -FilePath ".venv\Scripts\pythonw.exe" -ArgumentList "app.py"
$env:WMA_EVAL = $null
if ($out) { Start-Sleep 7; .venv\Scripts\python tools\snap.py $out }
