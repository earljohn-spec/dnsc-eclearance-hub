# ==============================================================================
# Davao del Norte State College (DNSC) - e-Clearance Hub
# One-Click Server Launcher
# ==============================================================================

# 1. Set environment variables in the parent process (inherited by all child windows)
$env:REGISTRAR_API_KEY = "it312-registrar-secret-key"
$env:STARTER_HMAC_KEY = "it312-starter-demo-key-change-me"

Write-Host ">>> Preparing drop folder..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "drop_folder" | Out-Null
Copy-Item -Path "IT312_Final_Project_Starter_Kit\drop_folder\*" -Destination "drop_folder" -Force -Recurse

Write-Host ">>> Launching Mock Registrar API (Port 8001)..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "py -3.12 IT312_Final_Project_Starter_Kit\registrar_mock_api.py"

Start-Sleep -Seconds 2

Write-Host ">>> Launching DNSC e-Clearance Hub FastAPI Server (Port 8000)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", ".\.venv\Scripts\Activate.ps1; uvicorn api.main:app --reload --port 8000"

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "Servers launched successfully!" -ForegroundColor Green
Write-Host "Web Client UI: http://127.0.0.1:8000" -ForegroundColor White
Write-Host "Swagger Docs:  http://127.0.0.1:8000/docs" -ForegroundColor White
Write-Host "Health Check:  http://127.0.0.1:8000/health" -ForegroundColor White
Write-Host "=================================================================" -ForegroundColor Cyan
