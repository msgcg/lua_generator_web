# Установка Python 3.14.3, если Python не установлен или версия ниже 3.11

Write-Host "=== Python Installer ===" -ForegroundColor Cyan
Write-Host ""

# Проверка наличия Python
Write-Host "Checking for Python..." -ForegroundColor Yellow

$pythonExe = Get-Command python -ErrorAction SilentlyContinue

if ($pythonExe) {
    # Python найден, проверяем версию
    $pythonVersion = & python --version 2>&1
    Write-Host "Found: $pythonVersion" -ForegroundColor Green
    

    $versionMatch = $pythonVersion -match 'Python (\d+)\.(\d+)\.(\d+)'
    if ($versionMatch) {
        $major = [int]$matches[1]
        $minor = [int]$matches[2]
        $patch = [int]$matches[3]
        
        Write-Host "Version: $major.$minor.$patch" -ForegroundColor Cyan
        
        # Проверка минимальной версии (3.11.0)
        if ($major -gt 3 -or ($major -eq 3 -and $minor -ge 11)) {
            Write-Host "✓ Python version is acceptable (3.11+)" -ForegroundColor Green
            Write-Host "Skipping installation" -ForegroundColor Green
            exit 0
        }
        else {
            Write-Host "⚠ Python version too old (< 3.11)" -ForegroundColor Yellow
            Write-Host "Will install Python 3.14.3" -ForegroundColor Yellow
        }
    }
    else {
        Write-Host "⚠ Could not determine Python version" -ForegroundColor Yellow
        Write-Host "Will install Python 3.14.3" -ForegroundColor Yellow
    }
}
else {
    Write-Host "Python not found" -ForegroundColor Yellow
}

# Загрузка и установка Python
Write-Host ""
Write-Host "Downloading Python 3.14.3..." -ForegroundColor Cyan

$pythonUrl = "https://www.python.org/ftp/python/3.14.3/python-3.14.3-amd64.exe"
$pythonInstaller = "C:\python-installer.exe"

try {
    # Загрузка
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest -Uri $pythonUrl -OutFile $pythonInstaller -UseBasicParsing
    Write-Host "✓ Download complete" -ForegroundColor Green
    
    # Установка
    Write-Host ""
    Write-Host "Installing Python..." -ForegroundColor Cyan
    
    Start-Process -FilePath $pythonInstaller `
        -ArgumentList "/quiet", "InstallAllUsers=1", "PrependPath=1", "Include_test=0" `
        -Wait
    
    Write-Host "✓ Installation complete" -ForegroundColor Green
    

    Remove-Item $pythonInstaller -Force
    Write-Host "✓ Installer cleaned up" -ForegroundColor Green
    

    Write-Host ""
    Write-Host "Verifying installation..." -ForegroundColor Yellow
    $newVersion = & python --version 2>&1
    Write-Host "Installed: $newVersion" -ForegroundColor Green
    
}
catch {
    Write-Host "✗ Error: $_" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "=== Python installation complete ===" -ForegroundColor Green
