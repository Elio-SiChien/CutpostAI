# CutPost AI 安装脚本（Windows）。平时双击仓库根目录的 安装.bat 即可，它会调用本脚本。
# 也可以在 PowerShell 里带参数运行：
#   powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1 [-Speakers] [-SkipModel] [-NoPrompt]
#     -Speakers   同时装“区分说话人”（多下载约 2 GB）
#     -SkipModel  先不下载转写模型（第一次剪的时候再自动下载）
#     -NoPrompt   不问问题，全部用默认（不装说话人区分、不自动装 ffmpeg、下载转写模型）
# 它不会问你要、也不会保存任何 API Key：Key 由你自己写进 .env。
param([switch]$Speakers, [switch]$SkipModel, [switch]$NoPrompt)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Repo ".venv"
$Mirror = "https://pypi.tuna.tsinghua.edu.cn/simple"

function Ask($q, $default) {
    if ($NoPrompt) { return $default }
    $a = Read-Host "$q"
    if ([string]::IsNullOrWhiteSpace($a)) { return $default }
    return $a.Trim().ToLower().StartsWith("y")
}

function Find-Python {
    foreach ($c in @("py -3.12", "py -3.11", "py -3.10", "py -3.13", "python")) {
        $parts = $c.Split(" ", 2)
        try {
            if ($parts.Count -gt 1) { $v = & $parts[0] $parts[1] -c "import sys;print('%d.%d'%sys.version_info[:2])" 2>$null }
            else { $v = & $parts[0] -c "import sys;print('%d.%d'%sys.version_info[:2])" 2>$null }
            if ($v -and [version]$v -ge [version]"3.10" -and [version]$v -lt [version]"3.14") { return $c }
        } catch {}
    }
    return $null
}

function Pip-Install($vpy, $req) {
    & $vpy -m pip install -r $req -q --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) {
        Write-Host "    默认源下载失败，换清华镜像重试 ..."
        & $vpy -m pip install -r $req -q --disable-pip-version-check -i $Mirror
        if ($LASTEXITCODE -ne 0) { throw "Python 包安装失败。检查网络后重新双击 安装.bat。" }
    }
}

Write-Host "==== CutPost AI 安装 ===="
Write-Host "1/6 找 Python 3.10-3.13 ..."
$py = Find-Python
if (-not $py) {
    Write-Host "    没找到 Python。"
    if (Ask "    要用 winget 自动安装 Python 3.12 吗？(y/N)" $false) {
        winget install -e --id Python.Python.3.12 --accept-source-agreements
        Write-Host "    装好后请关掉这个窗口，重新双击 安装.bat。"; exit 0
    }
    Write-Host "    请先装 Python 3.12：https://www.python.org/downloads/ （安装时勾选 Add python.exe to PATH），再重新双击 安装.bat。"
    exit 1
}
Write-Host "    用 $py"

Write-Host "2/6 建虚拟环境 .venv 并安装 Python 包（第一次约 3-5 分钟）..."
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
    $parts = $py.Split(" ", 2)
    if ($parts.Count -gt 1) { & $parts[0] $parts[1] -m venv $Venv } else { & $parts[0] -m venv $Venv }
}
$vpy = Join-Path $Venv "Scripts\python.exe"
if (-not $Speakers -and -not $NoPrompt) {
    $Speakers = Ask "    要装“区分说话人”吗？文字稿会标出是谁说的，多下载约 2 GB。(y/N)" $false
}
if ($Speakers) { Pip-Install $vpy (Join-Path $Repo "requirements-speakers.txt") }
else { Pip-Install $vpy (Join-Path $Repo "requirements.txt") }
Write-Host "    Python 包装好了。"

Write-Host "3/6 检查 ffmpeg ..."
$ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
$wg = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg*\ffmpeg-*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue
if ($ff -or $wg) { Write-Host "    有 ffmpeg。" }
else {
    Write-Host "    没找到 ffmpeg（剪音频必须用）。"
    if (Ask "    要用 winget 自动安装 ffmpeg 吗？(y/N)" $false) { winget install -e --id Gyan.FFmpeg --accept-source-agreements }
    else { Write-Host "    之后自己运行：winget install Gyan.FFmpeg" }
}

Write-Host "4/6 准备 .env（放 API Key 的文件，只在你电脑上，不会上传）..."
$envFile = Join-Path $Repo ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $Repo ".env.example") $envFile
    Write-Host "    已从 .env.example 复制出 .env。请用记事本打开它，把 CUTPOST_LLM_API_KEY= 后面换成你的 Key。"
    if (Ask "    现在用记事本打开 .env 吗？(y/N)" $false) { Start-Process notepad $envFile }
} else { Write-Host "    .env 已存在，不动它。" }

Write-Host "5/6 下载转写模型（faster-whisper，约 1.6 GB，只下一次）..."
if ($SkipModel) { Write-Host "    跳过；第一次剪的时候会自动下载。" }
else {
    $dl = "import os,sys; sys.path.insert(0, r'$Repo\scripts'); from pcut import config; from faster_whisper import WhisperModel; WhisperModel(config.WHISPER_MODEL, device='cpu', compute_type='int8'); print('    模型就绪：' + config.WHISPER_MODEL)"
    & $vpy -c $dl
    if ($LASTEXITCODE -ne 0) {
        Write-Host "    下载失败，换国内镜像 hf-mirror.com 重试 ..."
        $env:HF_ENDPOINT = "https://hf-mirror.com"
        & $vpy -c $dl
        if ($LASTEXITCODE -ne 0) { Write-Host "    还是失败。可以先跳过：在 .env 里加一行 HF_ENDPOINT=https://hf-mirror.com，第一次剪时会再下载。" }
        else { Write-Host "    提示：以后也走镜像的话，在 .env 里加一行 HF_ENDPOINT=https://hf-mirror.com" }
    }
}

Write-Host "6/6 自检 ..."
& (Join-Path $Repo "cutpost.bat") doctor
Write-Host ""
Write-Host "装好了。用法："
Write-Host "  剪一期：把录音文件拖到 拖录音到这里剪.bat 上；或运行  cutpost.bat cut <录音> <本期文件夹>"
Write-Host "  只出推文：cutpost.bat draft <本期文件夹> --transcript <文字稿>"
