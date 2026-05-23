Write-Host "=== LuaAI Windows Installer ===" -ForegroundColor Cyan
Write-Host ""

# Проверка Windows
Write-Host "Step 1: Checking OS..." -ForegroundColor Yellow
& .\scripts\check_windows.ps1
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Windows required!" -ForegroundColor Red
    exit 1
}

# Проверка Docker
Write-Host "`nStep 2: Checking Docker..." -ForegroundColor Yellow
if (!(Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: Docker not installed!" -ForegroundColor Red
    Write-Host "Install Docker Desktop: https://www.docker.com/products/docker-desktop" -ForegroundColor Yellow
    exit 1
}

$dockerVersion = docker --version
Write-Host "✓ Docker detected: $dockerVersion" -ForegroundColor Green

# Проверка Docker Compose
if (!(Get-Command docker-compose -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: Docker Compose not installed!" -ForegroundColor Red
    exit 1
}

Write-Host "✓ Docker Compose detected" -ForegroundColor Green

# Проверка режима Docker
Write-Host "`nStep 4: Checking Docker engine mode..." -ForegroundColor Yellow
$dockerOS = & docker info --format '{{.OSType}}' 2>$null
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($dockerOS)) {
    Write-Host "ERROR: Unable to determine Docker engine OS type." -ForegroundColor Red
    Write-Host "Make sure Docker Desktop is running and accessible." -ForegroundColor Yellow
    exit 1
}

if ($dockerOS -ne 'windows') {
    Write-Host "ERROR: Docker is running Linux containers." -ForegroundColor Red
    Write-Host "Switch Docker Desktop to Windows containers and retry." -ForegroundColor Yellow
    Write-Host "You can also verify with: docker info --format '{{.OSType}}'" -ForegroundColor Gray
    exit 1
}

Write-Host "✓ Docker engine is Windows containers" -ForegroundColor Green

# Создание .env если нет
Write-Host "`nStep 3: Checking .env file..." -ForegroundColor Yellow
if (!(Test-Path ".env")) {
    Write-Host "Creating .env from .env.example..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "✓ .env created" -ForegroundColor Green
}
else {
    Write-Host "✓ .env exists" -ForegroundColor Green
}

# Сборка Docker образа
Write-Host "`nStep 5: Building Docker image..." -ForegroundColor Yellow
docker-compose build

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Docker build failed!" -ForegroundColor Red
    exit 1
}

Write-Host "✓ Docker image built" -ForegroundColor Green

# Применение миграций
Write-Host "`nStep 6: Running database migrations..." -ForegroundColor Yellow
docker-compose run --rm web python manage.py migrate

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Migrations failed!" -ForegroundColor Red
    exit 1
}

Write-Host "✓ Migrations complete" -ForegroundColor Green

# Создание суперпользователя
Write-Host "`nStep 7: Create superuser?" -ForegroundColor Yellow
$createSuperuser = Read-Host "Create admin user? (y/n)"
if ($createSuperuser -eq "y" -or $createSuperuser -eq "yes") {
    docker-compose run --rm web python manage.py createsuperuser
}

# Запуск
Write-Host "`n=== Installation Complete ===" -ForegroundColor Green
Write-Host ""
Write-Host "Starting LuaAI..." -ForegroundColor Cyan
Write-Host ""
Write-Host "Access:" -ForegroundColor Yellow
Write-Host "  Application: http://localhost:8080/" -ForegroundColor Cyan
Write-Host "  Admin panel: http://localhost:8080/admin/" -ForegroundColor Cyan
Write-Host ""
Write-Host "Press Ctrl+C to stop" -ForegroundColor Gray
Write-Host ""

docker-compose up
