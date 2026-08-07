param(
    [Parameter(Mandatory = $true)][string]$BackupDirectory,
    [Parameter(Mandatory = $true)][ValidateSet("我确认覆盖当前实例")][string]$Confirmation
)

$ErrorActionPreference = "Stop"
$project = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$source = (Resolve-Path -LiteralPath $BackupDirectory).Path
$manifest = Get-Content -LiteralPath (Join-Path $source "manifest.json") -Raw | ConvertFrom-Json
foreach ($entry in $manifest) {
    $actual = (Get-FileHash -LiteralPath (Join-Path $source $entry.file) -Algorithm SHA256).Hash.ToLower()
    if ($actual -ne $entry.sha256) { throw "备份校验失败：$($entry.file)" }
}
docker compose --project-directory $project stop api worker scheduler web
if ($LASTEXITCODE -ne 0) { throw "停止应用服务失败。" }
$database = $env:POSTGRES_DB; if (-not $database) { $database = "investment" }
$dbUser = $env:POSTGRES_USER; if (-not $dbUser) { $dbUser = "investment" }
$dump = Join-Path $source "postgres.dump"
$arguments = @("compose", "--project-directory", $project, "exec", "-T", "postgres", "pg_restore", "-U", $dbUser, "-d", $database, "--clean", "--if-exists")
$process = Start-Process docker -ArgumentList $arguments -RedirectStandardInput $dump -NoNewWindow -PassThru -Wait
if ($process.ExitCode -ne 0) { throw "PostgreSQL 恢复失败，应用服务保持停止。" }
$minioId = (docker compose --project-directory $project ps -q minio).Trim()
if (-not $minioId) { throw "MinIO 容器未运行。" }
docker run --rm --volumes-from $minioId -v "${source}:/backup:ro" alpine sh -c "find /data -mindepth 1 -maxdepth 1 -exec rm -rf -- {} + && tar xzf /backup/minio.tar.gz -C /data"
if ($LASTEXITCODE -ne 0) { throw "对象存储恢复失败，应用服务保持停止。" }
docker compose --project-directory $project up -d
