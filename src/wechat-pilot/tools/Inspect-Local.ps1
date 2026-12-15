# Windows PowerShell 5.1+. Local metadata only. No report files.
param([string]$DataRoot)
if ($env:OS -ne 'Windows_NT') { throw 'Windows only' }
$ErrorActionPreference = 'Stop'
function Format-PilotSize($Bytes) {
    if ($null -eq $Bytes) { return 'unknown' }
    return ('{0:N2} GiB' -f ($Bytes / 1GB))
}
function Read-PilotCim($Class, $Fields) {
    try { Get-CimInstance -ClassName $Class -Property $Fields }
    catch { Write-Warning "$Class unavailable" }
}
Read-PilotCim Win32_OperatingSystem @('Caption','Version','BuildNumber','FreePhysicalMemory') |
    ForEach-Object { "OS $($_.Caption) $($_.Version) build $($_.BuildNumber), RAM free $(Format-PilotSize ($_.FreePhysicalMemory * 1KB))" }
Read-PilotCim Win32_ComputerSystem @('TotalPhysicalMemory') |
    ForEach-Object { "RAM $(Format-PilotSize $_.TotalPhysicalMemory)" }
Read-PilotCim Win32_Processor @('Name','NumberOfCores') |
    ForEach-Object { "CPU $($_.Name), cores $($_.NumberOfCores)" }
Read-PilotCim Win32_VideoController @('Name','AdapterRAM') |
    ForEach-Object { "GPU $($_.Name), CIM estimate only $(Format-PilotSize $_.AdapterRAM) (32-bit limit)" }
Read-PilotCim Win32_LogicalDisk @('DeviceID','DriveType','Size','FreeSpace') |
    Where-Object { $_.DriveType -eq 3 } |
    ForEach-Object { "$($_.DeviceID) total $(Format-PilotSize $_.Size), free $(Format-PilotSize $_.FreeSpace)" }
foreach ($tool in 'python','node','git','docker','claude','codex','openclaw','ollama') {
    $app = Get-Command -Name $tool -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$app) { "$tool not found on PATH"; continue }
    if ($app.Source -like '*\WindowsApps\*') { "$tool alias only, verify manually"; continue }
    $version = $app.FileVersionInfo.ProductVersion
    if ($version -notmatch '^\d+(\.\d+){1,4}$') { $version = 'version unverified' }
    "$tool found ($version)"
}
$apps = foreach ($key in 'HKCU:\Software','HKLM:\Software','HKLM:\Software\WOW6432Node') {
    Get-ItemProperty "$key\Microsoft\Windows\CurrentVersion\Uninstall\*" -Name DisplayName,DisplayVersion -ErrorAction SilentlyContinue |
        Where-Object { $_.DisplayName -match '^(WeChat|Weixin|\u5fae\u4fe1)(\s|$)' -and $_.DisplayVersion -match '^\d+(\.\d+){1,4}$' } |
        Select-Object -ExpandProperty DisplayVersion
}
if ($apps) { "WeChat versions: $($apps -join ', ')" } else { 'WeChat version unknown' }
function Measure-PilotFolder([string]$Path) {
    try {
        if ($Path -notmatch '^[a-zA-Z]:\\' -or [IO.Path]::GetFileName($Path.TrimEnd('\')) -notin @('xwechat_files','WeChat Files')) { return 'unsupported directory' }
        $folder = Get-Item -LiteralPath $Path -Force
        if (!$folder.PSIsContainer) { return 'not a directory' }
        for ($p=$folder; $null -ne $p; $p=$p.Parent) {
            if ($p.Attributes -band [IO.FileAttributes]::ReparsePoint) { return 'link skipped' }
        }
        $queue = New-Object System.Collections.Queue
        $queue.Enqueue($folder)
        [long]$total=0
        $partial=$false
        while ($queue.Count) {
            $next=$queue.Dequeue()
            try {
                foreach ($entry in $next.EnumerateFileSystemInfos()) {
                    if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { $partial=$true; continue }
                    if ($entry -is [IO.DirectoryInfo]) { $queue.Enqueue($entry) }
                    else { $total += $entry.Length }
                }
            } catch { $partial=$true }
        }
        $size=Format-PilotSize $total
        if ($partial) { return "$size (partial)" }
        return $size
    } catch { return 'not found or inaccessible' }
}
if ($DataRoot) { "WeChat custom: $(Measure-PilotFolder $DataRoot)" }
else {
    $docs=[Environment]::GetFolderPath('MyDocuments')
    foreach ($name in 'xwechat_files','WeChat Files') {
        "$name : $(Measure-PilotFolder ($docs + '\' + $name))"
    }
}
$pilot=Join-Path $PSScriptRoot '..\Secretary.html'
if (Test-Path -LiteralPath $pilot -PathType Leaf) {
    $match=(Get-FileHash -LiteralPath $pilot -Algorithm SHA256).Hash -eq 'f5d3896ad586ff7897b301e95b2937c583295965310d043fe6cf57e7bf645181'
    "V0.350 exact file match: $match"
} else { 'Prototype missing beside tools folder' }
'Codex warnings: inspect F2 locally. Do not share raw logs.'
