# A股投资决策与复盘网页版建设蓝图

版本：1.0  
状态：阶段 0—8 已实现的基线设计  
范围：沪深主板、创业板、科创板及沪深场内股票 ETF，人民币账户

## 1. 产品原则与边界

系统服务于个人投资决策留痕与复盘，不预测收益、不荐股、不代替券商、不自动交易。
正式事实必须区分“用户当时知道什么、打算做什么、确认了什么、实际发生了什么”。

第一版不包含实时行情、旧数据迁移、历史兼容、回测、策略寻优、复杂量化风险、券商
写接口或多币种。旧系统只用于核对业务理念，SQLite、美股、长桥、OpenBB、回测和旧
原生页面均未继承。新版验收后，旧代码从开源工作树移除。

## 2. 信息架构、路由与交互

一级入口固定为“今日、自选、组合、复盘”。通知、数据导入、个人设置、帮助为辅助
入口，管理员另有独立 `/admin` 布局和权限守卫。

```mermaid
flowchart LR
  A["登录 / 注册"] --> T["今日 /today"]
  T --> W["自选 /watchlist"]
  T --> P["组合 /portfolio"]
  T --> R["复盘 /review/investments"]
  W --> S["统一股票详情 /stocks/:instrumentId"]
  P --> S
  S --> O["概览"]
  S --> J["判断"]
  S --> L["计划"]
  S --> H["持仓"]
  S --> X["历史"]
  T -.辅助.-> N["通知"]
  T -.辅助.-> I["导入"]
  T -.辅助.-> C["设置"]
  T -.管理员.-> M["/admin"]
```

桌面端为固定侧栏、顶部搜索、中央内容区和按需详情；手机端为四项底部导航。表格在窄
屏变为卡片，关键操作保持至少 44px 触控尺寸。搜索、自选和组合中的同一证券全部跳转
同一股票 URL，避免产生多个相互矛盾的详情页。

### 2.1 页面清单与状态

| 页面 | 路由 | 主要状态 |
|---|---|---|
| 注册、登录 | `/auth/register`、`/auth/login` | 表单、验证中、限流、凭据错误、待验证 |
| 今日 | `/today` | 待复核、计划触发、通知、空工作台、局部加载失败 |
| 自选 | `/watchlist` | 搜索、关注状态、空清单、重复代码合并 |
| 股票详情 | `/stocks/:instrumentId` | 五标签、草稿、正式版本、无持仓、停牌/退市 |
| 组合 | `/portfolio` | 账户、现金、持仓卡、手工成交、公司行动、无计划成交 |
| 复盘 | `/review/investments` | 开放/关闭周期、草稿、正式版本、空周期 |
| 数据导入 | `/imports` | 上传、映射、预检、重复、错误、确认、完成 |
| 通知 | `/notifications` | 未读、已读、空列表、重复通知去重 |
| 个人设置 | `/settings/profile` | 券商只读连接、数据导出、永久注销 |
| 管理后台 | `/admin` | 数据源、同步任务、市场规则、无权限 |

所有提交按钮在请求中禁用；写请求使用 `Idempotency-Key`，编辑使用版本号/`If-Match`。
判断与复盘草稿在失焦或短暂停顿后保存，失败时保留本地输入并明确提示。空状态说明下一
步操作；异常状态提供请求编号，不显示堆栈、密钥或数据库细节。

### 2.2 关键用户旅程

```mermaid
sequenceDiagram
  actor U as 用户
  participant W as 网页
  participant A as API
  participant D as 事实库
  U->>W: 注册、验证邮箱、登录
  U->>W: 加入自选并写判断草稿
  W->>A: 保存草稿
  U->>W: 发布判断并创建行动计划
  A->>D: 生成不可变判断版本与计划版本
  U->>W: 标记计划触发
  W->>U: 展示行动前检查
  U->>W: 确认继续或跳过
  U->>W: 在外部券商交易后手工/CSV/只读同步成交
  A->>D: 写成交事实并重建持仓与周期
  U->>W: 清仓后发布复盘
  A->>D: 保存不可变复盘版本
```

## 3. 领域模型与数据事实

所有业务主键使用 UUID；审计时间保存 UTC 时区时间；人民币金额、价格、数量与比例使用
定点 Decimal，API 以字符串传输。每张用户业务表都有显式 `user_id`。

```mermaid
erDiagram
  USER ||--o{ WATCHLIST_ITEM : owns
  USER ||--o{ JUDGMENT : owns
  JUDGMENT ||--o{ JUDGMENT_VERSION : versions
  JUDGMENT ||--o{ ACTION_PLAN : informs
  ACTION_PLAN ||--o{ ACTION_PLAN_VERSION : versions
  ACTION_PLAN ||--o{ PLAN_TRIGGER : triggers
  PLAN_TRIGGER ||--o| PRE_ACTION_CONFIRMATION : confirms
  USER ||--o{ ACCOUNT : owns
  ACCOUNT ||--o{ TRADE : records
  ACCOUNT ||--o{ CASH_LEDGER_ENTRY : records
  ACCOUNT ||--o{ ACCOUNT_COMPANY_ACTION : records
  TRADE }o--o| PRE_ACTION_CONFIRMATION : may_reference
  ACCOUNT ||--o{ POSITION_PROJECTION : projects
  ACCOUNT ||--o{ INVESTMENT_CYCLE : derives
  INVESTMENT_CYCLE ||--o{ INVESTMENT_REVIEW_VERSION : reviews
  USER ||--o{ TIMELINE_ENTRY : sees
  USER ||--o{ BROKER_CONNECTION : configures
  BROKER_CONNECTION ||--o{ BROKER_SYNC_JOB : runs
```

### 3.1 版本与状态

- 判断：`DRAFT` 可编辑；发布生成不可变 `JudgmentVersion`。正式修改必须填写原因并生成
  新版本，旧版本永不覆盖。
- 计划：`ACTIVE → TRIGGERED/EXPIRED/CANCELLED`。修改产生版本链并使旧版本
  `SUPERSEDED`，历史不可删除。
- 触发：`OPEN → CONFIRMED/DISMISSED`。同计划版本重复触发按幂等键合并。
- 确认：保存 `PROCEED/SKIP`、检查清单和备注。确认不是成交。
- 复盘：草稿可编辑；发布产生不可变正式版本。
- AI：`DRAFT → CONFIRMED/REJECTED`。确认 AI 草稿也不会自动发布判断或复盘。

```mermaid
stateDiagram-v2
  [*] --> Active: 创建计划
  Active --> Superseded: 修改计划
  Active --> Triggered: 条件触发
  Active --> Expired: 到期
  Active --> Cancelled: 用户取消
  Triggered --> Confirmed: 行动前确认
  Triggered --> Dismissed: 忽略触发
  Confirmed --> TradeFact: 外部成交后记录
  Confirmed --> NoTrade: 未成交
```

### 3.2 账户事实、成本和周期

成交、现金流水、费用和公司行动是不可直接覆盖的事实；持仓是可删除后重建的投影。
成本使用移动加权平均，买入费用进入成本，卖出盈亏按卖出前平均成本计算，成交日有效的
佣金、过户费、印花税及其他费用进入现金事实。手工反转生成反转事实而非删除成交。

```mermaid
flowchart LR
  Z["持仓 0"] -->|首次买入| O["新投资周期 OPEN"]
  O -->|加仓/部分卖出/公司行动| O
  O -->|数量归零| C["周期 CLOSED"]
  C -->|再次买入| N["新周期 OPEN"]
```

每笔买入形成可卖日期批次。规则引擎根据适用交易日历计算 T+1，卖出只能消耗已可卖批次。
公司行动独立保存；现金分红进入现金账，送转/拆分改变股数及单位成本但保持成本连续性。
时间线由判断版本、计划、触发、确认、成交、公司行动、复核和复盘派生，以
`(user_id, source_type, source_id)` 去重。

### 3.3 PostgreSQL 核心表约束

| 分组 | 核心表 | 关键约束/索引 |
|---|---|---|
| 身份 | `users`、`user_sessions`、`audit_logs` | 邮箱唯一；刷新令牌哈希唯一；活动会话索引 |
| 证券 | `instruments`、`watchlist_items` | 规范代码唯一；用户+证券唯一 |
| 决策 | `judgments`、`judgment_versions`、`review_tasks` | 当前聚合唯一；版本号唯一；用户状态索引 |
| 计划 | `action_plans`、`action_plan_versions`、`plan_triggers`、`pre_action_confirmations` | 版本唯一；幂等键唯一；触发与确认一对一 |
| 账户 | `accounts`、`trades`、`cash_ledger_entries`、`account_company_actions` | 用户账户名唯一；用户幂等键唯一；时间索引 |
| 投影 | `position_projections`、`position_lots` | 账户+证券唯一；可卖日期索引 |
| 周期 | `investment_cycles`、`cycle_trade_links`、`investment_reviews`、`timeline_entries` | 周期序号唯一；来源去重 |
| 导入 | `import_jobs`、`import_rows`、`imported_trade_fingerprints` | 文件/成交指纹去重 |
| 市场 | `trading_calendar_days`、`daily_bars`、`market_rule_versions` | 交易所日期、证券日期、规则有效期唯一 |
| AI | `ai_generations` | 用户幂等键唯一；模型/截止时间/来源/确认状态 |
| 券商 | `broker_connections`、`broker_sync_jobs`、`broker_trade_fingerprints` | 用户名称唯一；连接+外部流水唯一 |

用户表启用 PostgreSQL RLS，策略比较 `user_id` 与事务内
`app.current_user_id`；服务查询仍显式带 `user_id`，形成双重隔离。后台任务必须先设置
明确用户上下文，禁止“系统用户”绕过所有租户。

## 4. 架构、接口与部署

前端使用 React、TypeScript、Vite、React Router、TanStack Query、Zustand、React
Hook Form、Zod、ECharts、Tailwind CSS、Vitest、RTL、Playwright。后端使用 FastAPI、
Pydantic 2、SQLAlchemy 2、Alembic、PostgreSQL、Redis、Celery、S3/MinIO、pytest、
Ruff 和 MyPy。

```mermaid
flowchart TB
  B["浏览器"] -->|HTTPS| C["Caddy"]
  C --> W["Nginx + React"]
  W -->|/api/v1| A["FastAPI"]
  A --> P[("PostgreSQL + RLS")]
  A --> R[("Redis")]
  A --> S[("S3 / MinIO")]
  R --> K["Celery Worker"]
  R --> Q["Celery Scheduler"]
  K --> P
  K --> S
  A -->|可选| T["Tushare"]
  A -->|默认关闭| G["AI 网关"]
  A -->|GET only| X["券商只读网关"]
```

Docker Compose 统一启动 Web、API、Worker、Scheduler、PostgreSQL、Redis 和 MinIO。
生产叠加文件仅公开 80/443，由 Caddy 管理 HTTPS；应用启动会拒绝默认密钥、不安全
Cookie、暴露验证码或非 HTTPS 前端地址。

### 4.1 API 边界

统一前缀 `/api/v1`，按认证、股票、自选、判断、计划、确认、账户、成交、组合、投资
周期、复盘、时间线、导入、通知、AI、数据源、只读券商和管理后台分组。错误统一为：

```json
{"detail":{"code":"STABLE_CODE","message":"用户可理解的信息","request_id":"可追踪编号"}}
```

金额、价格、数量、费率使用 Decimal 字符串。写接口要求 CSRF；创建事实使用幂等键；
编辑聚合携带版本号，冲突返回 409。管理员只能管理实例数据源、规则和任务，不能直接
修改用户判断、计划、成交或复盘。

只读券商契约只有 `GET /v1/ping` 与 `GET /v1/trades`。上游必须明确返回
`read_only=true`；只允许公共 HTTPS 地址并拒绝本机、私网和内嵌凭据；令牌加密保存，
响应只显示尾号。系统不存在下单、撤单、转账路由或适配器方法。

### 4.2 数据源与 AI

Tushare 是首个市场适配器，令牌由实例管理员自行提供；标准 UTF-8 CSV 是无供应商
兜底，仓库不分发第三方数据。接口依据：
[股票基础信息](https://www.tushare.pro/document/1?doc_id=25)、
[交易日历](https://tushare.pro/document/2?doc_id=26)、
[A股日线](https://www.tushare.pro/document/1?doc_id=27)。

AI 网关兼容多供应商且默认关闭。每次输出保存供应商、模型、版本、知识截止时间、
生成时点、输入快照、来源、引用和状态；无效引用过滤；用户未确认前只作为草稿。

## 5. A股规则与安全

`MarketRuleEngine` 是无网络、无数据库写入的纯领域服务。规则按交易所、板块、证券
类型、风险警示、上市阶段和有效日期版本化，覆盖：

- 交易日历与连续竞价时段；
- T+1 和可卖数量；
- 申报单位、零股全部卖出、价格最小步长；
- 主板、创业板、科创板涨跌幅及 ST/风险警示版本；
- 新股上市阶段、停复牌、退市；
- 前复权/后复权数据标识；
- 现金分红、送股、转增、配股与拆分；
- 佣金、过户费、印花税和生效日期。

规则来源与生效日期保存在数据库，规则不足时拒绝自动估费或校验，不静默猜测。

身份采用邮箱密码和验证码、安全哈希、HttpOnly 会话 Cookie、短期访问令牌、刷新令牌
轮换、CSRF、登录限流和设备会话撤销。文件私有存储；密钥独立加密；日志脱敏；导出
排除密码/令牌/加密凭据；注销先清对象文件再删除数据，并匿名化保留审计主体。备份含
PostgreSQL 与对象存储、SHA-256 清单和显式覆盖确认，且不包含 `.env`。

## 6. 阶段 0—8 路线与验收

| 阶段 | 目标 | 非目标 | 主要交付与验收 |
|---|---|---|---|
| 0 | 冻结范围与事实边界 | 迁移旧系统 | 蓝图、术语、风险、33 项覆盖 |
| 1 | 工程、身份、多租户 | 业务页面 | Compose、认证、CSRF、RLS、会话测试 |
| 2 | 证券主数据与自选 | 行情交易 | 搜索、去重、统一详情、自选主流程 |
| 3 | 判断、计划、确认 | 实际成交 | 不可变版本、过期/重复触发、确认边界 |
| 4 | 账户事实与持仓 | 券商连接 | Decimal、费用、T+1、部分卖出、公司行动 |
| 5 | 周期、时间线、复盘 | AI | 清仓再买、周期投影、复盘版本 |
| 6 | CSV、通知、邮件 | 市场供应商 | 映射预检、重复 CSV、私有文件、任务通知 |
| 7 | 市场数据、规则、AI | 券商 API | Tushare、规则版本、AI 默认关闭与确认 |
| 8 | 只读券商、数据权利、发布 | 自动交易 | GET-only、导出注销、备份恢复、HTTPS、开源审计 |

每阶段必须通过后端测试、API 测试、前端单元测试、类型检查、lint、迁移验证、生产构建
和 Playwright 桌面/手机主流程。阶段 5 是 MVP；阶段 6 加 CSV/邮件；阶段 7 加市场数据
和 AI；阶段 8 才允许只读券商连接器。

## 7. 核心场景验收矩阵

| 场景 | 设计结果 |
|---|---|
| 同代码去重 | 证券规范代码全局唯一，自选用户+证券唯一 |
| 判断版本回溯 | 正式版本不可变，修改原因和版本链完整 |
| 计划过期 | 到期任务转 `EXPIRED`，历史仍可见 |
| 重复触发 | 幂等键与版本约束返回同一事实 |
| 无计划成交 | 允许记录并明确标记确认缺失，不伪造计划 |
| T+1 可卖 | 买入批次按交易日历生成可卖日 |
| 部分卖出 | 按卖出前移动平均成本确认已实现盈亏 |
| 清仓再买 | 关闭旧周期并创建新序号周期 |
| 公司行动 | 现金/股数事实进入重建，不覆盖持仓 |
| 重复 CSV | 文件哈希、行指纹和账户范围共同去重 |
| 跨用户越权 | 查询约束+RLS，返回 404/空结果 |
| AI 草稿未确认 | 不进入正式判断、计划或复盘 |
| 券商重复流水 | 连接+外部流水唯一，重复同步只计跳过 |
| 删除账户 | 密码+固定确认语，先删对象再删数据 |

## 8. 总控 33 项逐项覆盖

| # | 要求 | 具体落点 |
|---:|---|---|
| 1 | 产品定位与非目标 | 第 1 节、README |
| 2 | 四个一级入口 | 第 2 节、`AppShell` |
| 3 | 统一股票详情 | 第 2 节路由图 |
| 4 | 桌面/手机布局 | 第 2 节、Playwright 双视口 |
| 5 | 完整页面与路由 | 2.1 页面表 |
| 6 | 注册登录流程 | 2.2、身份 API |
| 7 | 自选流程 | 阶段 2 文档与 API |
| 8 | 判断草稿/正式版本 | 3.1、判断表 |
| 9 | 计划版本与过期 | 3.1、计划表 |
| 10 | 触发与行动前确认 | 状态图、确认表 |
| 11 | 手工成交与清仓 | 3.2、账户 API |
| 12 | 复盘流程 | 2.2、复盘版本 |
| 13 | 空/异常/自动保存/防重 | 2.1 |
| 14 | UUID/UTC/Decimal/user_id | 第 3 节 |
| 15 | 账户事实与可重建投影 | 3.2 |
| 16 | 移动加权平均与费用 | 3.2 |
| 17 | 投资周期规则 | 3.2 周期图 |
| 18 | 时间线来源去重 | 3.2 |
| 19 | 表、索引、状态、审计 | 3.3 |
| 20 | 技术栈 | 第 4 节 |
| 21 | Compose 与 HTTPS | 架构图、生产叠加文件 |
| 22 | `/api/v1` 分组 | 4.1 |
| 23 | Decimal/幂等/乐观锁/错误 | 4.1 |
| 24 | 独立管理后台与权限 | 第 2、4 节 |
| 25 | Tushare 与标准 CSV | 4.2 |
| 26 | AI 多供应商、默认关闭、确认 | 4.2 |
| 27 | 版本化纯规则引擎 | 第 5 节 |
| 28 | A股交易、公司行动、费用规则 | 第 5 节 |
| 29 | 认证和会话安全 | 第 5 节 |
| 30 | 双层多租户隔离 | 3.3、第 5 节 |
| 31 | 文件/密钥/日志/生命周期 | 第 5 节 |
| 32 | 阶段 0—8 与测试门槛 | 第 6 节 |
| 33 | 核心场景完整性 | 第 7 节 |

## 9. 发布判定

发布分支只保留本 A 股系统、文档和必要基础设施；不包含旧版代码、数据库、虚拟环境、
备份、第三方数据或真实凭据。发布前执行空库升级到 head、`0008 → 0007 → 0008`
往返、全部测试、生产构建、桌面/手机 Playwright、容器健康检查、私有文件实测、导出/
注销实测、关键词与密钥扫描以及 `git diff --check`。任一关键门槛失败不得发布。
