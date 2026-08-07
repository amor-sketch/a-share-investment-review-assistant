param([Parameter(Mandatory = $true)][string]$Destination)

$ErrorActionPreference = "Stop"
$project = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$backupRoot = [System.IO.Path]::GetFullPath($Destination)
if ($backupRoot -eq $project -or $backupRoot.StartsWith($project + [System.IO.Path]::DirectorySeparatorChar)) {
    throw "备份目录必须位于项目目录之外。"
}
$target = Join-Path $backupRoot ([DateTime]::UtcNow.ToString("yyyyMMddTHHmmssZ"))
New-Item -ItemType Directory -Path $target -Force | Out-Null
$dump = Join-Path $target "postgres.dump"
$database = $env:POSTGRES_DB; if (-not $database) { $database = "investment" }
$dbUser = $env:POSTGRES_USER; if (-not $dbUser) { $dbUser = "investment" }
$arguments = @("compose", "--project-directory", $project, "exec", "-T", "postgres", "pg_dump", "-U", $dbUser, "-d", $database, "-Fc")
$process = Start-Process docker -ArgumentList $arguments -RedirectStandardOutput $dump -NoNewWindow -PassThru -Wait
if ($process.ExitCode -ne 0) { throw "PostgreSQL 备份失败。" }
$minioId = (docker compose --project-directory $project ps -q minio).Trim()
if (-not $minioId) { throw "MinIO 容器未运行。" }
docker run --rm --volumes-from $minioId -v "${target}:/backup" alpine tar czf /backup/minio.tar.gz -C /data .
if ($LASTEXITCODE -ne 0) { throw "对象存储备份失败。" }
$manifest = Get-ChildItem -LiteralPath $target -File | ForEach-Object {
    [pscustomobject]@{ file = $_.Name; sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLower() }
}
$manifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $target "manifest.json") -Encoding utf8
Write-Output $target
