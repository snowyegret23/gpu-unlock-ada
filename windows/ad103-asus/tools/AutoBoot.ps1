#Requires -RunAsAdministrator
param([ValidateSet('enable','disable','status')][string]$Action = 'status')
$ErrorActionPreference = 'Stop'
$TaskName = 'GpuUnlock-ad103-asus-BootNext'
$Python = Get-Command python.exe -All | Where-Object Source -NotMatch '\\WindowsApps\\' |
    Select-Object -First 1 -ExpandProperty Source
if (!$Python) { throw 'A real Python interpreter is required.' }
$Python = & $Python -X utf8 -c 'import sys; print(sys.executable)'
if ($LASTEXITCODE -ne 0) { throw 'Python resolution failed.' }
$Helper = Join-Path $PSScriptRoot 'auto_boot.py'
$Arguments = '-B -X utf8 "' + $Helper + '"'
$Task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Task -and ($Task.Actions.Count -ne 1 -or $Task.Actions[0].Execute -ne $Python -or
        $Task.Actions[0].Arguments -ne $Arguments -or
        $Task.Principal.UserId -notin @('SYSTEM','S-1-5-18'))) {
    throw 'The existing task is not owned by this installation.'
}
if ($Action -eq 'status') {
    [pscustomobject]@{ Mode = 'BootNext'; Task = $TaskName; Enabled = [bool]($Task -and $Task.Settings.Enabled) }
    if ($Task) { Get-ScheduledTaskInfo -TaskName $TaskName }
    $Status = Join-Path $PSScriptRoot '../local/auto-boot-status.json'
    if (Test-Path -LiteralPath $Status) { Get-Content -LiteralPath $Status }
    & (Join-Path $PSScriptRoot 'Unlock.ps1') status
    return
}
if ($Task) {
    Disable-ScheduledTask -TaskName $TaskName | Out-Null
    Stop-ScheduledTask -TaskName $TaskName
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
& (Join-Path $PSScriptRoot 'Unlock.ps1') cancel
if ($Action -eq 'disable') {
    Write-Output 'BootNext automation removed and the owned reservation cancelled.'
    return
}
$Registered = $false
try {
    & (Join-Path $PSScriptRoot 'Unlock.ps1') stage
    & (Join-Path $PSScriptRoot 'Unlock.ps1') arm
    $TaskAction = New-ScheduledTaskAction -Execute $Python -Argument $Arguments
    $Trigger = New-ScheduledTaskTrigger -AtStartup
    $Trigger.Delay = 'PT15S'
    $Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
    Register-ScheduledTask -TaskName $TaskName -Action $TaskAction -Trigger $Trigger `
        -User SYSTEM -RunLevel Highest -Settings $Settings `
        -Description 'Reserve the verified ASUS GPU Unlock EFI using BootNext; leave Windows first in BootOrder.' | Out-Null
    $Registered = $true
    Start-ScheduledTask -TaskName $TaskName
    Write-Output 'Enabled BootNext reservation at Windows startup (15s delay). EFI waits 5s. No GPU or previous-run health gate.'
} catch {
    if ($Registered) {
        Disable-ScheduledTask -TaskName $TaskName | Out-Null
        Stop-ScheduledTask -TaskName $TaskName
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    }
    & (Join-Path $PSScriptRoot 'Unlock.ps1') cancel
    throw
}
