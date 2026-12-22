# 鱼跃云门智慧渔业养殖管理系统

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue%203-4FC08D?logo=vuedotjs&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL%208.0-4479A1?logo=mysql&logoColor=white)

基于 **IoT + AI Agent + RAG** 的智慧渔业养殖管理系统：后端接收水质数据并清洗入库，指标异常时由规则引擎与 LLM Agent 决策处置，执行前经安全校验、执行后跟踪效果；问答侧基于本地知识库混合检索，支持 SSE 流式输出与会话持久化。前端提供实时监控、告警中心、人工工单、设备控制、数据分析与 AI 养殖助手。

后端代码位于 `Backend/`，前端代码位于 `ui/`。

> 在线演示：<http://47.119.122.202:8080/>（使用模拟数据；真实硬件网关未接线，设备指令止于指令登记）

## 目录

- [功能特性](#功能特性)
- [系统架构](#系统架构)
- [技术栈](#技术栈)
- [快速开始](#快速开始)
- [核心设计](#核心设计)
- [配置说明](#配置说明)
- [主要接口](#主要接口)
- [评测结果](#评测结果)
- [项目结构](#项目结构)
- [开发约定](#开发约定)
- [已知限制与后续计划](#已知限制与后续计划)
- [常见问题](#常见问题)

## 功能特性

- **数据接入与清洗**：OneNET 回调与 7 项水质指标（温度、pH、溶解氧、氨氮、亚硝酸盐、浊度、水位），支持范围校验、突变告警、滑动窗口均值填充。
- **三层防御决策**：紧急规则绕过 LLM 直接执行 → critical 告警进入自研 ReAct Agent 综合分析 → 安全规则执行前拦截。**LLM 只有提议权，执行器保留否决权**，所有动作统一经 `execute_with_check()`。
- **效果闭环**：执行后 15 分钟核对指标改善并回写 `effect_ok`，未达标生成人工工单；告警持续 60 分钟自动升级，连续 3 个正常采样点自动恢复。
- **RAG 养殖问答**：10 篇养殖知识文档，ChromaDB 向量检索 + BM25 关键词检索经 RRF 融合，回答附带来源与相似度，SSE 流式输出，会话按登录用户隔离持久化。
- **全网检索增强**：本地知识命中不足或用户主动开启联网时，进入只读工具循环（知识检索 + 博查 / Tavily），未配置 Key 时自动降级。
- **决策推送**：支持企业微信群机器人、Bark 与通用 webhook，推送内容包含指标、动作参数、决策依据与辅助建议（换水比例、减料时长、用药提醒），带队列上限与去重。
- **可观测性**：`trace_id` 贯穿 LLM → 工具 → 循环 → 执行 → 审计，`agent_runs` 落库记录结果、步数、终止原因、token 与耗时；`/health` 暴露依赖状态与 fallback 占比。
- **前端管理后台**：实时监控、告警中心、人工工单、设备控制、数据分析、AI 养殖助手与登录共 7 个页面，支持 Markdown 安全渲染、来源追溯与会话回放。

## 系统架构

```mermaid
flowchart LR
    FE["前端 (Vue 3)"]
    subgraph BE["后端 (FastAPI)"]
        API["接口层<br/>OneNET / 传感器 / Agent / 设备"]
        SVC["服务层<br/>DataProcessor / AgentPipeline<br/>AlertTracker / Executor"]
        RAG["RAG<br/>ChromaDB + BM25"]
    end
    DB[("MySQL 8.0")]
    FE -->|"REST / SSE"| API --> SVC
    SVC --> DB
    SVC -->|"混合检索"| RAG
```

核心链路：`传感器数据 → 清洗入库 → 阈值检测 → 紧急规则 / Agent 决策 → 安全校验 → 指令执行 → 效果跟踪 → 未达标升级人工`。

## 技术栈

| 模块 | 技术 |
|------|------|
| 后端 | FastAPI · Python 3.12+ · Pydantic · PyMySQL / DBUtils · APScheduler · tenacity |
| AI 决策 | OpenAI 兼容 LLM（智谱 GLM）· 自研 ReAct Loop · 三层规则引擎 · 审计与降级兜底 |
| RAG | ChromaDB · bge-small-zh-v1.5 · jieba + rank-bm25 · RRF 融合 · SSE 流式输出 |
| 数据与鉴权 | MySQL 8.0（业务表 + 时序表 + 会话表）· JWT (HS256) · pbkdf2_sha256 密码哈希 |
| 前端 | Vue 3（Composition API）· Vite 5 · Element Plus · ECharts 5 · Vue Router 4 · marked + DOMPurify |

## 快速开始

### 环境要求

- 本机已安装 MySQL 8.0、Python 3.12+、Node.js 18+
- 首次加载本地 embedding 模型约占用 100MB 内存

### 1. 初始化数据库

```bash
cd Backend
mysql -uroot -p < sql/fishery_mysql.sql
```

脚本包含全库建表语句与初始化设备数据，使用 `CREATE TABLE IF NOT EXISTS` 与 `INSERT IGNORE`，可重复执行。

### 2. 安装并配置后端

```bash
python -m venv venv
venv\Scripts\activate          # Windows；macOS / Linux 使用 source venv/bin/activate
pip install -r requirements.txt
```

在 `Backend/` 目录下创建 `.env`，至少配置以下变量（其余配置项及默认值见 `Backend/app/core/config.py`）：

```env
MYSQL_PASSWORD=你的本机 MySQL 密码
LLM_API_KEY=你的 LLM API Key
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4/
LLM_MODEL=glm-4.5-flash
JWT_SECRET=换成一个不少于 32 字节的长随机串
```

> 首次启动且 `users` 表为空时会自动创建管理员 `admin / admin123`，登录后请立即修改密码。

### 3. 构建 RAG 索引

```bash
# 在 Backend/ 目录执行
python -m app.rag.build_index          # 增量构建
python -m app.rag.build_index --reset  # 全量重建
```

知识文档位于 `Backend/knowledge/`，按标题层级切块后写入 `Backend/chroma_data/`。索引缺失或依赖失败时 RAG 自动降级为空结果，不影响数据接收与告警。

### 4. 启动后端

```bash
# 在 Backend/ 目录执行
python -m app.main
```

> 必须使用 `python -m app.main` 启动，且必须单进程运行：APScheduler 在每个进程中启动，多进程会重复扫描告警、重复建单。

### 5. 启动前端

```bash
cd ui
npm install
npm run dev
```

默认端口 `3000`，未配置 `VITE_API_BASE_URL` 时请求直连 `http://localhost:8000`。若前后端不同源，可在 `ui/.env.local` 中设置：

```env
VITE_API_BASE_URL=http://localhost:8000
```

构建与本地预览：

```bash
npm run build
npm run preview
```

### 6. 可选：启动水质模拟器

```bash
# 在 Backend/ 目录执行，模拟一次持续缺氧事件，增氧机启动后自动恢复
python simulator.py --pond-id pond1 --interval 5 --scenario hypoxia
```

其他场景见 `simulator.py --help`。

### 7. 访问服务

| 服务 | 地址 |
|------|------|
| 前端 | http://localhost:3000 |
| 后端 | http://localhost:8000 |
| Swagger 接口文档 | http://localhost:8000/docs |
| 健康检查 | `/health/live`、`/health/ready`、`/health` |

## 核心设计

### 三层防御

| 防线 | 规则与行为 |
|------|------------|
| **紧急规则**（绕过 LLM，直接执行） | 溶解氧 < 1.0 mg/L 立即开增氧机；水温 > 35℃ 立即开增氧机降温；pH < 6.0 或 > 9.5 立即报人工；氨氮 > 1.0 mg/L 立即开水泵换水；水位 < 0.5m 立即报人工 |
| **Agent 决策**（critical 告警触发） | ReAct 循环最多 4 轮 / 45s / 12000 tokens；仅注册只读工具，经 `propose_action` 提议；失败、超时、超预算或无合法提议时回退规则兜底并写审计 |
| **安全规则**（执行前拦截） | 溶解氧 < 3 mg/L 禁止关闭增氧机 / 水泵；水温 > 30℃ 禁止关闭增氧机；pH < 6.5 或 > 8.5 禁止关闭水泵；`stop_aerator` / `stop_pump` 需人工确认 |

critical 告警阈值：溶解氧 < 3.0 mg/L、水温 < 15℃ 或 > 32℃、pH < 6.5 或 > 8.5、氨氮 > 0.5 mg/L、亚硝酸盐 > 0.3 mg/L、浊度 > 500 NTU、水位 < 1.0m 或 > 3.0m；趋势预警取最近 5 个采样点，首尾变化 > 3% 且方向单调时触发。

执行前还会实时重判 `stale`（指标已恢复）与 `superseded`（跌破紧急线），并校验冷却期（默认 5 分钟）；人工指令不受冷却期限制，但硬性安全规则不可绕过。

### 效果跟踪与告警升级

- `start_aerator` / `start_pump` 执行后写入 `effect_checked=0`，15 分钟后核对指标改善：`effect_ok=1` 结案，`effect_ok=0` 生成 `effect_check_failed` 人工工单并回传给后续决策上下文，避免重复无效动作。
- 告警 `active` 持续 60 分钟 → `escalated` 并创建人工工单；连续 3 个正常采样点自动 `resolved`，最新数据超时视为设备离线。
- LLM 整体退化通过 `agent_runs.outcome='fallback'` 占比体现，后台每 5 分钟统计最近 30 分钟占比，超过阈值记 warning 并在 `/health` 的 `agent.decision_health` 中暴露。

## 配置说明

配置统一从 `Backend/app/core/config.py` 读取，密钥只通过 `.env` 注入。常用配置项：

| 分类 | 配置项 | 默认值 | 说明 |
|------|--------|--------|------|
| 问答 | `CHAT_MAX_OUTPUT_TOKENS` | `4000` | 单次回答输出上限，超出时响应带 `truncated` |
| 问答 | `CHAT_HISTORY_TURNS` / `CHAT_HISTORY_MAX_CHARS` | `12` / `20000` | 多轮历史预算 |
| 问答 | `CHAT_RAG_TOP_K` / `CHAT_RAG_MAX_CHARS` | `3` / `4000` | 本地知识检索数量与注入上限 |
| 全网检索 | `CHAT_WEB_SEARCH_PROVIDER` / `CHAT_WEB_SEARCH_API_KEY` | `bocha` / 空 | 未配置 Key 时自动降级为不可用 |
| 全网检索 | `CHAT_WEB_SEARCH_TRIGGER_SCORE` | `0.45` | 本地最高相似度低于该值时触发联网 |
| 推送 | `NOTIFY_ENABLED` / `NOTIFY_CHANNELS` | `false` / 空 | 启用决策方案推送及通道（`wecom` / `bark` / `webhook`） |
| 日志 | `LOG_AGENT_CONTENT` | `false` | 是否记录模型思考全文与工具返回 |

阈值与规则表（`ALERT_THRESHOLDS`、`EMERGENCY_THRESHOLDS`、`SAFETY_THRESHOLDS`、`EFFECT_THRESHOLDS`、`FALLBACK_ACTIONS`）同样集中在该文件中。

## 主要接口

基础路径为 `/api/`，除登录、OneNET 回调与 `/health/*` 外均需 `Authorization: Bearer <token>`。完整请求与响应定义见 `http://localhost:8000/docs`。

| 模块 | 路径 | 说明 |
|------|------|------|
| 认证 | `POST /api/auth/login`、`GET /api/auth/me`、`POST /api/auth/change-password` | JWT 登录与密码管理 |
| OneNET | `GET/POST /onenet/callback` | URL 验证与数据接收（令牌 / MD5 签名校验） |
| 传感器 | `GET /api/sensor-data`、`GET /api/sensor-data/history` | 最新数据 / 历史查询 |
| 问答 | `POST /api/agent/chat`、`POST /api/agent/chat/stream` | 一次性问答 / SSE 流式问答 |
| 会话 | `GET/POST /api/agent/sessions`、`GET /api/agent/sessions/{id}/messages`、`DELETE /api/agent/sessions/{id}` | 会话列表、历史回放、删除 |
| 决策 | `GET /api/agent/decisions` | Agent 决策记录 |
| 告警 | `GET /api/alerts/active`、`GET /api/alerts/escalated` | 活跃 / 已升级告警 |
| 工单 | `GET /api/manual-tasks`、`POST /api/manual-tasks/{id}/process`、`/resolve` | 人工工单流转 |
| 设备 | `GET /api/control-devices`、`POST /api/control-devices/{identifier}/command` | 设备列表与手动指令 |

- **SSE 流式事件**：`meta`（含 `tools_enabled`）→ [`tool` 检索进度] → `delta` → `done`，失败推送 `error`；后端返回 `Cache-Control: no-cache, no-transform` 与 `X-Accel-Buffering: no`，Nginx 需关闭代理缓冲。
- **设备指令**：`start_aerator` / `stop_aerator`、`start_pump` / `stop_pump`、`start_feeder` / `stop_feeder`。

## 评测结果

离线评测集共 70 条分层 case（A 知识库覆盖 60 / B 本地缺口 5 / C 全局不可答 5），评测脚本与数据集当前仅本地保留，此处保留结果摘要。

### 检索层（`top_k=3`、`score_threshold=0.5`）

| 策略 | Hit@3 | Recall@3 | MRR@3 |
|------|-------|----------|-------|
| 纯向量 | 0.717 | 0.781 | 0.600 |
| 纯 BM25 | 0.833 | 0.881 | 0.653 |
| **RRF 混合** | **0.817** | **0.856** | **0.694** |

RRF 混合检索在排序上收益明显：MRR 较纯向量提升 9.4pt、较纯 BM25 提升 4.1pt；短板是 `multi_hop` 问题的 Hit@3 仅 0.429，且 B/C 组存在 `false_hit@3=1.0`，需由答案层判断是否误用。

### 答案层（强制关闭联网通道）

| 组 | n | StrictPass | 关键指标 |
|------|--:|-----------:|----------|
| A 知识库覆盖 | 60 | 0.550 | KeyPointRecall 0.944；Faithfulness 0.825 |
| B 本地缺口 | 5 | 0.800 | DisclosureRate 1.0 |
| C 全局不可答 | 5 | 0.800 | FabricationRate 0.2 |

- 端到端延迟：p50 2.96s / p95 4.83s。
- 失败归因：`hallucination` 14、`retrieval_miss` 7、`citation_error` 5、`safety_violation` 1；单次 A 组 StrictPass 在 0.55–0.75 之间波动，发布门禁应按多次运行取最差值。

## 项目结构

```text
Fishery/
├── Backend/
│   ├── app/
│   │   ├── api/v1/          # REST / SSE 路由
│   │   ├── agent/           # LLM 客户端、ReAct 循环、Guard、审计、会话记忆
│   │   ├── rag/             # ChromaDB 向量 + BM25 混合检索与索引构建
│   │   ├── tools/           # 检测、规则、执行器、告警追踪
│   │   ├── services/        # 数据清洗入库、决策线程池
│   │   ├── notify/          # 企业微信 / Bark / webhook 推送队列
│   │   ├── websearch/       # 全网检索 provider（博查 / Tavily + TTL 缓存）
│   │   ├── core/            # 配置、数据库连接池、鉴权、日志与标签
│   │   └── models/          # Pydantic DTO 与 domain 实体
│   ├── knowledge/           # 10 篇养殖知识文档（Markdown）
│   ├── models/              # bge-small-zh-v1.5 本地 embedding 模型
│   ├── sql/                 # 全库 DDL 与增量迁移脚本
│   ├── scripts/             # 离线回放、LLM 后端校验
│   ├── simulator.py         # 水质模拟器
│   └── requirements.txt
├── ui/
│   ├── src/views/           # 7 个页面：实时监控 / 告警 / 工单 / 设备 / 数据分析 / AI 助手 / 登录
│   ├── src/components/      # 顶部导航、Markdown 安全渲染等
│   ├── src/services/api.js  # 所有 API 与 SSE 封装
│   ├── src/stores/          # 全局响应式状态
│   ├── src/utils/           # 图表与格式化工具
│   └── vite.config.js
├── README.md
└── .gitignore
```

## 开发约定

- 密钥只从 `.env` 读取，不进入代码、提交或日志；SQL 一律 `%s` 参数化，动态表名 / 列名使用 `safe_identifier()` 白名单。
- Agent 侧只允许注册只读工具，执行类动作必须走 `propose_action` → Guard → `execute_with_check()`；紧急规则永不进入 Agent。
- 会话读写统一走 `Backend/app/agent/memory.py`，API 层不直接操作会话表；知识库或检索参数变更后需重建索引并重跑检索评测。
- 后端保持单进程：APScheduler、在途去重、限流槽位、搜索配额与会话锁均为进程内状态。
- 前端 API 调用统一经 `ui/src/services/api.js`；模型输出必须经 `MarkdownContent.vue`（marked + DOMPurify）渲染，禁止直接 `v-html`。

## 已知限制与后续计划

- **硬件网关未接线**：当前 `DeviceGateway` 为桩实现（`/health` 返回 `gateway=unwired`），演示闭环止于 `device_commands` 指令登记与模拟器联动；接入真实硬件前需调大 `EFFECT_CHECK_MINUTES`，避免把“未执行”误判为“控制无效”。
- **评测集规模有限**：70 条 case 偏小，judge 与生成使用同一模型，人工校准尚未完成；q23 存在知识库外用药剂量的安全违规，`multi_hop` 召回仍需优化（配额 / `top_k` / rerank），基线尚未冻结。
- **单进程部署**：多进程扩容前需将 `_INFLIGHT`、限流槽位、搜索配额、会话锁等进程内状态外置到 Redis / DB。
- **上线待补**：域名与 HTTPS、登录限流、收紧 CORS、监控告警。

## 常见问题

**表不存在 / 查询失败？** 确认已执行 `Backend/sql/fishery_mysql.sql`，并检查 `.env` 中的 `MYSQL_*` 配置与本机 MySQL 服务。

**LLM 调用失败？** 检查 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`；单次失败会自动规则兜底，持续性失败可观察 `/health` 的 `decision_health`，也可用 `python scripts/replay_agent.py --limit 20` 离线回放复现。

**问答没有「回答依据」？** 依次确认 `Backend/knowledge/` 有文档、已执行 `build_index`、`RAG_ENABLED=true`、`Backend/chroma_data/` 已生成，再检查 `/health` 的 `agent.rag_dependencies`。

**会话刷新后丢失？** 依赖 `chat_sessions` / `chat_messages` 两张表，按登录用户隔离，需使用同一账号登录。

**模拟器上报失败？** 确认后端已启动（默认 `http://127.0.0.1:8000`），模拟器默认使用 `admin / admin123` 登录换取令牌，账号已修改时需同步调整。

**流式输出变成一次性返回？** 检查反向代理是否缓冲 SSE；后端已返回 `Cache-Control: no-cache, no-transform` 与 `X-Accel-Buffering: no`，前端在流式不可用时会自动降级。
