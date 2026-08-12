$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

Push-Location $projectRoot
try {
    docker compose stop
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose failed to stop the application."
    }
    Write-Host "The application is stopped. Volumes and account data were preserved." -ForegroundColor Green
}
finally {
    Pop-Location
}
