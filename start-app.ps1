# ============================================================
#  学生刷脸考勤系统 · 一键启动（后端 + 前端）
#  由同目录下的「启动.bat」双击调用
#
#  主模式做的事：
#    1) 清掉环境里注入的坏代理与垫片变量（实测会导致 npm 下载中断）
#    2) 检查 .venv 与前端依赖（前端依赖缺失时自动装）
#    3) 各开一个新窗口，分别跑后端(8000)与前端(5173)
#    4) 等两个端口都就绪后，自动打开浏览器
#
#  子窗口模式的秘密：本脚本会用 -File 参数把自己再拉起一次，
#  并带上 -Run backend / -Run frontend。也就是说，
#  「子窗口里跑的命令」和「你手敲的命令」是同一套代码，
#  不需要把命令拼成字符串塞给新窗口（那一步最容易出转义问题）。
#
#  【维护须知】
#   - 本文件必须保存为 UTF-8 **带 BOM**，否则 PowerShell 5.1 读中文会乱码。
#   - 脚本内不写死任何项目路径，全部由 $PSScriptRoot 推导 ——
#     所以项目放在哪、路径含不含中文都不影响。
# ============================================================

param(
    [ValidateSet('', 'backend', 'frontend')]
    [string]$Run = ''
)

$ErrorActionPreference = 'Continue'

# ---------- 清除坏代理 + 垫片注入（本机实测过的坑，两种模式都清一次） ----------
foreach ($v in @('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'PYTHONPATH')) {
    Remove-Item -LiteralPath "Env:$v" -ErrorAction SilentlyContinue
}

$root         = $PSScriptRoot
$frontend     = Join-Path $root 'frontend'
$venvPython   = Join-Path $root '.venv\Scripts\python.exe'
$backendPort  = 8000
$frontendPort = 5173
$url          = "http://127.0.0.1:$frontendPort/students"

function Write-Line {
    param([string]$Message, [string]$Color = 'Gray')
    Write-Host $Message -ForegroundColor $Color
}

function Pause-Exit {
    param([int]$Code = 0)
    Write-Host ""
    Read-Host '按回车键关闭本窗口'
    exit $Code
}

function Test-Port {
    param([int]$Port)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $client.Connect('127.0.0.1', $Port)
        return $true
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Wait-Port {
    param([int]$Port, [int]$TimeoutSec)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-Port $Port) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

# 开一个新窗口，让本脚本以「子窗口模式」运行某个服务。
# 用 -File + -Run 传参，不拼接任何命令字符串 —— 转义风险为零。
function Start-ServiceWindow {
    param([string]$Role, [string]$WorkDir)
    Start-Process -FilePath 'powershell' `
        -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-Run', $Role `
        -WorkingDirectory $WorkDir
}

# ============================================================
#  子窗口模式：只负责把服务跑起来（前台运行，关窗口 = 停服务）
# ============================================================
if ($Run -eq 'backend') {
    try { $Host.UI.RawUI.WindowTitle = '后端 :8000' } catch { }
    Set-Location $root
    Write-Host ""
    Write-Line '后端（FastAPI）启动中：http://127.0.0.1:8000' 'Cyan'
    Write-Line '接口文档：http://127.0.0.1:8000/docs' 'DarkGray'
    Write-Line '（关掉本窗口、或按 Ctrl+C 即可停止后端）' 'DarkGray'
    Write-Host ""
    & $venvPython -m uvicorn main:app --reload --port $backendPort
    Write-Host ""
    Write-Line '后端已退出。' 'Yellow'
    Pause-Exit 0
}

if ($Run -eq 'frontend') {
    try { $Host.UI.RawUI.WindowTitle = '前端 :5173' } catch { }
    Set-Location $frontend
    Write-Host ""
    Write-Line '前端（Vite）启动中：http://127.0.0.1:5173' 'Cyan'
    Write-Line '（关掉本窗口、或按 Ctrl+C 即可停止前端）' 'DarkGray'
    Write-Host ""
    npm run dev
    Write-Host ""
    Write-Line '前端已退出。' 'Yellow'
    Pause-Exit 0
}

# ============================================================
#  主模式：检查 -> 开窗口 -> 等就绪 -> 开浏览器
# ============================================================
Write-Host ""
Write-Line '==================================================' 'Cyan'
Write-Line '          学生刷脸考勤系统  一键启动' 'Cyan'
Write-Line '==================================================' 'Cyan'
Write-Host ""

# ---------- 环境检查 ----------
if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Line '[X] 找不到项目虚拟环境：' 'Red'
    Write-Line "    $venvPython" 'Red'
    Write-Line '    请在本脚本所在目录执行：python -m venv .venv  然后装好依赖。' 'Yellow'
    Pause-Exit 1
}
Write-Line '[OK] 后端虚拟环境就绪' 'Green'

if (-not (Test-Path -LiteralPath (Join-Path $frontend 'package.json'))) {
    Write-Line '[X] 找不到前端目录 frontend\' 'Red'
    Write-Line '    请把本脚本放在项目根目录（与 frontend 文件夹同级）。' 'Yellow'
    Pause-Exit 1
}

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Line '[X] 未检测到 Node.js，请先安装（建议 20 或更高）：https://nodejs.org/zh-cn' 'Red'
    Pause-Exit 1
}
Write-Line "[OK] Node.js $((& node -v).Trim())" 'Green'

# ---------- 前端依赖：缺了才装 ----------
$viteBin = Join-Path $frontend 'node_modules\.bin\vite.CMD'
if (-not (Test-Path -LiteralPath $viteBin)) {
    Write-Host ""
    Write-Line '[..] 前端依赖不完整，正在安装（首次可能要几分钟，请稍候）...' 'Yellow'
    $env:PUPPETEER_SKIP_DOWNLOAD = '1'
    Push-Location $frontend
    & npm install --registry https://registry.npmmirror.com
    $installCode = $LASTEXITCODE
    Pop-Location
    if ($installCode -ne 0) {
        Write-Line '[X] 前端依赖安装失败。请检查网络后重试，或手动在 frontend 目录执行 npm install。' 'Red'
        Pause-Exit 1
    }
    Write-Line '[OK] 前端依赖安装完成' 'Green'
} else {
    Write-Line '[OK] 前端依赖已就绪' 'Green'
}

# ---------- 端口探测：两个都在跑就直接开浏览器 ----------
$backendUp  = Test-Port $backendPort
$frontendUp = Test-Port $frontendPort

if ($backendUp -and $frontendUp) {
    Write-Host ""
    Write-Line '[i] 前后端都已在运行，直接打开浏览器。' 'Yellow'
    Start-Process $url
    Start-Sleep -Seconds 2
    Pause-Exit 0
}

# ---------- 缺哪个就开哪个 ----------
Write-Host ""
if (-not $backendUp) {
    Write-Line "[..] 正在新窗口启动后端（$backendPort）..." 'Cyan'
    Start-ServiceWindow -Role 'backend' -WorkDir $root
} else {
    Write-Line "[i] 后端（$backendPort）已在运行，跳过。" 'DarkGray'
}

if (-not $frontendUp) {
    Write-Line "[..] 正在新窗口启动前端（$frontendPort）..." 'Cyan'
    Start-ServiceWindow -Role 'frontend' -WorkDir $frontend
} else {
    Write-Line "[i] 前端（$frontendPort）已在运行，跳过。" 'DarkGray'
}

# ---------- 等就绪（轮询端口，不死等固定秒数） ----------
Write-Host ""
Write-Line '等待服务就绪（后端最长 60 秒，前端最长 180 秒）...' 'Cyan'
$okBack  = Wait-Port $backendPort 60
$okFront = Wait-Port $frontendPort 180

Write-Host ""
if ($okBack)  { Write-Line "[OK] 后端已就绪  http://127.0.0.1:$backendPort" 'Green' }
else          { Write-Line '[X] 后端启动超时，请看「后端 :8000」那个窗口里的报错。' 'Red' }

if ($okFront) { Write-Line "[OK] 前端已就绪  http://127.0.0.1:$frontendPort" 'Green' }
else          { Write-Line '[X] 前端启动超时，请看「前端 :5173」那个窗口里的报错。' 'Red' }

if ($okBack -and $okFront) {
    Write-Host ""
    Write-Line "正在打开浏览器：$url" 'Cyan'
    Start-Process $url
}

Write-Host ""
Write-Line '--------------------------------------------------' 'DarkGray'
Write-Line '两个服务窗口已经开好了，不要关掉它们。' 'Yellow'
Write-Line '用完要停服务：切到那两个窗口，各按一次 Ctrl+C。' 'Yellow'
Write-Line "页面地址：$url" 'Yellow'
Write-Line '--------------------------------------------------' 'DarkGray'
Pause-Exit 0
