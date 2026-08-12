# 部署、备份与恢复

本地 Windows 首选双击 `start-windows.cmd`，macOS/Linux 使用 `./scripts/start.sh`。
脚本会生成被 Git 忽略的 `.env` 随机密钥，再执行 Docker Compose。生产环境使用：

```text
docker compose -f compose.yaml -f compose.production.yaml up --build -d
```

生产启动必须显式提供 `APP_DOMAIN`、独立的 `APP_SECRET_KEY`、
`APP_DATA_ENCRYPTION_KEY`、PostgreSQL 与 MinIO 强密码。Caddy 自动申请并续期
HTTPS 证书；数据库、Redis、MinIO、API 和 Web 不映射宿主端口。

Windows 备份：

```text
.\infrastructure\backup.ps1 -Destination E:\investment-backups
```

恢复会覆盖当前实例，先校验 SHA-256，再停止应用服务：

```text
.\infrastructure\restore.ps1 -BackupDirectory E:\investment-backups\时间戳 -Confirmation "我确认覆盖当前实例"
```

至少每季度在隔离实例演练一次恢复。备份目录必须位于项目之外，并由操作系统或
云端存储实施访问控制、静态加密、异地复制和保留期策略。脚本不复制 `.env` 或密钥。
