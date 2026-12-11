# Dev: report the app's real memory, including its WebView2 child processes.
# "private" = committed memory; "task manager" = private working set (what Task Manager shows).
$root = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe' OR Name='WheretagoMacro.exe'" | Where-Object { $_.Name -eq 'WheretagoMacro.exe' -or $_.CommandLine -match 'app\.py' } | Select-Object -First 1
if (-not $root) { "app not running"; exit 1 }
$all = @($root.ProcessId); $frontier = @($root.ProcessId)
$procs = Get-CimInstance Win32_Process
while ($frontier.Count) { $frontier = @($procs | Where-Object { $frontier -contains $_.ParentProcessId } | ForEach-Object ProcessId); $all += $frontier }
$p = Get-Process -Id $all -ErrorAction SilentlyContinue
$pws = 0; foreach ($x in $p) { $c = Get-CimInstance Win32_PerfFormattedData_PerfProc_Process -Filter "IDProcess=$($x.Id)" -ErrorAction SilentlyContinue; if ($c) { $pws += $c.WorkingSetPrivate } }
$p | Sort-Object PrivateMemorySize64 -Descending | ForEach-Object { "{0,-22} {1,6:N0} MB private" -f $_.ProcessName, ($_.PrivateMemorySize64 / 1MB) }
"TOTAL {0} processes, {1:N0} MB private, {2:N0} MB in Task Manager" -f $p.Count, (($p | Measure-Object PrivateMemorySize64 -Sum).Sum / 1MB), ($pws / 1MB)
