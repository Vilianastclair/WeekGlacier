[CmdletBinding()]
param(
    [string]$PythonPath,
    [switch]$Check
)

$ErrorActionPreference = 'Stop'
$taskName = 'WeekGlacier Windows Update Renewal'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
if (-not $PythonPath) {
    $PythonPath = Join-Path $project '..\.venv-updates\Scripts\python.exe'
}
try {
    $python = (Get-Item -LiteralPath $PythonPath).FullName
    $cloud = (Get-Item -LiteralPath (Join-Path $project 'tooling\publisher\cloud.py')).FullName
    # The short project path and its Desktop junction target are the same checkout.
    $paths = @(& $python -c 'import sys; from pathlib import Path; print(*(Path(x).resolve(strict=True) for x in sys.argv[1:]), sep=chr(10))' $python $cloud)
    if ($LASTEXITCODE -ne 0 -or $paths.Count -ne 2) {
        throw 'Could not resolve the Windows renewal paths.'
    }
    $python, $cloud = $paths
    $pythonWindowless = (Get-Item -LiteralPath (Join-Path (Split-Path -Parent $python) 'pythonw.exe')).FullName
    $cloudDirectory = Split-Path -Parent $cloud
    $arguments = '"{0}" renew --platform windows-x64' -f $cloud
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    if ($Check) {
        $task = Get-ScheduledTask -TaskPath '\' -TaskName $taskName
        $actions = @($task.Actions)
        $taskUser = $task.Principal.UserId
        if ($taskUser -ne $identity.User.Value) {
            $taskUser = ([System.Security.Principal.NTAccount]$taskUser).Translate(
                [System.Security.Principal.SecurityIdentifier]).Value
        }
        if ($task.State -notin @('Ready', 'Running') -or
            $taskUser -ne $identity.User.Value -or $task.Principal.LogonType -ne 'Interactive' -or
            $actions.Count -ne 1 -or $actions[0].Execute -ne $pythonWindowless -or
            $actions[0].Arguments -cne $arguments -or $actions[0].WorkingDirectory -ne $cloudDirectory -or
            -not $task.Settings.StartWhenAvailable -or
            -not ($task.Triggers | Where-Object { $_.Enabled -and $_.Repetition.Interval -eq 'PT6H' })) {
            exit 1
        }
        exit 0
    }

    & $python $cloud 'approve-current' '--platform' 'windows-x64'
    if ($LASTEXITCODE -ne 0) {
        throw 'Windows update approval failed. The scheduled task was not changed.'
    }
    $principal = New-ScheduledTaskPrincipal -UserId $identity.Name -LogonType Interactive -RunLevel Limited
    $action = New-ScheduledTaskAction -Execute $pythonWindowless -Argument $arguments -WorkingDirectory $cloudDirectory
    $periodic = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Hours 6)
    $signIn = New-ScheduledTaskTrigger -AtLogOn -User $identity.Name
    $signIn.Delay = 'PT1M'
    $settingsOptions = @{
        StartWhenAvailable = $true
        MultipleInstances = 'IgnoreNew'
        ExecutionTimeLimit = New-TimeSpan -Minutes 15
        RestartCount = 3
        RestartInterval = New-TimeSpan -Minutes 20
        AllowStartIfOnBatteries = $true
        DontStopIfGoingOnBatteries = $true
    }
    $taskOptions = @{
        TaskName = $taskName
        TaskPath = '\'
        Action = $action
        Trigger = @($periodic, $signIn)
        Principal = $principal
        Settings = New-ScheduledTaskSettingsSet @settingsOptions
        Description = 'Renew the approved WeekGlacier Windows stable update metadata.'
        Force = $true
    }
    Register-ScheduledTask @taskOptions | Out-Null
    Get-ScheduledTaskInfo -TaskPath '\' -TaskName $taskName | Select-Object LastRunTime, LastTaskResult, NextRunTime
} catch {
    if ($Check) {
        exit 1
    }
    throw
}
