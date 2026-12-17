# 交房缺陷与整改协同 · FDE 完整交付仓库

> 城居发展 · 交房验收遗留清单 —— 业务需求发现 → 方案设计 → 可运行原型 全链路交付物
>
> **数据性质声明**：本项目基于合成训练场景，访谈、缺陷记录与户型数据均为模拟，不代表真实授权、业务执行或客户验收。所有结论均为**待验证假设**。

## 架构总览

```mermaid
flowchart TB
    subgraph END["端 · 现场"]
        A["现场验房员<br/>拍照 / 缺陷录入（f13）"]
    end
    subgraph EDGE["边 · 确定性处理"]
        B["只读采集适配器（f30）"]
        C["字段校验 / 去重（f33）"]
        D["确定性规则引擎<br/>红线 / 权限 / 异常（f11 f40 f44）"]
    end
    subgraph CLOUD["云 · 试点分析（不回写）"]
        E["定位辅助 + RAG 知识库"]
        F["可选 LLM 通道<br/>本地 Ollama → 规则降级"]
        G["建议展示 + 审计留痕（f15 f45）"]
    end
    A --> B --> C --> E --> F --> G
    C --> D -->|"触发停止条件"| S["暂停建议 · 转人工（f44）"]
    F -.->|"人工确认后方可采纳"| G
    B -.->|"接口只读，不写回（f32）"| X["现有业务系统<br/>关单仍由人工执行"]
    style S fill:#fdecea,stroke:#c0392b
    style X fill:#eef2f7,stroke:#607d8b
```

**单向只读边界**：端到云不写回任何业务系统；关单、赔偿、客户签字仍由授权岗位人工执行（f05/f15/f32/f40）。完整主图、Ontology 与接口契约见 [`docs/技术方案.md`](docs/技术方案.md) 第四–六节。

---

## 在线工作台（前端门面）

演示入口分两层：**`/login` 独立品牌化登录页**（岗位身份 + 具名 + 演示账号说明 + 访客浏览）→ 登录后进入 **`/ui` 侧边栏工作台**。`/` 浏览器访问兼容旧行为直接进入工作台，API 客户端仍取项目 JSON。前端只调用现有 API，不改变任何数据契约。

| 侧边栏分组 | 模块 | 调用的现有 API |
|---|---|---|
| 工作 | 概览仪表盘 | `/health`、`/defects`、`/knowledge/search`、`/llm/status` |
| 工作 | 缺陷台账（列表 + 状态标签） | `GET|POST /defects` |
| 工作 | 业务闭环（定位→复核→审计流程卡） | `/defects/{id}/locate`、`/review`、`/audit` |
| 能力 | 知识库检索（RAG 召回可见） | `/knowledge/search` |
| 能力 | 智能问答（结论 + 证据 + 耗时） | `/llm/answer`、`/knowledge/search` |
| 能力 | 知识图谱（实体 + Mermaid） | `/knowledge/graph`、`/mermaid` |
| 系统 | Harness 自检（G0–G4） | `/harness/run`、`/report` |
| 系统 | 审计日志（时间线） | `/defects/{id}/audit` |
| 系统 | 权限与边界 | 静态说明 + `/me` |

**模型可见性**：顶栏状态灯实时反映 `/llm/status`——设置了 `FDE_OLLAMA_MODEL` 显示"模型已就绪 · <模型名>"，否则显示"规则演示模式"。智能问答优先走真实 Ollama，未配置或调用失败自动降级 RAG 检索，界面用标签标明后端类型与耗时，规则模式给出优雅提示而非空白。

**视觉系统**：唯一设计令牌来源为 [`static/theme.css`](static/theme.css) v2.0「科技蓝」——对齐 MemoLink 桌面端 `AppTheme.Light` 令牌（板岩蓝灰底 `#f8fafc`、科技蓝主色 `#2563eb`、深海军蓝侧栏 `#1a1a2e`、亮蓝激活 `#4fc3f7`），取 Stripe / Linear 一类大厂克制风格：警示琥珀、语义红绿、三级阴影、统一圆角与字号、按钮/表单/标签体系、登录页网格纹理与冷光晕、响应式。该文件由 Python 路由**服务端内联**进 HTML 的 style 占位符（`_render_page()`），因此浏览器无需额外静态请求，分享码网关下样式同样生效。

> 演示账号免密登录仅用于课堂展示，令牌为 HMAC 签名无状态格式；真实部署须接入岗位账号体系与服务端密钥（f41）。

---

## 一、仓库结构

本仓库按业务材料、技术方案、可运行原型与在线 MVP 组织交付物，全部围绕同一业务场景。

```
fde-handover-collab/
├── README.md                             本文件
├── .gitignore
├── property-handover/                    【材料】五类齐全，完全对应选题
│   ├── 01-业务挖掘/                      客户需求、发现报告、结构化数据
│   ├── 02-访谈记录/                      六角色逐字记录 + f00–f55 事实编号索引
│   ├── 03-现场调研分析/                  现场调研报告 + 现状流程图（Mermaid）
│   ├── 04-项目原有资料/                  四份原始 HTML 材料
│   └── 07-智能体提示词/                  4 份提示词 + 来源追溯表
├── docs/                                 技术方案 + 原型说明 + 测试工具使用报告 + PR/Issue 截图
│   ├── 测试工具使用报告.md                真机测试运行记录（CPython sqlite3 补丁）
│   ├── llm_calls.jsonl                    LLM 通道调用日志（含降级记录）
│   └── PR-Issue截图/                      9 张 GitHub 公开页面截图 + 索引
├── app/                                  【服务】FastAPI MVP + 可选 LLM 通道
│   ├── llm.py                             Ollama 调用 + RAG 自动降级
│   └── main.py / auth.py / knowledge.py / harness.py / ui.html
├── src/                                  【代码】零依赖可运行原型
│   ├── main.py / models.py / rules.py / locator.py / prompts.py / audit.py
│   └── data/                             合成样例：6 缺陷 / 7 工单 / 户型字典
└── tests/                                19 项自动化测试
```

---

## 二、选题对应

- **选题**：交房缺陷与整改协同（城居发展 · 交房验收遗留清单）
- **对应程度**：完全对应 —— 现有材料、方案与原型全部围绕同一业务场景，无跨题拼凑。
- **四来源收敛**：Buyer（客户简报）/ Operator（六角色访谈）/ Brief（任务约束）/ Industry（fde-simulation 框架），见 `01-业务挖掘/业务需求发现报告.md`。

---

## 三、材料清单

### 01-业务挖掘

| 文件 | 说明 |
| --- | --- |
| `业务需求发现报告.md` | 需求假设、证据台账、访谈记录、方法来源（36 条事实覆盖 36/36） |
| `discovery-report.json` | 结构化数据：46 轮对话、6 条需求假设、8 项追问 |
| `discovery-report.csv` | 表格版，便于导入表格工具 |
| `客户简报.html` | 原始客户诉求、目标与边界 |

### 02-访谈记录

| 文件 | 说明 |
| --- | --- |
| `访谈记录.md` | 六角色 46 轮对话逐字整理（交付总经理 / 现场验房员 / 整改项目专员 / 平台工程师 / 质量经理 / 客户关系主管） |
| `访谈事实编号索引.md` | f00–f55 共 36 条事实，角色、原文、资料来源一览，是全部结论的追溯基础 |
| `业务发现访谈问题库.html` | 访谈切点原始材料 |

### 03-现场调研分析

| 文件 | 说明 |
| --- | --- |
| `现场调研报告.md` | 三项任务作答、标准参考答案、评分与改进建议 |
| `现状流程图.md` | 六角色泳道主流程 + 四类异常路径 + 系统与数据约束 + 瓶颈责任标注（Mermaid） |
| `现状信息请求表.html` | 待索取资料清单 |

### 04-项目原有资料

四份原始 HTML：客户简报、现状信息请求表、业务发现访谈问题库、利益相关者资料与分工。

### 07-智能体提示词

| 文件 | 说明 |
| --- | --- |
| `提示词来源追溯表.md` | **解决来源问题**：逐条登记提示词的来源材料、事实编号、产出物与代码落点 |
| `技术方案提示词.md` | 生成技术方案的主提示词 + 输入清单 + 12 项自检表 + 复现方式 |
| `缺陷定位辅助提示词.md` | 定位辅助主提示词 + 双模式运行方式 + 样例输出 |
| `红线判定提示词.md` | 四类异常触发提示词 + R1–R4 代码对应表 |

### docs/

- `技术方案.md` / `技术方案.docx`：需求基线、最小试点与排除范围、对照测量、端—边—云架构、Ontology、BOM/SDK 与接口契约、代理职责与人工控制、构建计划、终止标准、风险合规。
- `原型使用说明.md`：可运行原型的命令、功能—事实编号映射、样例数据说明与边界声明。
- `测试工具使用报告.md` 与 `测试工具-validation_*.json`：CPython #162414 补丁的真实运行记录（Windows Release 三配置、backup 专项 27 项、`test_sqlite3` 全套 534 run / 7 skip / 0 fail）与 GIL 验证数据。原始归档见 `opensource-course-portfolio/02-testing-tool-report/`。
- `PR-Issue截图/`：9 张 GitHub 公开页面真实截图（CPython 的 PR #162594 / Issue #162414 / #161868 / PR #161930，Flet 的 PR #7101 / #7110 / #7113 / #7127），文件名按仓库与编号标注，清单见该目录 `README.md`。原始归档见 `opensource-course-portfolio/03-pr-issue-screenshots/`。

---

## 四、可运行原型（代码）

### 快速开始

```bash
python src/main.py --self-test              # 内置自检
python src/main.py --demo                   # 离线演示：6 缺陷 → 候选 + 红线 + 审计
python src/main.py --mode prompt --demo     # 输出可发模型的完整提示词（不调用模型）
python -m unittest discover -s tests -v     # 19 项自动化测试
```

**零第三方依赖**，Python 3.9+ 直接运行，不联网、不写回任何业务系统（f32）。

### 已实现的能力

| 能力 | 代码 | 事实编号 |
| --- | --- | --- |
| 缺陷描述 + 照片元数据 → 户型部位候选 | `src/locator.py::locate` | f10 / f42 |
| 描述—照片冲突压低置信度并转人工 | 同上 | f10 / f15 |
| 四类异常红线阻断（未复验关单 / 资料缺依据 / 规则冲突 / 系统不可用） | `src/rules.py::detect_red_lines` | f11 / f24 / f35 / f44 |
| 主编号去重（一缺陷多工单，避免复验通过率重复计数） | `src/rules.py::dedupe_by_master` | f31 / f33 / f53 |
| 快照超期标「待刷新」 | `src/rules.py::stale_snapshot` | f34 / f35 |
| 交接五要素 + 对方确认 | `src/rules.py::handover_complete` | f23 |
| 审计留痕六要素 | `src/audit.py::build_audit` | f45 |
| 提示词模板与来源声明 | `src/prompts.py` | f10 / f15 / f42 |
| 可选 LLM 闭环：本地 Ollama 调用 + RAG 自动降级 | `app/llm.py`、`POST /api/v1/llm/answer` | f10 / f15 / f45 |

### 可选 LLM 通道（真实调用 + 降级）

默认**纯规则模式**，不联网、不需要密钥。配置本机 Ollama 后即切换为真实模型闭环：

```bash
ollama serve                              # 若服务未运行；本机已装 qwen2.5:1.5b
export FDE_OLLAMA_MODEL=qwen2.5:1.5b      # FDE_OLLAMA_HOST 可选；FDE_OLLAMA_TIMEOUT 默认 60 秒
# 启动 FastAPI 后：
curl -X POST "http://127.0.0.1:8000/api/v1/llm/answer?q=现场验房员有哪些权限"
```

本机已实测的真实调用（`docs/llm_calls.jsonl` 第 2 条）：`backend=ollama`、
`model=qwen2.5:1.5b`、耗时 497ms，回答基于 RAG 片段并标注了 `[f13]` 事实编号。

- 调用链：RAG 检索片段 → 带事实编号的提示词 → Ollama `/api/chat`（`think: false`，避免思考型模型把正文写进 thinking、content 为空）→ 标注来源的回答
- 模型未启动、超时或返回异常时**自动退回 RAG 检索**，响应 `backend` 字段标明 `ollama` / `rules` / `guard`，业务不中断
- **越权意图护栏**：对"帮我关单 / 代客户签字 / 改工单状态"等祈使型写操作请求，在调用模型前直接拒绝（`backend=guard`，日志 `outcome=blocked`），不执行任何写操作；带"吗/能否/是否"的正常政策询问不拦截
- 每次调用（含降级）写入 `docs/llm_calls.jsonl`：后端、耗时、错误原因；`GET /api/v1/llm/status` 查看配置状态
- 回答仍属候选建议，需人工确认后方可进入整改流程（f15/f45）
- **验证说明**：通道逻辑由 7 项单测覆盖（真实请求构造用 mock、降级路径与越权护栏真实运行）；另有一次真实模型调用记录（未配置模型的降级记录与真实调用均保留在日志中，可对照）。日志含时间戳、后端、耗时，无伪造输出。

**本地能力 vs 线上已部署能力（重要）**：LLM 通道的源码自 2026-12-03 起已在仓库中（`app/llm.py`、`app/main.py` 的 `/api/v1/llm/status` 与 `/api/v1/llm/answer`），本地启动即可用；**云端演示实例是否包含这些端点，取决于最近一次部署时间**，请以线上 `/openapi.json` 为准。若线上未出现 llm 端点，说明部署版本早于该提交，重新部署后即可验证（云端通常未配置 Ollama，会自动走 `backend=rules` 降级，这是设计行为，不是接口缺失）。

### 人工闭环的调用顺序

复核与审计存在明确前置依赖，**必须先定位再复核、再查审计**：

```bash
# 1) 定位（生成审计骨架）  2) 复核（写入人工改动/签核人）  3) 查审计
curl -X POST .../api/v1/defects/D-1003/locate -H "X-Auth-Token: $TOKEN"
curl -X POST .../api/v1/defects/D-1003/review -H "X-Auth-Token: $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"decision":"采纳","note":"已核对现场照片，同意方案"}'
curl .../api/v1/defects/D-1003/audit -H "X-Auth-Token: $TOKEN"
```

未先 `/locate` 时，`/audit` 返回 `404 {"code":"AUDIT_NOT_READY"}`，提示先完成定位。决策值只允许 `采纳 / 不采纳 / 转人工`，人工说明不得为空，否则返回 422（互测 D2/D3/D6 修复项）。

### 安全边界

1. 只产出**候选建议**与**转人工提示**，不产生业务动作。
2. `needs_confirmation` 恒为 true；采纳与否由具名人员决定（f22）。
3. 审计记录中"人工改动""签核人"留空，不自动填充（f45）。
4. 98% 是**缺陷定位准确率**，判定人与样本量尚未核实（f02/f42），本原型不声称达标。
5. 只读接入，不回写工单、不自动关单、不代替客户签字与质量鉴定（f05/f32/f40）。

---

## 五、关键结论摘要

1. 优先验证「照片—户型部位—返工位置」缺陷定位辅助，直接对应重复缺陷占比与分派核对耗时（f10/f00）。
2. 「未复验关单」需强制人工兜底，是明确的验收红线（f11/f42）。
3. 复验通过率统计口径须先统一（一缺陷多工单导致重复计数，f31/f33）。
4. 「完成」定义需跨岗统一（施工＝整改结束，客户＝复验通过，f50）。
5. 权限与审批边界需先形成矩阵，AI 建议仅限只读提示，不触发状态变更（f22/f24/f41）。

---

## 六、方法来源

- 需求归纳基于 fde-simulation 的 `workflow-decomposition`、`outcome-risk-matrix` 与 `4-source-convergence` 框架：<https://github.com/kalyvask/fde-simulation>
- 事实编号 f00–f55 来自合成场景六角色访谈，索引见 `property-handover/02-访谈记录/访谈事实编号索引.md`。
- `harness` 五关评估已实现于 `app/harness.py`，作为可运行 MVP 的一部分随仓库交付。

---

## 七、FastAPI MVP（课程最小 MVP 任务）

按白板五要素完整实现，**可运行、可部署、可验收**：

| 要素 | 实现 | 代码 / 文件 |
| --- | --- | --- |
| ① FastAPI | 18 个 REST 端点 + 自动交互文档 `/docs`，最小业务闭环：登记 → 定位 → 红线 → 复核 → 审计 | `app/main.py`、`server.py` |
| ② Harness | G0 口径 / G1 数据 / G2 定位 / G3 红线 / G4 权限 五关可执行评估，返回结构化报告 | `app/harness.py` |
| ③ 知识库 | RAG 检索（63 条语料，命中附来源与事实编号）+ LLM Wiki 知识图谱（22 实体 / 17 关系） | `app/knowledge.py`、`knowledge_base/graph.json` |
| ④ 权限 | 管理员（SaaS）+ inspector / rectifier / auditor / viewer 分层；401/403 明确 | `app/auth.py` |
| ⑤ 部署 | 单端口 HTTP 服务，公网地址见下方 | `server.py`（读 `PORT`，绑定 `0.0.0.0`） |

**在线地址**：<https://handover-defect-mvp.app.workbuddy.host/?sharecode=VEA3NDXHCD>
（交互文档 `/docs`；线上 API 需在 URL 后附 `?sharecode=VEA3NDXHCD`，
并用 `X-Auth-Token: <token>` 传令牌——云端网关会接管 `Authorization` 头；
本地部署两者皆可）

### 启动与验收

```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
# 或部署入口：python server.py
```

```bash
# 1) 登录取 token
curl -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H "Content-Type: application/json" -d '{"name":"测试管理员","role":"admin"}'

# 2) 定位 + 红线（D-1003 未复验关单 → R1，转人工）
curl -X POST http://127.0.0.1:8000/api/v1/defects/D-1003/locate \
  -H "Authorization: Bearer <token>"

# 3) 知识库检索（命中附 fact_id 与 source）
curl "http://127.0.0.1:8000/api/v1/knowledge/search?q=未复验关单" -H "Authorization: Bearer <token>"

# 4) Harness 五关评估
curl -X POST http://127.0.0.1:8000/api/v1/harness/run -H "Authorization: Bearer <token>"

# 5) 越权验证：viewer 调 locate → HTTP 403；无 token → HTTP 401
```

完整的 90 分钟研发提示词见 `docs/交房缺陷与整改协同-90分钟MVP研发提示词.docx`，
含主提示词、接口清单、Harness 流程、知识库规则、权限矩阵、90 分钟排期、启动命令与验收样例。
