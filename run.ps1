# 분리된 3개 서비스 저장소(backend, ai, frontend)를 각각 새 창으로 띄운다 (Windows PowerShell 7)
# 전제: 같은 상위 폴더 아래에 frontend/, backend/, ai/, infra/ 가 나란히 배치되어 있어야 한다.
#   처음 한 번:  pwsh -File run.ps1 -Setup
#   다음부터:    pwsh -File run.ps1
# 끝낼 때는 열린 창 세 개를 닫는다.
param([switch]$Setup)
$ErrorActionPreference = "Stop"

$workspace = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $workspace "backend"
$aiDir = Join-Path $workspace "ai"
$frontendDir = Join-Path $workspace "frontend"

foreach ($dir in @($backendDir, $aiDir, $frontendDir)) {
    if (-not (Test-Path $dir)) {
        throw "필수 저장소 폴더가 없습니다: $dir (frontend, backend, ai, infra 를 같은 상위 폴더에 클론하세요)"
    }
}

# Spring Boot 4 는 JDK 17 이상이 필요하다. JAVA_HOME 이 없으면 IntelliJ 가 받아 둔 JDK 를 찾아 본다
if (-not $env:JAVA_HOME) {
    $jdk = Get-ChildItem "$HOME\.jdks" -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '(17|21|25)' } | Select-Object -First 1
    if ($jdk) { $env:JAVA_HOME = $jdk.FullName }
}

$venvDir = Join-Path $aiDir ".venv"
$py = Join-Path $venvDir "Scripts\python.exe"

if ($Setup) {
    if (-not (Test-Path $venvDir)) { py -3.12 -m venv $venvDir }
    & $py -m pip install -r (Join-Path $aiDir "requirements.txt")
    $aiEnv = Join-Path $aiDir ".env"
    if (-not (Test-Path $aiEnv)) {
        Copy-Item (Join-Path $aiDir ".env.example") $aiEnv
        Write-Host "ai\.env 를 만들었습니다. OPENAI_API_KEY 를 채워 주세요."
    }
}

if (-not (Test-Path $py)) {
    throw "AI 서버 가상환경이 없습니다: $py — 먼저 'pwsh -File run.ps1 -Setup' 을 실행하세요."
}

Start-Process pwsh -ArgumentList "-NoExit", "-Command", "Set-Location '$backendDir'; `$env:JAVA_HOME='$env:JAVA_HOME'; .\mvnw.cmd spring-boot:run"
Start-Process pwsh -ArgumentList "-NoExit", "-Command", "Set-Location '$aiDir'; & '$py' -m uvicorn app.main:app --port 8000 --reload"
Start-Process pwsh -ArgumentList "-NoExit", "-Command", "Set-Location '$frontendDir'; & '$py' -m http.server 5500"
Write-Host "화면 http://localhost:5500  ·  Spring http://localhost:8080/swagger-ui/index.html  ·  FastAPI http://localhost:8000/docs"
