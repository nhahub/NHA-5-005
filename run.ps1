# VoiceDine AI - Portable Local Run Script
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  Starting VoiceDine AI (Backend + Frontend)" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

# 1. Resolve Python executable
$pythonExe = if (Test-Path "$PSScriptRoot\.venv\Scripts\python.exe") {
    "$PSScriptRoot\.venv\Scripts\python.exe"
} elseif (Test-Path "$PSScriptRoot\backend\.venv\Scripts\python.exe") {
    "$PSScriptRoot\backend\.venv\Scripts\python.exe"
} else {
    "python"
}

# 2. Resolve npm executable
$npmCmd = if (Get-Command npm -ErrorAction SilentlyContinue) {
    "npm"
} elseif (Test-Path "D:\Node.js\npm.cmd") {
    "D:\Node.js\npm.cmd"
} elseif (Test-Path "C:\Program Files\nodejs\npm.cmd") {
    "C:\Program Files\nodejs\npm.cmd"
} else {
    "npm"
}

# 3. Launch FastAPI Backend on 0.0.0.0:8000
Write-Host "[1/2] Starting FastAPI Backend on http://0.0.0.0:8000 ..." -ForegroundColor Yellow
$backendProcess = Start-Process -FilePath $pythonExe `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000" `
    -WorkingDirectory "$PSScriptRoot\backend" `
    -PassThru

# 4. Launch Next.js Frontend on 0.0.0.0:3000
Write-Host "[2/2] Starting Next.js Frontend on http://0.0.0.0:3000 ..." -ForegroundColor Yellow
$nodeDir = Split-Path $npmCmd -Parent
$frontendCmd = if ($nodeDir) {
    "`$env:PATH = '$nodeDir;' + `$env:PATH; & '$npmCmd' run dev"
} else {
    "& '$npmCmd' run dev"
}
$frontendProcess = Start-Process -FilePath "powershell.exe" `
    -ArgumentList "-NoExit", "-Command", $frontendCmd `
    -WorkingDirectory "$PSScriptRoot\frontend" `
    -PassThru

Write-Host "`nBoth services are starting!" -ForegroundColor Green
Write-Host " - Interactive Phone Handset: http://localhost:3000/live-calls" -ForegroundColor Cyan
Write-Host " - Kitchen Display System:    http://localhost:3000/orders" -ForegroundColor Cyan
Write-Host " - Menu & RAG Manager:        http://localhost:3000/menu" -ForegroundColor Cyan
Write-Host " - Telephony Dashboard:       http://localhost:3000" -ForegroundColor White
Write-Host " - FastAPI Backend API:       http://localhost:8000" -ForegroundColor White
Write-Host " - Interactive Swagger Docs:  http://localhost:8000/docs" -ForegroundColor White
Write-Host "`nNetwork Access (from any phone or tablet on WiFi):" -ForegroundColor Yellow
Write-Host " - Open http://<YOUR_COMPUTER_IP>:3000 on your mobile or tablet browser." -ForegroundColor White
Write-Host "`nDemo Credentials:" -ForegroundColor Yellow
Write-Host " - Email:    admin@burgpalace.com" -ForegroundColor White
Write-Host " - Password: password123`n" -ForegroundColor White
