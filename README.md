# A股投资决策与复盘助手

一个面向中国境内个人投资者的开源、自托管、多用户投资工作台。它保存“判断—计划—
行动前确认—成交—投资周期—复盘”的完整证据链，帮助用户减少冲动决策并持续复盘。

> 本项目不是荐股、投顾、自动交易或收益承诺工具。市场数据可能延迟或错误，所有投资
> 决策和交易均由用户在外部券商独立完成。

## 能力边界

- 支持沪深主板、创业板、科创板和沪深场内股票 ETF，币种为人民币。
- 判断采用可编辑草稿与不可变正式版本；计划、确认、成交互不冒充。
- 成交、费用、现金和公司行动是账户事实，持仓和投资周期可由事实重建。
- 支持 T+1 可卖数量、移动加权平均成本、部分卖出、清仓再买和复盘时间线。
- 标准 CSV 无供应商可用；Tushare 由实例管理员自行配置。
- AI 默认关闭，输出先作为可追溯草稿，用户确认后也不会自动变成正式投资记录。
- 券商连接器只有 HTTPS GET 读取能力；项目没有下单、撤单、转账或自动交易接口。

明确不包含：回测、策略寻优、荐股、实时监控、券商交易写入、复杂量化风险和旧系统迁移。

## 快速启动

前置条件：Docker Desktop 与 Docker Compose v2。

```text
复制 .env.example 为 .env，并替换其中的本地密钥和密码
docker compose up --build -d
```

浏览器打开 `http://127.0.0.1:8080`。开发环境注册页可自动使用临时邮箱验证码；生产
环境必须配置邮件服务，且启动校验会拒绝默认密钥、不安全 Cookie 或明文前端地址。

主要服务：

- Web：React、TypeScript、Vite
- API：FastAPI、Pydantic 2、SQLAlchemy 2
- 数据：PostgreSQL、Redis、MinIO
- 后台任务：Celery Worker 与 Scheduler

生产 HTTPS、备份和恢复见 [基础设施说明](infrastructure/README.md)。完整产品、数据、
接口与阶段设计见 [建设蓝图](docs/A股投资决策与复盘网页版建设蓝图.md)。

## 验证

```text
cd backend
uv sync --extra dev
uv run ruff check app migrations tests
uv run mypy app
RUN_DB_TESTS=1 uv run pytest

cd ../frontend
npm ci
npm run typecheck
npm run lint
npm test
npm run build
npm run test:e2e
```

数据库测试需要已迁移的 PostgreSQL。持续集成会执行迁移、后端测试、前端测试、生产
构建和 Playwright 主流程。

## 安全与贡献

安全问题请遵循 [SECURITY.md](SECURITY.md)，贡献流程见
[CONTRIBUTING.md](CONTRIBUTING.md)。项目以 MIT License 发布。
