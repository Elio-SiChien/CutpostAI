# CutPost AI 安装脚本（Windows）。平时双击仓库根目录的 安装.bat 即可，它会调用本脚本。
# 默认什么都不问：自动找 Python、自动装 ffmpeg（winget）、只请用户粘贴阿里云百炼 Key。
# 高级用法（一般用不到）：
#   powershell -ExecutionPolicy Bypass -File scripts\install_windows.ps1 [-Local] [-Speakers] [-SkipModel] [-NoPrompt]
#     -Local      另外装“本机转写”（faster-whisper，录音不出电脑，多下载约 2 GB）
#     -Speakers   本机转写时再装“区分说话人”（又多约 2 GB）
#     -SkipModel  装了本机转写但先不下载模型
#     -NoPrompt   连 Key 也不问（之后自己写进 .env）
# Key 只会写进本机的 .env（已被 .gitignore 排除，不会上传）。
param([switch]$Local, [switch]$Speakers, [switch]$SkipModel, [switch]$NoPrompt)
$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Repo ".venv"
$Mirror = "https://pypi.tuna.tsinghua.edu.cn/simple"
$UseLocal = [bool]$Local -or [bool]$Speakers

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
Write-Host "1/5 找 Python 3.10-3.13 ..."
$py = Find-Python
if (-not $py) {
    Write-Host "    没找到 Python，自动安装 Python 3.12 ..."
    try { winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements } catch {}
    Write-Host "    装好后请关掉这个窗口，重新双击 安装.bat。"
    Write-Host "    （自动安装失败的话：到 https://www.python.org/downloads/ 下载 Python 3.12，安装时勾选 Add python.exe to PATH）"
    exit 0
}
Write-Host "    用 $py"

Write-Host "2/5 建虚拟环境 .venv ..."
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
    $parts = $py.Split(" ", 2)
    if ($parts.Count -gt 1) { & $parts[0] $parts[1] -m venv $Venv } else { & $parts[0] -m venv $Venv }
}
$vpy = Join-Path $Venv "Scripts\python.exe"
if ($Speakers) { Pip-Install $vpy (Join-Path $Repo "requirements-speakers.txt"); Write-Host "    本机转写 + 区分说话人 装好了。" }
elseif ($Local) { Pip-Install $vpy (Join-Path $Repo "requirements-local.txt"); Write-Host "    本机转写 装好了。" }
else { Write-Host "    用阿里云百炼转写，不需要装任何 Python 包、不用下载模型。" }

Write-Host "3/5 检查 ffmpeg ..."
$ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
$wg = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg*\ffmpeg-*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue
if ($ff -or $wg) { Write-Host "    有 ffmpeg。" }
else {
    Write-Host "    没找到 ffmpeg（剪音频必须用），自动安装 ..."
    try { winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements } catch {}
    $wg = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg*\ffmpeg-*\bin\ffmpeg.exe" -ErrorAction SilentlyContinue
    if ($wg) { Write-Host "    ffmpeg 装好了。" }
    else { Write-Host "    ffmpeg 自动安装没成功。之后在 PowerShell 运行：winget install Gyan.FFmpeg" }
}

Write-Host "4/5 填阿里云百炼 Key（只存在本机的 .env，不会上传）..."
$envFile = Join-Path $Repo ".env"
if (-not (Test-Path $envFile)) { Copy-Item (Join-Path $Repo ".env.example") $envFile }
$cur = @(Get-Content $envFile -Encoding UTF8)
$hasKey = $cur | Where-Object { $_ -match '^DASHSCOPE_API_KEY=[\x21-\x7E]+$' }
if ($hasKey) { Write-Host "    .env 里已经有 Key，不动它。" }
elseif (-not $NoPrompt) {
    Write-Host "    还没有 Key：打开 https://bailian.console.aliyun.com ，登录阿里云 → 开通百炼 → 左下角“API-KEY”→ 创建 API-KEY → 复制。"
    $k = ""
    while (-not $k) {
        $k = (Read-Host "    把 Key 粘贴到这里后回车（sk- 开头）").Trim()
        if ($k -and ($k -notmatch '^[\x21-\x7E]+$')) { Write-Host "    这不像 Key（应该是 sk- 开头、没有空格的一串），再粘贴一次。"; $k = "" }
    }
    $out = @(); $done = $false
    foreach ($line in $cur) { if ($line -match '^\s*#?\s*DASHSCOPE_API_KEY=') { $out += "DASHSCOPE_API_KEY=$k"; $done = $true } else { $out += $line } }
    if (-not $done) { $out += "DASHSCOPE_API_KEY=$k" }
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllLines($envFile, [string[]]$out, $utf8)
    Write-Host "    已写进 .env。"
} else { Write-Host "    之后用记事本打开 $envFile ，把 DASHSCOPE_API_KEY= 后面换成你的 Key。" }

if ($UseLocal -and -not $SkipModel) {
    Write-Host "    下载本机转写模型（约 1.6 GB，只下一次）..."
    $dl = "import os,sys; sys.path.insert(0, r'$Repo\scripts'); from pcut import config; from faster_whisper import WhisperModel; WhisperModel(config.WHISPER_MODEL, device='cpu', compute_type='int8'); print('    模型就绪：' + config.WHISPER_MODEL)"
    $env:HF_ENDPOINT = "https://hf-mirror.com"
    & $vpy -c $dl
    if ($LASTEXITCODE -ne 0) { Write-Host "    模型下载失败，第一次剪时会再试。" }
    Write-Host "    要用本机转写，在 .env 里写一行 CUTPOST_ASR=local。"
}

Write-Host "5/5 自检（会连一下阿里云百炼，不上传录音）..."
& (Join-Path $Repo "cutpost.bat") doctor
Write-Host ""
Write-Host "装好了。剪一期：把录音文件拖到 拖录音到这里剪.bat 上；或者在 Codex / Claude Code 里说“用 cutpost 剪这期”。"
