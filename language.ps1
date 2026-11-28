[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('Enable', 'Restore')]
    [string] $Action,
    [switch] $FilesOnly
)

$ErrorActionPreference = 'Stop'
$installDir = Join-Path $env:ProgramFiles 'MoTeC\i2\1.1'
$app = Join-Path $installDir 'i2.exe'
$fileName = 'i2.lang-zh.dll'
$localDll = Join-Path $PSScriptRoot $fileName
$installedDll = Join-Path $installDir $fileName
$expectedAppHash = '52ECB45EE8515AA9F80F00C44BCB716227524E0B8636509038C7788D43EBF0DD'
$previousPackageHash = '4DEC30EE35735483FCCC302B645AAFEBFB2A7DFF1B9DACDF6EE59C32672C9318'
$assetsDir = Join-Path $PSScriptRoot 'localized'
$manifest = Join-Path $assetsDir 'manifest.json'
$backupDir = Join-Path $installDir '.i2-zh-backup'
$registryPath = 'HKCU:\Software\MoTeC\i2'
$stateDir = Join-Path $env:LOCALAPPDATA 'MoTeC\i2\ChinesePatch'
$stateFile = Join-Path $stateDir 'language.json'

function Assert-I2Closed {
    if (Get-Process -Name 'i2','i2.launch' -ErrorAction SilentlyContinue) {
        throw 'Close MoTeC i2 Pro before changing its language.'
    }
}

function Copy-VerifiedFile {
    param([string] $Source, [string] $Destination, [string] $Hash, [string] $Backup)

    $stagingFile = Join-Path (Split-Path $Destination) ([guid]::NewGuid().ToString() + '.tmp')
    try {
        [IO.File]::Copy($Source, $stagingFile)
        if ((Get-FileHash -LiteralPath $stagingFile -Algorithm SHA256).Hash -ne $Hash) {
            throw "Copy verification failed: $Destination"
        }
        Assert-I2Closed
        if (Test-Path -LiteralPath $Destination) {
            if ($Backup) {
                [IO.Directory]::CreateDirectory((Split-Path $Backup)) | Out-Null
                [IO.File]::Replace($stagingFile, $Destination, $Backup, $true)
            } else {
                [IO.File]::Replace($stagingFile, $Destination, [NullString]::Value, $true)
            }
        } else {
            if ($Backup) { throw "Original file went missing: $Destination" }
            [IO.File]::Move($stagingFile, $Destination)
        }
    } finally {
        [IO.File]::Delete($stagingFile)
    }
}

function Get-HashIfPresent([string] $Path) {
    if (Test-Path -LiteralPath $Path -PathType Leaf) {
        return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
    }
}

function Update-LanguageFiles {
    $packageHash = (Get-FileHash -LiteralPath $localDll -Algorithm SHA256).Hash
    $installedHash = Get-HashIfPresent $installedDll
    if ($installedHash -and $installedHash -notin @($packageHash, $previousPackageHash)) {
        throw 'A different i2.lang-zh.dll already exists. Resolve that file before continuing.'
    }

    $assets = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
    $actions = foreach ($asset in $assets) {
        $relative = $asset.path
        if ($relative -notmatch '^(?:Help\\i2help\.chm|Release Notes\.htm|Profiles\\(?:Circuit|Drag|Engine|Engine\.M1|Rally)\\(?:en\\Details\.xml|Template\\Workspace\.i2wsp|Template\\Workbooks\\[A-Za-z0-9 .-]+\.i2wkb))$') {
            throw "Unsupported localization path: $relative"
        }
        $target = Join-Path $installDir $relative
        $backup = Join-Path $backupDir $relative
        $source = Join-Path $assetsDir $relative
        $sourceHash = Get-HashIfPresent $source
        $targetHash = Get-HashIfPresent $target
        $backupHash = Get-HashIfPresent $backup
        if ($backupHash -and $backupHash -ne $asset.original) {
            throw "The original backup has changed: $backup"
        }
        if ($targetHash -notin @($asset.original, $asset.localized)) {
            throw "The installed resource differs from this version: $target"
        }
        if ($targetHash -eq $asset.localized -and -not $backupHash) {
            throw "The original backup is missing: $backup"
        }
        if ($Action -eq 'Enable' -and $sourceHash -ne $asset.localized) {
            throw "The localized resource has a different checksum: $source"
        }
        [pscustomobject] @{
            Source = $source; Target = $target; Backup = $backup
            Original = $asset.original; Localized = $asset.localized
            HasBackup = [bool]$backupHash; IsLocalized = ($targetHash -eq $asset.localized)
        }
    }

    if ($Action -eq 'Enable') {
        foreach ($item in $actions) {
            if (-not $item.IsLocalized) {
                if ($item.HasBackup) {
                    Copy-VerifiedFile $item.Source $item.Target $item.Localized
                } else {
                    Copy-VerifiedFile $item.Source $item.Target $item.Localized $item.Backup
                }
            }
        }
        if ($installedHash -ne $packageHash) {
            Copy-VerifiedFile $localDll $installedDll $packageHash
        }
    } else {
        foreach ($item in $actions) {
            if ($item.IsLocalized) {
                Copy-VerifiedFile $item.Backup $item.Target $item.Original
            }
            if ($item.HasBackup) {
                [IO.File]::Delete($item.Backup)
            }
        }
        if ($installedHash) {
            Assert-I2Closed
            [IO.File]::Delete($installedDll)
        }
    }
}

function Update-ProtectedFiles {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    $isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($isAdmin) {
        Update-LanguageFiles
        return
    }
    $arguments = '-NoProfile -ExecutionPolicy RemoteSigned -File "{0}" -Action {1} -FilesOnly' -f $PSCommandPath, $Action
    $worker = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') `
        -ArgumentList $arguments -Verb RunAs -WindowStyle Hidden -PassThru -Wait
    if ($worker.ExitCode -ne 0) {
        throw 'The administrator step failed. Check the MoTeC install folder and try again.'
    }
}

$mutex = $null
$locked = $false
try {
    if (-not $FilesOnly) {
        $mutex = [Threading.Mutex]::new($false, 'Local\MoTeCi2SimplifiedChinesePatch')
        try { $locked = $mutex.WaitOne(0) }
        catch [Threading.AbandonedMutexException] { $locked = $true }
        if (-not $locked) { throw 'Another MoTeC language change is in progress.' }
    }
    Assert-I2Closed
    if (-not (Test-Path -LiteralPath $localDll -PathType Leaf)) {
        throw 'Place i2.lang-zh.dll next to this script.'
    }
    if ($Action -eq 'Enable' -and (
        -not (Test-Path -LiteralPath $app -PathType Leaf) -or
        (Get-FileHash -LiteralPath $app -Algorithm SHA256).Hash -ne $expectedAppHash
    )) {
        throw 'This patch requires the installed MoTeC i2 Pro x64 1.1.6.904 executable.'
    }
    if ($FilesOnly) {
        Update-LanguageFiles
        exit 0
    }

    $current = Get-ItemProperty -LiteralPath $registryPath -Name Language -ErrorAction SilentlyContinue
    if ($Action -eq 'Enable') {
        if (-not (Test-Path -LiteralPath $stateFile)) {
            $previous = @{ exists = [bool]$current; value = $null; kind = $null }
            if ($current) {
                $previous.value = $current.Language
                $previous.kind = (Get-Item -LiteralPath $registryPath).GetValueKind('Language').ToString()
            }
            New-Item -ItemType Directory -Path $stateDir -Force | Out-Null
            $stagingState = Join-Path $stateDir ([guid]::NewGuid().ToString() + '.tmp')
            try {
                $previous | ConvertTo-Json | Set-Content -LiteralPath $stagingState -Encoding UTF8
                [IO.File]::Move($stagingState, $stateFile)
            } finally {
                [IO.File]::Delete($stagingState)
            }
        }
        Update-ProtectedFiles
        if (-not (Test-Path -LiteralPath $registryPath)) {
            New-Item -Path $registryPath -Force | Out-Null
        }
        New-ItemProperty -LiteralPath $registryPath -Name Language -PropertyType String -Value zh -Force | Out-Null
        Write-Host 'Simplified Chinese enabled. Start MoTeC i2 Pro normally.'
    } else {
        $previous = $null
        if (Test-Path -LiteralPath $stateFile) {
            $previous = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
        }
        Update-ProtectedFiles
        if ($current -and $current.Language -eq 'zh') {
            if ($previous -and $previous.exists) {
                New-ItemProperty -LiteralPath $registryPath -Name Language `
                    -PropertyType $previous.kind -Value $previous.value -Force | Out-Null
            } else {
                Remove-ItemProperty -LiteralPath $registryPath -Name Language
            }
        }
        if ($previous) {
            [IO.File]::Delete($stateFile)
        }
        Write-Host 'Chinese patch removed. Start MoTeC i2 Pro normally.'
    }
} catch {
    Write-Error -ErrorRecord $_ -ErrorAction Continue
    exit 1
} finally {
    if ($locked) { $mutex.ReleaseMutex() }
    if ($mutex) { $mutex.Dispose() }
}
