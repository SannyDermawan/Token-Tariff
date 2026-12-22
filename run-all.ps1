# Windows: right-click > Run with PowerShell, or:  powershell -ExecutionPolicy Bypass -File run-all.ps1
$ErrorActionPreference = "Stop"
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Fill in .env first, then run this again."; notepad .env; exit }
if (-not (Test-Path .venv)) { py -3 -m venv .venv }
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -q -r requirements.txt
& $py -m pytest -q
& $py -m harness.run_matrix
& $py -m harness.summarize
& $py -m harness.verify
Write-Host "Run this script again after the Groq quota resets. It continues where it stopped."
