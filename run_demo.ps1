Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   DNSC e-CLEARANCE HUB - LIVE DEMONSTRATION WALKTHROUGH  " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# Ensure fresh drop_folder files
New-Item -ItemType Directory -Force -Path "drop_folder" | Out-Null
Copy-Item -Path "IT312_Final_Project_Starter_Kit\drop_folder\*" -Destination "drop_folder\" -Force

Write-Host "`n[STEP 1] Triggering Automated Multi-Office Ingestion (R1, R5, R9, R14)..." -ForegroundColor Yellow
Write-Host "-> Polling Registrar API (with 503 backoff) + Verifying HMAC Drop Files..."
$import = curl.exe -s -u registrar_admin:RegAdmin!2025 -X POST "http://127.0.0.1:8000/admin/trigger-import?poll_registrar=true" | ConvertFrom-Json
Write-Host "Registrar Poll Stats : $($import.registrar_poll | ConvertTo-Json -Compress)" -ForegroundColor Green
Write-Host "Drop Folder Stats    : $($import.drop_folder | ConvertTo-Json -Compress)" -ForegroundColor Green
Write-Host "Sample Traps Caught  :" -ForegroundColor Magenta
$import.recent_rejections | Select-Object -First 6 | Format-Table source, reason -AutoSize
Read-Host "Press ENTER to continue to Step 2 (Student Inquiry & Holiday Deadline)"

Write-Host "`n[STEP 2] Querying Student 2026-29417 Clearance Status (R6, R11)..." -ForegroundColor Yellow
$student = curl.exe -s "http://127.0.0.1:8000/students/2026-29417/clearance" | ConvertFrom-Json
Write-Host "Student Name       : $($student.full_name) ($($student.program))"
Write-Host "Clearance Deadline : $($student.clearance_deadline) (10 PH Business Days via Nager.Date)"
Write-Host "Fully Cleared?     : $($student.is_fully_cleared)"
$student.offices | Format-Table office, status, remarks, updated_by -AutoSize
Read-Host "Press ENTER to continue to Step 3 (RBAC Security Enforcement)"

Write-Host "`n[STEP 3] Testing Role-Based Access Control (R7, R12)..." -ForegroundColor Yellow
Write-Host "-> Attempting unauthorized sign-off: osa_officer trying to clear LIBRARY..."
$unauth = curl.exe -s -u osa_officer:OsaPass!2025 -X POST "http://127.0.0.1:8000/offices/LIBRARY/sign-off" -H "Content-Type: application/json" -d '{\"student_id\": \"2026-29417\", \"status\": \"CLEARED\"}' | ConvertFrom-Json
Write-Host "Blocked Response (403 Forbidden): $($unauth.detail)" -ForegroundColor Red

Write-Host "`n-> Performing authorized sign-off: osa_officer clearing OSA..."
$auth = curl.exe -s -u osa_officer:OsaPass!2025 -X POST "http://127.0.0.1:8000/offices/OSA/sign-off" -H "Content-Type: application/json" -d '{\"student_id\": \"2026-29417\", \"status\": \"CLEARED\", \"remarks\": \"Good moral standing confirmed\"}' | ConvertFrom-Json
Write-Host "Success Response (200 OK): $($auth | ConvertTo-Json -Compress)" -ForegroundColor Green
Read-Host "Press ENTER to continue to Step 4 (JWT Clearance Slip & Verification)"

Write-Host "`n[STEP 4] Issuing Cryptographic Clearance Slip & Checkpoint Verification (R4, R8, R15)..." -ForegroundColor Yellow
$cleared_student = curl.exe -s "http://127.0.0.1:8000/students/2026-29417/clearance" | ConvertFrom-Json
$token = $cleared_student.clearance_slip_token
Write-Host "Fully Cleared? : $($cleared_student.is_fully_cleared)" -ForegroundColor Green
Write-Host "Issued JWT Slip: $token" -ForegroundColor Cyan

$verify = curl.exe -s "http://127.0.0.1:8000/verify-slip?token=$token" | ConvertFrom-Json
Write-Host "Checkpoint Verification Result: $($verify | ConvertTo-Json -Compress)" -ForegroundColor Green
Read-Host "Press ENTER to continue to Step 5 (Live Revocation Detection)"

Write-Host "`n[STEP 5] Demonstrating Real-Time Slip Revocation (R15)..." -ForegroundColor Yellow
Write-Host "-> OSA Officer places student 2026-29417 back on HOLD..."
curl.exe -s -u osa_officer:OsaPass!2025 -X POST "http://127.0.0.1:8000/offices/OSA/sign-off" -H "Content-Type: application/json" -d '{\"student_id\": \"2026-29417\", \"status\": \"HOLD\", \"remarks\": \"Disciplinary hold\"}' | Out-Null

Write-Host "-> Student attempts to use the previously issued JWT slip at the counter..."
$revoked = curl.exe -s "http://127.0.0.1:8000/verify-slip?token=$token" | ConvertFrom-Json
Write-Host "Checkpoint Rejection (409 Conflict): $($revoked.detail)" -ForegroundColor Red
Read-Host "Press ENTER to continue to Step 6 (Automated Pytest Suite)"

Write-Host "`n[STEP 6] Running Full Pytest Verification Suite (R17)..." -ForegroundColor Yellow
python -m pytest -v
