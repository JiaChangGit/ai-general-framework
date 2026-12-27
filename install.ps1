# Prepare a Windows computer and install the framework into a project, in one line of PowerShell:
#   git clone https://github.com/JiaChangGit/ai-general-framework "$HOME\ai-general-framework"; powershell -ExecutionPolicy Bypass -File "$HOME\ai-general-framework\install.ps1" my-project
#
# The twin of install.sh. Only git is needed. When this computer has no Python 3.11 or later, one is fetched for the framework alone,
# into .tools\ of this folder: uv (one fixed release, compared with the SHA-256 below before it runs) brings Python 3.13, which uv
# checks itself. No administrator, no PATH, no registry; delete .tools\ and it is gone.
# This file begins with a byte order mark: without it Windows PowerShell 5.1 reads the Chinese as another encoding.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # the progress bar of 5.1 makes a download many times slower
$here = $PSScriptRoot
$agf = Join-Path $here 'scripts\agf.ps1'
$version = '0.14.0'
$sum = '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f'

$folder = @($args | Where-Object { $_ -notlike '-*' })[0]
if ($args.Count -and $args[0] -eq $folder -and -not (Test-Path -LiteralPath $folder -PathType Container)) {
    Write-Host "找不到資料夾：$folder。它要已經存在；先建立它，或檢查有沒有打錯。沒有下載或改任何東西。 No such folder: $folder. It has to exist; nothing was downloaded or changed."
    exit 2
}

& $agf --find-python
if ($LASTEXITCODE -ne 0) {
    $tools = Join-Path $here '.tools'
    Write-Host "這台電腦沒有 Python 3.11 以上。下載 uv $version 和 Python 3.13 到 $tools，只給 AGF 用，不改系統。 (No Python 3.11 or later here: fetching one for AGF alone; the system is not changed.)"
    New-Item -ItemType Directory -Force -Path $tools | Out-Null
    $zip = Join-Path $tools 'uv.zip'
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        foreach ($wait in 2, 5, 0) {  # a busy server is asked again; Windows PowerShell 5 has no option for it
            try { Invoke-WebRequest -UseBasicParsing -OutFile $zip -Uri "https://github.com/astral-sh/uv/releases/download/$version/uv-x86_64-pc-windows-msvc.zip"; break }
            catch { if (-not $wait) { throw }; Start-Sleep -Seconds $wait }
        }
    } catch {
        Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
        Write-Host "下載不了：連不上 github.com（$($_.Exception.Message)）。公司的網路可能擋住它。可以換個網路再執行一次，或自己裝 Python 3.11 以上，AGF 就不用下載任何東西。專案還沒有改。 Could not download from github.com. Try another network, or install Python 3.11 or later yourself. The project was not changed."
        exit 3
    }
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $sum) {
        Remove-Item -LiteralPath $zip -Force
        Write-Host '下載的 uv 和記錄的 SHA-256 不同，沒有執行它，已經刪掉。 The download did not match its recorded SHA-256; it was deleted and never run.'
        exit 1
    }
    Expand-Archive -LiteralPath $zip -DestinationPath $tools -Force
    Remove-Item -LiteralPath $zip -Force
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $tools 'python'
    $env:UV_CACHE_DIR = Join-Path $tools 'cache'
    # Without this uv asks releases.astral.sh first; GitHub is then the only computer contacted (docs/details/network.md).
    $env:UV_PYTHON_INSTALL_MIRROR = 'https://github.com/astral-sh/python-build-standalone/releases/download'
    & (Join-Path $tools 'uv.exe') python install --quiet --no-config --no-bin --no-registry 3.13
    if ($LASTEXITCODE -ne 0) {
        Write-Host '下載不了 Python：uv 停在上面那個錯誤。專案還沒有改。可以換個網路再執行一次，或自己裝 Python 3.11 以上。 Python could not be downloaded; the error is above. The project was not changed.'
        exit 3
    }
}

& $agf install @args
exit $LASTEXITCODE
