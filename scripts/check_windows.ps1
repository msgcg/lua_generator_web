# Проверка что скрипт запущен на Windows
Write-Host "Checking OS..." -ForegroundColor Cyan

$os = Get-WmiObject -Class Win32_OperatingSystem
if ($os.Caption -notlike "*Windows*") {
    Write-Host "ERROR: This script must be run on Windows" -ForegroundColor Red
    Write-Host "Detected: $($os.Caption)" -ForegroundColor Yellow
    exit 1
}

Write-Host "Windows detected: $($os.Caption)" -ForegroundColor Green
Write-Host "OS Version: $($os.Version)" -ForegroundColor Green
exit 0
