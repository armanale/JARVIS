param(
    [Parameter(Mandatory = $true)][string]$Command,
    [Parameter(Mandatory = $true)][string]$WorkDir,
    [Parameter(Mandatory = $true)][string]$LogFile
)

$startup = New-CimInstance -ClassName Win32_ProcessStartup -Property @{ ShowWindow = [uint16]0 } -ClientOnly
$fullCmd = "cmd.exe /c $Command > `"$LogFile`" 2>&1"
$res = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine        = $fullCmd
    CurrentDirectory   = $WorkDir
    ProcessStartupInformation = $startup
}
if ($res.ReturnValue -ne 0) {
    Write-Error "Failed to launch ($($res.ReturnValue)): $fullCmd"
    exit 1
}
Write-Host "  -> Spawned PID $($res.ProcessId)"
