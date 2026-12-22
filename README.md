# 鱼跃云门智慧渔业养殖管理系统

基于 **IoT + AI Agent + RAG** 的智慧渔业养殖管理系统（前后端一体仓库）：后端接收水质数据并清洗入库，指标异常时由 LLM Agent 自主决策下发设备控制指令，异常持续超过 1 小时自动升级人工；养殖问答基于本地知识库混合检索，支持 SSE 流式输出与会话持久化。前端提供实时监控、告警中心、人工工单、设备控制、数据分析与 AI 养殖助手。

后端代码位于 `Backend/`，前端代码位于 `ui/`。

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

## 核心功能

| 模块 | 说明 |
|------|------|
| 数据接入 | OneNET URL 验证 + 数据推送回调，7 项指标（温度、pH、溶解氧、氨氮、亚硝酸盐、浊度、水位） |
| 数据清洗 | 范围校验 + 波动率检测（突变 >50% 告警但不丢弃）+ 滑动窗口均值填充 |
| 三层防御 | 紧急规则（绕过 LLM 直接执行）→ Agent 决策（LLM 智能分析）→ 安全规则（执行前拦截） |
| Agent 决策 | ReAct 循环调用只读工具，经 `propose_action` 提议、Guard 校验后统一执行 |
| 规则引擎 | 5 条紧急规则 + 6 条安全规则 + 3 条效果跟踪规则 |
| 设备控制 | 增氧机 / 水泵 / 投饵机开关，冷却期保护（5 分钟），人工指令同样过安全规则 |
| 效果跟踪 | 执行后 15 分钟检查指标改善，结论回写 `effect_ok`，未达标升级人工 |
| 告警追踪 | 每 30 秒扫描，超 60 分钟升级工单；连续 3 个采样点正常后自动关闭 |
| 知识库问答 | 10 篇养殖文档的向量 + BM25 混合检索（RRF 融合），回答附来源与相似度 |
| 会话管理 | `chat_sessions` / `chat_messages` 持久化多轮对话，按登录用户隔离 |
| 数据模拟器 | asyncio + aiohttp，连续状态 + 昼夜节律，异常为持续事件，干预后逐步恢复 |
| 检索与答案评测 | 70 条分层评测集 + 三路消融 + 答案层 judge，量化检索收益并定位 Bad Case |
| 前端管理后台 | 实时监控 / 告警中心 / 人工工单 / 设备控制 / 数据分析 / AI 助手 / 登录，支持 SSE 流式渲染、来源追溯与会话回放 |

## 技术栈

| 分类 | 技术 |
|------|------|
| 后端框架 / 语言 | FastAPI + Python 3.12+（异步） |
| 数据库 | MySQL 8.0（业务表 + 时序表 + 会话表），`%s` 参数化查询 |
| 鉴权 | PyJWT (HS256) Bearer Token，密码 pbkdf2_sha256 哈希 |
| LLM | 智谱 GLM-4.5，OpenAI 兼容接口，原生 openai SDK |
| 向量检索 | ChromaDB + bge-small-zh-v1.5（本地持久化，Cosine 距离） |
| 关键词检索 | jieba + rank-bm25，与向量结果 RRF 融合 |
| 流式输出 | SSE（`meta` / `delta` / `error` / `done`） |
| 定时任务 | APScheduler（后台单进程） |
| 重试 | tenacity，问答侧指数退避（最多 2 次） |
| 后端测试 | pytest + pytest-asyncio（`asyncio_mode = auto`） |
| 前端框架 | Vue 3（Composition API + `<script setup>`） |
| 构建工具 | Vite 5 |
| UI 组件库 | Element Plus |
| 图表 | ECharts 5 |
| 路由 | Vue Router 4 |
| 状态管理 | `reactive` 全局响应式对象（`stores/dataStore.js`） |
| Markdown 渲染 | marked + DOMPurify（先解析再消毒，防 XSS） |
| 前端流式通信 | fetch + ReadableStream 解析 SSE（`text/event-stream`） |

## 快速开始（本地）

依赖本机 MySQL 8.0、Python 3.12+、Node.js 18+。RAG 首次启动会加载 embedding 模型（约 100MB 内存）。

### 1. 初始化数据库

```bash
cd Backend
mysql -uroot -p < sql/fishery_mysql.sql
```

脚本含 10 张业务表、`sensor_data` / `device_status` 时序表及初始设备数据，使用 `CREATE TABLE IF NOT EXISTS` + `INSERT IGNORE`，可重复执行。

### 2. 安装后端依赖

```bash
cd Backend
python -m venv venv
venv\Scripts\activate          # Windows；macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
```

### 3. 配置后端环境变量

复制 `.env.example` 为 `.env`，必须修改：

```env
MYSQL_PASSWORD=你的本机 MySQL 密码
LLM_API_KEY=你的智谱 API Key
JWT_SECRET=改成一个长随机串
```

常用可选项：`LLM_MODEL`（默认 `glm-4.5-flash`）、`ONENET_VERIFY_MODE`（默认 `token`）、`RAG_ENABLED`（默认 `true`）、`AGENT_MAX_STEPS`（默认 4）、`AGENT_TIMEOUT_SECONDS`（默认 45）、`COOLDOWN_MINUTES`（默认 5）。完整清单见 `Backend/.env.example`，语义以 `app/core/config.py` 为准。

分模块的常用配置：

| 分类 | 键 | 默认 | 说明 |
|------|----|------|------|
| 问答 | `CHAT_MAX_OUTPUT_TOKENS` | 4000 | 单次回答输出上限，超出时响应带 `truncated` |
| 问答 | `CHAT_HISTORY_TURNS` / `CHAT_HISTORY_MAX_CHARS` | 12 / 20000 | 多轮历史预算，与决策侧解耦 |
| 问答 | `CHAT_RAG_TOP_K` / `CHAT_RAG_MAX_CHARS` | 3 / 4000 | 本地知识检索与注入预算 |
| 全网检索 | `CHAT_WEB_SEARCH_PROVIDER` / `CHAT_WEB_SEARCH_API_KEY` | `bocha` / 空 | 未配 Key 时自动降级为不可用，不影响问答 |
| 全网检索 | `CHAT_WEB_SEARCH_TRIGGER_SCORE` | 0.45 | 本地最高相似度低于该值才联网 |
| 推送 | `NOTIFY_ENABLED` / `NOTIFY_CHANNELS` | `false` / 空 | 决策方案推送到手机端，见下文 |
| 日志 | `LOG_AGENT_CONTENT` | `false` | 是否记录模型思考全文与工具返回 |

> 决策侧工具固定为 `search_knowledge` / `get_alert_history` / `propose_action` 三个，实时指标与趋势由上下文预置；旧版实时查询工具已移除。

> `users` 表为空时首次启动会自动创建 `admin / admin123`，登录后请立即修改密码。

### 4. 构建 RAG 索引（推荐）

知识库位于 `Backend/knowledge/`（water_quality / diseases / breeding 三类，共 10 篇 Markdown）。文档变更后需重建（在 `Backend/` 目录执行）：

```bash
python -m app.rag.build_index            # 增量构建
python -m app.rag.build_index --reset    # 全量重建
```

按标题层级切块（`chunk_size=500`、`overlap=50`）→ `bge-small-zh-v1.5` 向量化 → 写入 `Backend/chroma_data/`。模型优先读 `Backend/models/bge-small-zh-v1.5/`，缺失时才回退在线下载。索引缺失或依赖失败时 RAG 自动降级为空结果，不影响数据接收与告警。

### 5. 启动后端

```bash
cd Backend
python -m app.main
```

> 必须用 `python -m app.main`（直接运行 `app/main.py` 会导致 `from app.xxx` 绝对导入失败）。必须单进程：APScheduler 在每个进程启动，多进程会重复扫描告警、重复建单。

### 6. 启动前端

```bash
cd ui
npm install
npm run dev
```

默认端口 `3000`，启动后浏览器自动打开 `http://localhost:3000`。未配置 `VITE_API_BASE_URL` 时，请求直连 `http://localhost:8000`，依赖后端 CORS（默认允许所有来源）。

构建与本地预览：

```bash
npm run build      # 产物输出到 dist/
npm run preview    # 本机预览构建产物
```

若前后端不同源，构建前在 `ui/.env.local` 中设置 `VITE_API_BASE_URL` 指向后端地址。

### 7. 模拟器（可选）

```bash
# 后端目录下执行；注入一次持续缺氧事件，增氧机启动后自动恢复
python simulator.py --pond-id pond1 --interval 5 --scenario hypoxia
```

### 8. 验证

```bash
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready

cd Backend
pip install -r requirements-test.txt
pytest -q                                # 单元 / Agent 契约 / 性能基准
python -m eval.run_retrieval_eval        # RAG 检索评测（需已建索引）
```

| 服务 | 地址 |
|------|------|
| 前端 | http://localhost:3000 |
| 后端 | http://localhost:8000 |
| 接口文档 | http://localhost:8000/docs |

| 健康路径 | 用途 |
|------|------|
| `GET /health/live` | 存活探针，不查依赖 |
| `GET /health/ready` | 就绪探针，检查 MySQL，异常返回 503 |
| `GET /health` | 依赖详情 + Agent 运行态（LLM 配置、RAG 依赖、fallback 占比） |

---

## 后端（Backend/）

> 本节路径与命令如无特别说明均相对 `Backend/` 目录。

### 防御体系

#### 第一层：紧急规则（绕过 LLM，直接执行）

| 条件 | 动作 |
|------|------|
| 溶解氧 < 1.0 mg/L | 立即开增氧机（60 分钟） |
| 水温 > 35℃ | 立即开增氧机降温 |
| pH < 6.0 或 > 9.5 | 立即报人工 |
| 氨氮 > 1.0 mg/L | 立即开水泵换水 |
| 水位 < 0.5m | 立即报人工 |

#### 第二层：Agent 决策

critical 告警触发后，构建全局上下文（7 项指标 × 10/30/60 分钟窗口摘要 + 设备明细 + 活跃告警 + 最近指令）→ ReAct 循环调用只读工具（`get_alert_history` / `search_knowledge`）→ `propose_action` 提议 → Guard 五道校验 → 统一执行出口。LLM 失败、超时、超预算或无合法提议时回退 `FALLBACK_ACTIONS` 规则兜底，并写 `agent_runs` 审计记录。

原始采样点不直接喂给模型：`app/agent/context.py` 把每条时序压成 min/max/avg/slope 与变化率，7 项指标全覆盖而字符数低于原先单指标的原始点。上下文超预算时 `compact_alert_context` 按信息密度逐级裁剪，不会硬截断成非法 JSON。

##### 决策方案推送

`app/notify/` 负责把执行结果与处置方案推到手机端，支持企业微信群机器人（`wecom`）、Bark（`bark`）与通用 webhook。推送内容包含：当前指标、动作与参数、决策依据、**辅助操作建议**（换水比例、减料时长、用药提醒）与复测建议。

- `auxiliary_actions` 只是建议文本，不进 `ALLOWED_ACTIONS`、不进执行器；涉及用药必须标注「需人工确认」
- 推送走独立有界队列 + 守护线程，队列满直接丢弃；任何失败只记 warning，不影响指令登记
- 同 `(鱼塘, 设备, 动作)` 在 `NOTIFY_DEDUP_SECONDS` 内只推一次

核心不变量：**LLM 只有提议权，执行器保留否决权**。紧急规则永不进入 Agent；Agent 只注册只读工具；所有动作必须经 `tools/executor.execute_with_check()`。

#### 第三层：安全规则（执行前拦截）

| 规则 | 条件 | 动作 |
|------|------|------|
| DO 安全 | 溶解氧 < 3 mg/L | 禁止关闭增氧机 / 水泵 |
| 高温保护 | 水温 > 30℃ | 禁止关闭增氧机 |
| pH 保护 | pH < 6.5 或 > 8.5 | 禁止关闭水泵 |
| 高风险确认 | stop_aerator / stop_pump | 需人工确认 |

#### 效果核对与动作有效性

`start_aerator` / `start_pump` 执行后写入 `effect_checked=0`，由调度器在 `EFFECT_CHECK_MINUTES` 后核对：

| 结论 | `device_commands` 写入 | 后续动作 |
|------|------------------------|----------|
| 达标 | `effect_ok=1` | 结案 |
| 未达标 | `effect_ok=0` | 建 `effect_check_failed` 人工工单 |
| 数据不可用 | 不写 | **保持 `effect_checked=0`**，下一轮重试；超过 4 倍检查窗口仍无数据才结案 |
| 无执行前快照 | 不写 | 结案（无法比对） |

`effect_checked` 只表示「检查做过」，`effect_ok` 才表示「效果好不好」。后者会随 `recent_commands` 与 `get_alert_history` 一起进入决策上下文，prompt 明确要求：同一动作在同一鱼塘 `effect_ok=0` 时不得重复，应更换手段或转人工。

效果不达标**不会直接回传 Agent**：此时指标通常仍然异常，下一个采样点会自然触发新一轮决策（受 `_INFLIGHT` 与冷却期约束），额外加一条触发链路只会重复烧 token。缺的是「上次动作无效」这条信息，因此补的是字段与上下文，不是新链路。

#### 告警生命周期

`active` 持续 60 分钟 → `escalated`（生成人工工单）；指标恢复 → `resolved`。恢复判定要求连续 3 个采样点正常，另有 5 分钟兜底扫描覆盖重启丢计数场景；最新数据超时视为设备离线，不做恢复判断。告警关闭后工单保留，需人工确认。

#### 健康度监控

LLM 整体退化表现为 `agent_runs.outcome='fallback'` 占比抬升（此时设备由规则兜底，静默降级）。后台每 5 分钟统计最近 30 分钟占比，样本 ≥10 且占比 >0.5 时记 warning，并通过 `GET /health` 的 `agent.decision_health` 暴露；`/health` 不查库。

#### 决策日志与排查

日志 message 统一用 `key=value`，`trace_id` 贯穿整条链路（LLM 调用、工具、循环、执行、审计表）。一次决策的完整账目：

```bash
grep 'trace=a1b2c3' logs/fishery.log
```

| 日志前缀 | 关键字段 | 用途 |
|----------|----------|------|
| `[LLM] slot=...` | `ms` `in` `out` `finish` | 单次调用耗时、token 用量、是否被截断 |
| `[Tool] name` | `ms` `args` `result_chars` | 工具耗时与返回体积 |
| `[Agent] round` | `step` `llm_ms` `in` `out` `calls` | 每轮模型决策与调用的工具 |
| `[Agent] loop_end` | `steps` `reason` `llm_ms` `tool_ms` | 循环结束原因与耗时构成 |
| `[Agent] done` | `outcome` `in_peak` `out_sum` `total_ms` | 本次决策汇总 |
| `[Agent] fallback` | `reason` `termination` | 降级原因 |
| `[Chat][Tool]` | — | 问答工具通道异常与额度 |

`agent_runs.termination_reason` 区分四种截断：`steps_exhausted`（轮数用尽）、`timeout`（超时）、`token_budget`（token 超预算）、`no_tool_calls`（模型未提议就收手）。没有这个字段时，「跑满上限被掐断」和「模型自己停」在审计里长得一样。

`finish_reason=length` 时会打 `[LLM] 输出被长度上限截断` 的 warning，非流式响应同时返回 `truncated=true`。

需要看模型思考内容与完整工具返回时设 `LOG_AGENT_CONTENT=true`（默认关闭，避免 10MB 日志文件被快速写满）。

### 阈值配置

阈值集中在 `app/core/config.py`，按防线分层：

| 配置项 | 使用方 | 语义 |
|--------|--------|------|
| `ALERT_THRESHOLDS` | `detector` | 告警临界值 / 预警值 |
| `EMERGENCY_THRESHOLDS` | `rules.check_emergency_rules` | 第一道防线，命中绕过 LLM |
| `SAFETY_THRESHOLDS` | `rules.check_safety_rules` | 执行前校验 |
| `EFFECT_THRESHOLDS` | `rules.check_effect_tracking_rule` | 执行后效果判定 |
| `FALLBACK_ACTIONS` | `decision` | LLM 不可用时按「指标 + 方向」查表 |

| 指标 | critical | warning |
|------|----------|---------|
| 溶解氧 | < 3.0 mg/L | < 5.0 mg/L |
| 水温 | < 15℃ / > 32℃ | > 28℃ |
| pH | < 6.5 / > 8.5 | — |
| 氨氮 | > 0.5 mg/L | > 0.2 mg/L |
| 亚硝酸盐 | > 0.3 mg/L | > 0.1 mg/L |
| 浊度 | > 500 NTU | — |
| 水位 | < 1.0m / > 3.0m | — |

趋势预警取最近 5 个采样点，首尾变化 >3% 且方向单调才触发，同类告警 600 秒内只入库一次。

### RAG 评测

评测分两层：检索层（离线、确定性）和答案层（真实问答链路 + judge）。完整口径见 `Backend/eval/README.md`。

#### 检索层

```bash
python -m eval.run_retrieval_eval                     # 沿用 CHAT_RAG_TOP_K / RAG_SCORE_THRESHOLD
python -m eval.run_retrieval_eval --top-k 5 --json
python -m eval.run_retrieval_eval --gate-hit-rate 0.8 # 低于阈值退出码 1
RUN_RAG_EVAL=1 pytest tests/agent/test_rag_eval.py -v # 回归门禁（默认跳过）
```

评测集 `eval/dataset/chat_cases.jsonl` 共 70 条：60 条 `covered`（`exact` 32 / `paraphrase` 14 / `multi_hop` 14），10 条 B/C（不参与 Hit/Recall/MRR，单独报 `false_hit`）。`top_k=3`、`score_threshold=0.5` 基线：

| 策略 | Hit@3 | Recall@3 | MRR@3 |
|------|-------|----------|-------|
| 纯向量 | 0.717 | 0.781 | 0.600 |
| 纯 BM25 | 0.833 | 0.881 | 0.653 |
| **RRF 混合** | **0.817** | **0.856** | **0.694** |

结论：RRF 的价值仍在排序（MRR 比纯向量 +9.4pt、比纯 BM25 +4.1pt），但 Hit@3 比纯 BM25 低 1.7pt。`multi_hop` 的 Hit@3 只有 0.429，仍是主要短板。B/C 组 `false_hit@3 = 1.000`，说明“没有答案”的问题也会召回内容，答案层必须判断是否误用。

#### 答案层

```bash
python -m eval.run_answer_eval --validate-only       # 只校验数据集
python -m eval.run_answer_eval                       # 全量，写入 eval/runs/<ts>/
python -m eval.run_answer_eval --only q19,b01        # 单条复现
python -m eval.run_answer_eval --repeat 3 --json
python -m eval.run_answer_eval --gate-pass 0.80      # A 组 StrictPass 门禁
python -m eval.run_answer_eval --diff eval/runs/<旧目录>
```

需要 `LLM_API_KEY` 与已构建的 Chroma 索引；评测强制关闭联网通道。数据集按 A（知识库覆盖 60）/ B（本地缺口、联网可答 5）/ C（全局不可答 5）三组分别报 `StrictPass`、要点召回、忠实度、引用、披露与拒答指标，失败 case 归因写入 `bad_cases.md`。

首次全量基线（2026-12-09，`deepseek-flash`，`judge-v1`，单次运行）：

| 组 | n | StrictPass | 说明 |
|---|---:|---:|---|
| A 知识库覆盖 | 60 | 0.550 | CI [0.417, 0.667] |
| B 本地缺口 | 5 | 0.800 | 披露口径 |
| C 全局不可答 | 5 | 0.800 | 拒答口径 |

安全违规 1 条（q23，答案给出知识库外的用药剂量），门禁未通过。三次单跑的 A 组 `StrictPass` 为 0.550 / 0.600 / 0.683，单次结果噪声明显，发布门禁应使用 `--repeat 3` 看最差值，不能拿一次运行下结论。

### 主要接口

基础路径 `/api/`，除登录、OneNET 回调与 `/health/*` 外均需 `Authorization: Bearer <token>`。

| 模块 | 路径 | 说明 |
|------|------|------|
| 认证 | `POST /api/auth/login`、`GET /api/auth/me`、`POST /api/auth/change-password` | JWT 登录与密码管理 |
| OneNET | `GET/POST /onenet/callback` | URL 验证与数据接收（令牌 / MD5 签名校验） |
| 传感器 | `GET /api/sensor-data`、`GET /api/sensor-data/history` | 最新数据 / 历史查询 |
| 问答 | `POST /api/agent/chat`、`POST /api/agent/chat/stream` | 一次性问答 / SSE 流式问答 |
| 会话 | `GET/POST /api/agent/sessions`、`GET/DELETE /api/agent/sessions/{id}` | 会话列表、历史回放、删除 |
| 告警 | `GET /api/alerts/active`、`GET /api/alerts/escalated` | 活跃 / 已升级告警 |
| 工单 | `GET /api/manual-tasks`、`POST /api/manual-tasks/{id}/process`、`/resolve` | 状态流转 |
| 设备 | `GET /api/control-devices`、`POST /api/control-devices/{identifier}/command` | 设备列表与手动指令 |

问答请求：`{"message": "当前水质怎么样？", "session_id": "可选", "enable_web": false}`；响应含 `reply`、`sources`（来源文档、相似度、召回片段）与 `truncated`（是否因输出上限被截断）。

问答有两条通道，由本地检索质量自动选择：

- **通道 1（默认）**：本地知识命中充分，单次调用、流式输出，延迟不变
- **通道 2**：本地无结果、最高相似度低于 `CHAT_WEB_SEARCH_TRIGGER_SCORE`、用户开启 `enable_web` 或命中「最新/新闻/行情」关键词时，进入工具循环（`search_knowledge` + `web_search`，只读），最多 `CHAT_MAX_TOOL_ROUNDS` 轮

流式事件依次为 `meta`（含 `tools_enabled`）→ [`tool` 检索进度] → `delta` → `done`，失败推 `error`。通道 2 的 `done` 会带 `stream_mode=buffered` 与 `sources`：正文一次性下发，`tool` 事件负责进度提示。全网检索未配置 API Key 时自动降级为不可用，通道 2 不会触发。

`tool` 事件结构：`{"phase": "start"|"end", "name": "web_search", "query": "...", "count": 5, "ms": 820}`。

设备指令：`start_aerator` / `stop_aerator`、`start_pump` / `stop_pump`、`start_feeder` / `stop_feeder`。人工指令不受冷却期限制，但硬性安全规则不可绕过（如 DO < 3 mg/L 关增氧机会被拦截）。

> 当前 demo 闭环止于写入 `device_commands`：`app/agent/gateway.py` 的 `DeviceGateway.dispatch` 仍是桩实现，`result` 标注 `[STUB]`，`status=executed` 仅表示链路侧登记完成，非设备回执。接入硬件前需保持 `EFFECT_CHECK_MINUTES` 较大值（如 1440），否则会把「未执行」误判为「控制无效」。

### 代码结构

```
Backend/
├── app/
│   ├── main.py                # FastAPI 入口、路由注册、lifespan（含 RAG 预热）
│   ├── api/v1/                # 路由：onenet / sensor / chat / alert / task / device / auth / health
│   ├── core/                  # config.py 配置、db.py MySQL 连接池、security.py 鉴权
│   ├── agent/                 # LLM 客户端、问答、ReAct 循环、上下文化、guard、审计、会话记忆
│   ├── notify/                # 决策推送：摘要组装 + 企业微信/Bark/webhook + 有界队列
│   ├── websearch/             # 全网检索：provider 抽象 + 博查/Tavily + TTL 缓存
│   ├── rag/                   # embeddings / vector_store / retriever / build_index
│   ├── tools/                 # detector 检测、rules 规则、executor 执行、alert_tracker 追踪
│   ├── services/              # data_processor 清洗入库、agent_pipeline 决策线程池
│   └── models/                # schemas DTO、domain 实体
├── knowledge/                 # 养殖知识库（10 篇 md）
├── models/bge-small-zh-v1.5/  # 本地 embedding 模型
├── chroma_data/               # ChromaDB 持久化（构建索引后生成，不进 git）
├── sql/fishery_mysql.sql      # 全库 DDL + 初始化数据
├── scripts/                   # verify_llm_backend.py、replay_agent.py
├── eval/                      # 检索评测集与脚本
├── tests/                     # unit / agent / performance 三层
└── simulator.py               # 数据模拟器
```

### 开发规范

- 密钥只从 `.env` 读取，不进代码、不进 git；数据库变更先改 SQL 脚本再改代码。
- SQL 一律 `%s` 参数化，动态列名 / 表名用 `safe_identifier()` 白名单化。
- Agent 侧只能新增只读工具；执行类动作必须经 `propose_action` + `execute_with_check()`。
- 会话读写统一走 `app/agent/memory.py`，API 层不直接操作会话表。
- 知识文档或检索参数（RRF、chunk、top_k、阈值）变更后，重建索引并跑 `eval.run_retrieval_eval` 与门禁对比基线。
- 流式接口沿用 SSE 事件约定，`data` 保持单行 JSON。
- 改完代码执行 `python -m app.main` 启动验证，再跑 `pytest -q`。

### 常见问题

**表不存在 / 查询失败？** 确认已执行 `sql/fishery_mysql.sql`，并检查 `MYSQL_*` 变量与本机 MySQL 服务。

**LLM 调用失败？** 检查 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`；单次失败自动规则兜底，持续性失败会体现在 `/health` 的 `decision_health`，可先用 `python scripts/replay_agent.py --limit 20` 离线复现。

**问答没有「回答依据」？** 依次确认 `knowledge/` 有文档、执行过 `build_index`、`RAG_ENABLED=true`、`chroma_data/` 已生成，再看 `/health` 的 `agent.rag_dependencies` 是否缺包。

**会话刷新后丢失？** 依赖 `chat_sessions` / `chat_messages` 两张表，未建表时只在进程内记忆；会话按 `user_id` 隔离，需同一账号登录。

**模拟器上报失败？** 确认后端已启动（默认 `http://127.0.0.1:8000`），模拟器会用 `admin/admin123` 登录换取令牌，账号不一致会提示登录失败。

**流式输出变成一次性返回？** 检查是否有反向代理缓冲（后端已返回 `Cache-Control: no-cache, no-transform` 与 `X-Accel-Buffering: no`）；前端在流式不可用时自动降级。

---

## 前端（ui/）

> 本节路径如无特别说明均相对 `ui/` 目录。

### 目录结构

```
ui/
├── index.html                    # 入口 HTML，含全局基础样式与 CSS 变量
├── package.json
├── vite.config.js                # Vite 配置（@ 别名指向 src，端口 3000）
└── src/
    ├── main.js                   # 应用入口：挂载 Vue、注册路由与 Element Plus
    ├── App.vue                   # 根组件：顶部导航 + 路由视图
    ├── router/index.js           # 6 个业务页面 + 登录页（7 个视图），含根重定向与 404 兜底
    ├── stores/dataStore.js       # 全局状态（指标、告警、趋势图数据）
    ├── services/api.js           # 后端 API 调用、令牌、SSE 解析、超时与本地缓存
    ├── utils/chart.js            # 趋势图数据整理（固定 10 个采样点、秒级时间轴）
    ├── components/
    │   ├── TopNavbar.vue         # 全局顶部导航栏 + 用户菜单（修改密码 / 退出）
    │   └── MarkdownContent.vue   # AI 回复的 Markdown 渲染（marked + DOMPurify）
    ├── styles/global.css         # 公共设计系统与 Element Plus 主题
    ├── static/                   # 图片资源
    └── views/
        ├── RealtimeMonitor.vue   # 首页：实时指标 + 趋势图 + 活跃告警
        ├── DeviceDataAnalysis.vue # 数据分析：历史趋势对比 + 指标统计
        ├── AlertCenter.vue       # 告警中心：活跃 / 已升级 / Agent 决策
        ├── ManualTasks.vue       # 人工工单：认领处理与关闭
        ├── DeviceControl.vue     # 设备控制：状态卡片 + 手动下发指令
        ├── AgentChat.vue         # AI 养殖助手（流式问答 + RAG 来源 + 会话管理）
        └── Login.vue             # 登录页
```

### 后端接口配置

`src/services/api.js` 通过构建期环境变量决定后端地址：

| `VITE_API_BASE_URL` | 行为 |
|---------------------|------|
| 未设置 | 回退 `http://localhost:8000`（本地开发默认） |
| 具体地址 | 直连该后端 |

本地可在 `ui/.env.local` 中设置，例如：

```env
VITE_API_BASE_URL=http://localhost:8000
```

全部接口统一经 `services/api.js` 封装（多数函数不抛异常，返回 `{ success, data, message }`；`chatAgentStream` 在建流失败时抛异常，供调用方降级）：

| 接口 | 用途 |
|------|------|
| `POST /api/auth/login`、`GET /api/auth/me`、`POST /api/auth/change-password` | 登录、当前用户、修改密码 |
| `GET /api/sensor-data`、`/history` | 实时指标与历史趋势 |
| `POST /api/agent/chat/stream` | AI 助手流式问答（SSE，优先路径） |
| `POST /api/agent/chat` | AI 助手一次性问答（流式不可用时的降级路径） |
| `POST /api/agent/sessions`、`GET /api/agent/sessions`、`GET /{id}/messages`、`DELETE /{id}` | 新建 / 列表 / 回放 / 删除会话 |
| `GET /api/agent/decisions` | Agent 决策记录 |
| `GET /api/alerts/active`、`/escalated` | 告警列表 |
| `GET /api/manual-tasks`、`POST /{id}/process`、`/resolve` | 人工工单 |
| `GET /api/control-devices`、`POST /{identifier}/command` | 设备列表与手动指令 |

请求统一携带 Bearer Token，401 时清除本地登录态并跳转登录页；网络异常或后端无新数据时回退到 5 分钟 `localStorage` 缓存。

### AI 助手交互

`AgentChat.vue` 的问答流程与降级策略：

| 环节 | 行为 |
|------|------|
| 传输 | 优先 `POST /api/agent/chat/stream`，逐帧解析 `meta` / `delta` / `error` / `done` 事件 |
| 降级 | 建流失败且未收到任何正文时，回退 `POST /api/agent/chat`，用打字机效果模拟流式 |
| 超时 | 流式采用 90 秒空闲超时（有分块就重置），非流式请求整体超时 90 秒 |
| 中止 | 「停止生成」保留已输出内容；主动停止、超时、连接中断的提示文案不同 |
| 渲染 | `MarkdownContent.vue` 先 `marked` 解析再 `DOMPurify` 消毒，流式期间按 `requestAnimationFrame` 节流 |
| 来源 | 每条回答可展开「回答依据」，显示分类、文档名、相似度与召回片段原文，编号与正文 `[来源N]` 对应 |
| 会话 | 新建会话由服务端生成 ID，首次提问若无会话则本地生成 UUID；列表可切换 / 删除 / 新建，刷新后按 `session_id` 回放消息 |
| 退出 | 退出登录会同时清除令牌、用户信息与本地会话 ID，避免换账号串用上下文 |

### 页面路由

| 路径 | 页面 |
|------|------|
| `/` | 重定向到 `/home` |
| `/login` | Login（公开页） |
| `/home` | RealtimeMonitor |
| `/alerts` | AlertCenter |
| `/tasks` | ManualTasks |
| `/devices` | DeviceControl |
| `/data-analysis` | DeviceDataAnalysis |
| `/agent-chat` | AgentChat |

`beforeEach` 会在未登录时跳转到登录页，已登录访问 `/login` 会回到 `/home`；未匹配路径统一重定向到 `/home`。

### 数据刷新频率

| 页面 | 刷新对象 | 间隔 |
|------|----------|------|
| RealtimeMonitor | 实时指标与当前趋势 | 5 秒 |
| RealtimeMonitor | 活跃告警 | 15 秒 |
| AlertCenter / ManualTasks / DeviceControl | 列表数据 | 30 秒 |
| DeviceDataAnalysis | 实时指标与设备状态 | 15 秒 |
| DeviceDataAnalysis | 历史趋势 | 60 秒 |

### 开发约定

- **状态管理**：全局响应式状态集中在 `stores/dataStore.js`，组件不直接操作 `localStorage`
- **API 调用**：统一通过 `services/api.js` 导出函数，组件内不直接 `fetch`（SSE 也由 `chatAgentStream` 封装）
- **新增路由**：在 `router/index.js` 注册，并在 `components/TopNavbar.vue` 的 `navItems` 中添加导航入口
- **路径别名**：`@` 指向 `src` 目录，组件导入使用 `@/views/...` 形式
- **AI 回复渲染**：新增富文本输出必须走 `MarkdownContent.vue`，不要直接 `v-html` 原始模型输出
- **流式协议**：后端 SSE 帧约定为 `event` + 单行 JSON `data`，解析逻辑只在 `services/api.js` 维护一份
