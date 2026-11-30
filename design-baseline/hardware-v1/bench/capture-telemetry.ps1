param([Parameter(Mandatory=$true)][string]$Port,[int]$Seconds=60,[Parameter(Mandatory=$true)][string]$RunName)
$ErrorActionPreference='Stop'
if ($Seconds -lt 1 -or $Seconds -gt 3600 -or $RunName -notmatch '^[A-Za-z0-9_-]+$') { throw 'Use1..3600 seconds and a simple unique run name.' }
$runRoot=Join-Path $PSScriptRoot 'runs'
$runPath=Join-Path $runRoot $RunName
if (Test-Path -LiteralPath $runPath) { throw 'Run directory already exists; preserve its records.' }
New-Item -ItemType Directory -Path $runPath -Force | Out-Null
$serial=[System.IO.Ports.SerialPort]::new($Port,115200,'None',8,'One')
$serial.ReadTimeout=100
$serial.DtrEnable=$true
$serial.RtsEnable=$false
$raw=[System.IO.File]::OpenWrite((Join-Path $runPath 'serial.bin'))
$log=[System.IO.StreamWriter]::new((Join-Path $runPath 'received-chunks.jsonl'))
$timer=[System.Diagnostics.Stopwatch]::StartNew()
$buf=[byte[]]::new(512)
try {
    $serial.Open()
    @{scope='PASSIVE_USB_CAPTURE_NO_COMMANDS_SENT';source='SERIAL_UNVERIFIED_UNTIL_ASBUILT_METADATA';port=$Port;seconds=$Seconds;started_utc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runPath 'metadata.json') -Encoding utf8
    while ($timer.Elapsed.TotalSeconds -lt $Seconds) {
        try { $n=$serial.Read($buf,0,$buf.Length) } catch [System.TimeoutException] { continue }
        if ($n -gt 0) {
            $raw.Write($buf,0,$n)
            $log.WriteLine((@{elapsed_ticks=$timer.ElapsedTicks;tick_hz=[System.Diagnostics.Stopwatch]::Frequency;bytes=$n;hex=[BitConverter]::ToString($buf,0,$n).Replace('-','')} | ConvertTo-Json -Compress))
        }
    }
} finally { if ($serial.IsOpen) {$serial.Close()}; $serial.Dispose();$raw.Dispose();$log.Dispose() }
Write-Output "Passive capture saved: $runPath"
