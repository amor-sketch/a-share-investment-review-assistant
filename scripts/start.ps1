[CmdletBinding()]
param(
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$environmentFile = Join-Path $projectRoot ".env"
$exampleFile = Join-Path $projectRoot ".env.example"
$applicationUrl = "http://127.0.0.1:8080"

function New-RandomSecret {
    param([int]$Bytes = 48)
    $buffer = New-Object byte[] $Bytes
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $generator.GetBytes($buffer)
    }
    finally {
        $generator.Dispose()
    }
    return [Convert]::ToBase64String($buffer).Replace("+", "-").Replace("/", "_").TrimEnd("=")
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker was not found. Install and start Docker Desktop, then try again."
}

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Desktop is not ready. Start it, wait until it is ready, then try again."
}

if (-not (Test-Path -LiteralPath $environmentFile)) {
    $existingDataVolume = docker volume ls --format "{{.Name}}" |
        Where-Object { $_ -eq "investment-review-assistant_postgres_data" }
    $content = Get-Content -Raw -LiteralPath $exampleFile
    if ($existingDataVolume) {
        # Older local releases did not create .env. Keep their local-only
        # credentials so PostgreSQL and encrypted records remain readable.
        $legacySecret = "development-only-change-me-at-least-32-characters"
        $content = $content.Replace("replace-with-at-least-32-random-characters-here", $legacySecret)
        $content = $content.Replace("replace-with-an-independent-random-secret", $legacySecret)
        $content = $content.Replace("replace-with-a-random-database-password", "investment")
        $content = $content.Replace("replace-with-a-long-local-password", "investment-local-password")
        Write-Warning "Existing data was detected. Legacy local keys were preserved for compatibility."
    }
    else {
        $content = $content.Replace(
            "replace-with-at-least-32-random-characters-here",
            (New-RandomSecret)
        )
        $content = $content.Replace(
            "replace-with-an-independent-random-secret",
            (New-RandomSecret)
        )
        $content = $content.Replace(
            "replace-with-a-random-database-password",
            (New-RandomSecret 36)
        )
        $content = $content.Replace(
            "replace-with-a-long-local-password",
            (New-RandomSecret 36)
        )
    }
    $utf8WithoutBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($environmentFile, $content, $utf8WithoutBom)
    Write-Host "Created a local .env file. Git ignores this file." -ForegroundColor Green
}

Push-Location $projectRoot
try {
    Write-Host "Starting Toulv. The first build may take a few minutes..." -ForegroundColor Cyan
    docker compose up --build --detach
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Compose failed to start the application."
    }

    $ready = $false
    for ($attempt = 0; $attempt -lt 90; $attempt++) {
        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri $applicationUrl -TimeoutSec 3
            if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 500) {
                $ready = $true
                break
            }
        }
        catch {
            Start-Sleep -Seconds 2
        }
    }

    if (-not $ready) {
        docker compose ps
        throw "The application did not become ready in time. Review the service status above."
    }

    Write-Host "Toulv is ready: $applicationUrl" -ForegroundColor Green
    if (-not $NoBrowser) {
        Start-Process $applicationUrl
    }
}
finally {
    Pop-Location
}
