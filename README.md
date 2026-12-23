# knowGraph

`knowGraph` 是一个面向 Linux 命令的离线知识应用：以知识包和源码深度包为数据源，提供全文搜索、命令详情、交互式调用关系图、图谱探索、场景速查表，以及 Kùzu / SQLite 图存储和可选的 Neo4j 导出。

当前支持：

- 离线知识包：111 个 GNU 命令（tldr 说明、分类、示例、参数），中文描述优先取 tldr 中文页，缺失时用 `build/zh_descriptions.yaml` 补全
- 源码深度包：tree-sitter 解析 C 源码，提取入口函数、可达调用图（每个命令最多约 40 个函数）与中英文函数说明
- 命令详情页：示例复制、参数、源码结构、交互式调用关系图、函数说明（a-z 排序）、官方文档链接、本机信息刷新
- 导入 / 导出页：上传 `.c` / `.h` / `.cpp` / `.hpp` 等源码，用 tree-sitter 分析函数与调用关系，预览调用图和函数说明，导出 Markdown（含 Mermaid 图）、TXT、Word（内嵌渲染图）或 JSON
- 命令图谱：Kùzu（默认，可用时）或 SQLite CTE 图存储，支持导出到 Neo4j
- 全文搜索：SQLite FTS5（不可用时回退 LIKE），返回中文摘要
- 场景速查表：8 张场景页随知识包一起发布
- 本地 HTTP 服务：FastAPI + 会话 token 鉴权，可直接托管前端构建产物，OpenAPI 文档在 `/docs`
- 前端：Vite + React + TypeScript，简体中文 / English 切换，浅色 / 深色主题
- 桌面二进制：PyInstaller 打包（`packaging/`），三平台产物由 GitHub Actions 生成

## Quick Start

### 1. Prepare

项目优先使用仓库内的 Python 虚拟环境，并安装为可编辑包：

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

国内网络如遇 PyPI 超时，可改用镜像：

```bash
.venv/bin/pip install -i https://mirrors.aliyun.com/pypi/simple/ -e ".[dev]"
```

前端需要 Node.js 与 npm，首次使用先构建一次：

```bash
cd frontend
npm install
npm run build
cd ..
```

`frontend/dist` 是 `knowgraph serve` 默认托管的前端目录。

导入或分析 C / C++ 源码需要 tree-sitter 源码依赖：

```bash
.venv/bin/pip install -e ".[source]"    # tree-sitter-c / tree-sitter-cpp
```

Word 导出的调用关系图渲染使用主依赖里的 Pillow；未安装 Pillow 时 Word 文件仍会生成，但只包含文字内容。

### 2. Build or Install Data

`data/` 下的数据库不进版本库，需要从知识包生成。`dist/` 下有对应版本的包时直接安装：

```bash
knowgraph pack install dist/knowledge-pack-2026.12.2
knowgraph deep install dist/deep-pack-2026.12.2
knowgraph graph rebuild
```

当前版本：知识包 `2026.12.2`（111 个命令 + 8 张速查表），深度包 `2026.12.2`（33 个 GNU 命令源码分析）。如果 `dist/` 下还没有包，先按后面「Knowledge Pack」和「Source Deep Pack」两节构建。

### 3. Run Web UI

```bash
.venv/bin/knowgraph serve
```

终端会打印 `Session token: ...`，打开 `http://127.0.0.1:8000` 即可使用。服务会把 token 注入 `index.html`，托管页面不需要手动填写；所有 `/api/*` 路由需要 `X-KnowGraph-Token` 头（也接受 `Authorization: Bearer`）。

常用参数：

```bash
.venv/bin/knowgraph serve --port 8787
.venv/bin/knowgraph serve --token verify
.venv/bin/knowgraph serve --graph-engine sqlite
.venv/bin/knowgraph serve --graph-engine kuzu
.venv/bin/knowgraph serve --knowledge-db data/knowledge.db --local-db data/local.db --graph-db data/graph.db
.venv/bin/knowgraph serve --web-root frontend/dist
```

### 4. Frontend Development

```bash
cd frontend
npm run dev        # Vite 开发服务器，/api 代理到 http://127.0.0.1:8000
npm run build      # tsc --noEmit + vite build，产物输出到 frontend/dist
npm run typecheck
npm run e2e        # Playwright 冒烟测试，自动在 8796 端口启动 serve
```

开发服务器不会注入 token，需要把 `knowgraph serve` 启动时打印的 token 填到页面「设置」里。

### 5. Check Current Status

```bash
.venv/bin/knowgraph status
```

输出包括：legacy 数据库路径与命令列表、Neo4j 配置状态、知识包元信息（`command_count`、`pack_version`、`content_hash`、`tldr_repo` 等）以及图引擎信息（`engine`、`nodes`、`edges`）。

## CLI Commands

统一入口是安装后的 `knowgraph` 命令；`scripts/knowgraph.py` 是保留的兼容垫片，指向同一个 CLI。

```bash
knowgraph serve [--host 127.0.0.1] [--port 8000] [--token TOKEN]
                [--knowledge-db data/knowledge.db] [--local-db data/local.db]
                [--graph-db data/graph.db] [--graph-engine ENGINE] [--web-root DIR]
knowgraph web                       # serve 的旧别名
knowgraph search "list directory" [--limit 10]
knowgraph show grep
knowgraph status
knowgraph pack install <pack_dir>
knowgraph pack update <pack_dir>
knowgraph deep install <deep_pack_dir>
knowgraph graph rebuild [--graph-engine kuzu]
knowgraph db rebuild [--legacy-db data/knowgraph.db]
knowgraph export neo4j [--url URL --username USER --password PASS --database DB]
knowgraph configure-neo4j
knowgraph analyze <source.c> [--man-file FILE] [--tldr-file FILE]   # legacy
knowgraph ingest-command grep                                       # legacy
knowgraph sync-neo4j --all                                          # legacy
```

`analyze`、`ingest-command`、`sync-neo4j` 保留给早期 SQLite 图文档流程，日常使用知识包和深度包即可。

### Local API and Search

```bash
knowgraph search "list directory"
knowgraph search "copy file" --limit 5
knowgraph show grep
```

主要 HTTP 路由（都需要 token）：

- `GET /api/meta`：元信息与 token 要求
- `GET /api/commands`、`GET /api/commands/{name}`：命令列表 / 快照详情
- `GET /api/cheatsheets`、`GET /api/cheatsheets/{slug}`：场景速查表
- `GET /api/search?q=...&limit=10`：全文搜索，返回 `summary` 与 `summary_zh`
- `GET /api/suggest?prefix=...`：命令名补全
- `GET /api/graph/neighborhood/{name}`、`GET /api/commands/{name}/graph`：邻域图
- `GET /api/graph/path`、`GET /api/graph/pipelines/{name}`、`GET /api/graph/alternatives/{name}`、`GET /api/graph/clusters`
- `POST /api/refresh/{name}`：采集本机 man / tldr / `--help` / whatis 数据并更新本地快照
- `GET /api/source/commands`：列出带源码分析的已安装命令
- `POST /api/import/analyze`：提交源码文件（文件名 + 文本内容）并返回函数与调用链分析
- `POST /api/export`：按 `format`（`markdown` / `txt` / `docx` / `json`）导出分析结果，可直接传 `analysis` 或 `command`

运行中的服务在 `/docs` 提供 OpenAPI 文档；`/api/refresh/{name}` 为 POST-only，没有可采集的新数据时返回错误而不是写入空快照。

### Frontend

前端是独立工程（Vite + React + TypeScript）。顶部导航保留首页、分类、图谱、速查表四个高频入口，导入 / 导出、设置、关于收在右侧「更多」下拉菜单里（支持点击外部或 Esc 收起、方向键移动、路由跳转后自动关闭，主题与语言切换独立在外）。页面在 `frontend/src/pages/`：

- `Home`：Hero 搜索、分类入口（图标、命令数与命令预览）和场景速查卡片
- `Browse`：分类浏览
- `Detail`：命令详情，包含示例复制、参数、源码结构、交互式调用关系图、函数说明、本机刷新、「完整参考」分区
- `GraphPage`：图谱探索（Cytoscape），支持邻域、路径、聚类
- `Cheatsheets`：场景速查表
- `ImportExport`（导入导出）：上传 C / C++ 源码或载入已安装命令，预览调用关系图和函数说明，导出 Markdown / TXT / Word / JSON
- `Settings` / `About`：token 与语言主题设置、数据来源与许可说明

调用关系图 `frontend/src/components/CallGraph.tsx` 是自绘 SVG：`main` 居左，直接调用同列对齐，子级向右列展开；直接调用和子级展开用实线曲线，跨模块调用用源分支主色的虚线回绕，按区间分道避让。点击节点或下方函数卡片会高亮 `main` 到该函数的调用路径（路径绿色、选中金色、其余降透明度），双击节点折叠/展开，也支持拖拽平移、Ctrl/⌘+滚轮缩放、全部展开 / 折叠分支和自动适配视口。

### Graph Engines

图数据库默认为 Kùzu（安装后自动使用），Android 或未安装 Kùzu 的环境回退到便携的 SQLite CTE 存储：

```bash
pip install -e ".[kuzu]"          # 可选的嵌入式图引擎
knowgraph graph rebuild           # 用当前引擎重建 graph.db
knowgraph serve --graph-engine kuzu
```

引擎选择默认是 `auto`，可以用 `--graph-engine sqlite` 或 `--graph-engine kuzu` 固定（也支持环境变量 `KNOWGRAPH_GRAPH_ENGINE`），当前引擎和节点/边数量会在 `/api/meta` 与「设置」页显示。

### Knowledge Pack

离线知识包由 `build/` 下的流水线生成（构建需要本地 tldr-pages 克隆）：

```bash
python -m build.fetch_corpus --tldr-dir /path/to/tldr-pages
python -m build.build_pack
knowgraph pack install dist/knowledge-pack-2026.12.2
```

版本号在 `build/manifest.yaml`。知识包内容包括：

- 命令快照（简介、中文描述、示例、参数、分类、家族、关系）
- 8 张场景速查表，位于 `build/cheatsheets/*.yaml`，随知识包一起发布
- 中文描述回退表 `build/zh_descriptions.yaml`：命令有 tldr 中文页时用 tldr 翻译，没有时用该表补全，都没有则留空
- 数据来源为 tldr-pages（CC-BY-4.0），许可与来源也展示在「关于」页

`pack update` 用于升级已安装的知识包；安装后 `graph.db` 可用 `knowgraph graph rebuild` 重建。

### Source Deep Pack

可选的源码深度包把 tree-sitter 解析结果（函数、调用链、中英文函数说明）合并进已安装的快照。语料来自固定清单的 GNU 源码包（清华镜像，33 个命令），也可以手工放置到 `build/sources/<command>/`：

```bash
python -m build.fetch_sources          # 下载 GNU 源码到 build/sources
python -m build.build_deep_pack
knowgraph deep install dist/deep-pack-2026.12.2
```

分析器会在多二进制源码里选择与命令同名的 `main`，沿调用关系做可达遍历（上限约 40 个函数），支持 `.c` 与 `.h` 混合的跨文件分析。装包后命令详情页会出现「源码结构」区块和调用关系图；`build/build_deep_pack.py` 记录的 `file_path` 是相对项目根目录的路径。

### Import and Export

顶部导航「导入导出」（`/import-export`）提供源码上传、预览和文件导出：

- 导入：多选 `.c`、`.h`、`.cpp`、`.cc`、`.cxx`、`.hpp`、`.hh` 等源码（总大小上限 5 MB），C++ 文件使用 tree-sitter-cpp 语法；也可以从下拉里载入已安装的深度包命令
- 预览：与详情页相同的交互式调用关系图（实线树形 + 虚线跨模块调用）和按 a-z 排序的函数说明
- 导出：Markdown（函数说明 + Mermaid 调用图 + 调用明细）、TXT（缩进调用树 + 函数说明）、Word（内嵌 Pillow 渲染的调用图 PNG）和 JSON（完整分析数据）

导出可以针对刚上传的分析，也可以针对任何已安装命令的 `source_analysis`；页面上的「说明语言」控制函数作用使用中文还是英文。

### Desktop Binary

```bash
cd frontend && npm run build && cd ..
pip install pyinstaller
python packaging/build_binary.py       # 产物在 dist/installer/knowgraph/
```

独立二进制的构建配置在 `packaging/`，三平台产物由 `.github/workflows/build-installers.yml` 在 GitHub Actions 中生成；内嵌前端（`frontend/dist` 作为 `web` 数据目录）与 Kùzu 图引擎。

## Architecture

### High-Level Flow

```mermaid
flowchart TD
    SRC["GNU C 源码"] --> ANA["C Source Analyzer (tree-sitter)"]
    ANA --> FN["入口函数 / 可达函数 / 调用链 / 中英文说明"]
    TLDR["tldr / man / 中文描述回退"] --> SNAP["Command Snapshot"]
    FN --> SNAP
    SNAP --> REL["Relation Detector + Pipelines"]
    REL --> PACK["知识包 / 深度包"]
    PACK --> KDB["SQLite knowledge.db (FTS5)"]
    PACK --> GDB["Graph Store (Kùzu / SQLite CTE)"]
    KDB --> API["FastAPI /api + 前端托管"]
    GDB --> API
    API --> UI["React 前端 (搜索 / 浏览 / 详情 / 图谱 / 速查表)"]
    PACK -.-> NEO["可选：Neo4j 导出"]
```

### Module Layout

```text
knowgraph/
  config.py            -> 环境变量加载与共享配置
  domain/
    models.py          -> 快照、函数、参数、速查表等领域模型
    relations.py       -> 关系类型定义
  application/
    service.py         -> 命令处理、文件与数据服务编排
    ports.py           -> 仓储/采集器端口（SearchHit 等）
    refresh.py         -> 本机刷新：man / tldr / --help 合并与校验
    pack_install.py    -> 知识包安装
    deep_pack_install.py -> 深度包合并
    document_builder.py -> 图文档与三元组构建
    source_export.py   -> 调用关系导出（Markdown / TXT / Word / JSON 与 PNG 渲染）
  parsing/             -> man_parser / tldr_parser / custom_parser
  analysis/            -> c_source_analyzer / call_graph / relation_detector
  infrastructure/
    snapshot_repository.py -> knowledge.db / local.db 快照存储
    search_index.py    -> FTS5 搜索（LIKE 回退）
    live_collector.py  -> 采集本机 man / tldr / help / whatis
    kuzu_graph_store.py / sqlite_graph_store.py / graph_store_factory.py
    neo4j_exporter.py / neo4j_repository.py
    sqlite_repository.py / legacy_migration.py
    pack_reader.py / deep_pack_reader.py / graph_rows.py / translator.py
  interfaces/
    cli.py             -> knowgraph 命令入口
    http_api.py        -> FastAPI 应用、token 鉴权、SPA 托管

build/
  manifest.yaml / source_manifest.yaml / zh_descriptions.yaml
  cheatsheets/         -> 场景速查表
  corpus/ sources/     -> 拉取到的 tldr 语料与 GNU 源码（gitignore）
  build_pack.py / build_deep_pack.py / fetch_corpus.py / fetch_sources.py
  relations_rules.py   -> 关系与管线规则

frontend/
  src/api.ts           -> API 客户端（token 注入与 localStorage 回退）
  src/callGraphData.ts -> 调用图数据构建（与后端 call_graph 对应）
  src/colors.ts        -> 分类/关系/调用图分支配色
  src/i18n.tsx / theme.tsx
  src/pages/           -> Home / Browse / Detail / GraphPage / Cheatsheets / ImportExport / Settings / About
  src/components/CallGraph.tsx -> 交互式调用关系图
  src/components/FunctionNotes.tsx -> 函数说明列表
  e2e/                 -> Playwright 冒烟测试

packaging/             -> PyInstaller 桌面打包
scripts/               -> 兼容垫片（knowgraph.py / run_demo.py / run_web_demo.py）
tests/                 -> pytest 测试
```

## What Each Layer Does

### 1. Parsing Layer

相关文件：

- `knowgraph/parsing/man_parser.py`
- `knowgraph/parsing/tldr_parser.py`
- `knowgraph/parsing/custom_parser.py`

作用：

- 把 `man`、`tldr`、自定义文本转成统一结构
- 提取描述、参数、示例、来源等信息

### 2. Source Analysis Layer

相关文件：

- `knowgraph/analysis/c_source_analyzer.py`
- `knowgraph/analysis/call_graph.py`
- `knowgraph/analysis/relation_detector.py`

作用：

- 用 tree-sitter 解析 C / C++ 源码（`.c`、`.h`、`.cpp`、`.hpp` 等），抽取函数定义、调用者与被调用者
- 构建调用关系视图：BFS 树形层级、一级分支配色、跨模块调用边（`call_graph.py`，与前端 `callGraphData.ts` 对应）
- 选择入口函数（优先与命令同名的 `main`，其次优先函数名），沿调用关系做可达遍历
- 生成 `call_chain`、英文 `purpose` 与中文 `purpose_zh`
- 为关系推断和导入 / 导出提供函数数据

### 3. Relation Layer

相关文件：

- `knowgraph/analysis/relation_detector.py`
- `build/relations_rules.py`

作用：

- 生成相似、互补、替代、预定义关系
- 推断管线搭配与共享语义特征

### 4. Graph Construction Layer

相关文件：

- `knowgraph/application/document_builder.py`
- `knowgraph/infrastructure/graph_rows.py`

作用：

- 把命令、分类、家族、关系、调用链转成图节点与边
- 生成供 Kùzu / SQLite 图存储写入的行数据

### 5. Persistence Layer

相关文件：

- `knowgraph/infrastructure/snapshot_repository.py`
- `knowgraph/infrastructure/search_index.py`
- `knowgraph/infrastructure/sqlite_graph_store.py`
- `knowgraph/infrastructure/kuzu_graph_store.py`
- `knowgraph/infrastructure/neo4j_exporter.py`

作用：

- `knowledge.db` 保存已安装知识包与 FTS 索引，`local.db` 保存本机刷新产生的快照
- `graph.db` 保存图存储（Kùzu 或 SQLite CTE）
- Neo4j 只作为可选导出目标

### 6. Presentation Layer

相关文件：

- `knowgraph/interfaces/http_api.py`
- `knowgraph/application/source_export.py`
- `frontend/src/`（React 应用、`CallGraph.tsx` 与 `FunctionNotes.tsx`）

作用：

- 提供带会话 token 鉴权的 `/api` 接口与 SPA 托管
- 展示搜索、分类、命令详情、调用关系图、图谱探索、速查表、导入导出、设置与关于
- 导入导出页复用调用图组件预览分析结果，并由 `source_export.py` 生成 Markdown / TXT / Word / JSON
- 支持中英双语、浅色 / 深色主题和交互式缩放拖拽

## Data Storage

默认本地数据库：

- `data/knowledge.db`：已安装的知识包（`snapshots`、`snapshots_fts`、`meta`、`cheatsheets`）
- `data/local.db`：本机刷新写入的快照（`local_snapshots` 及 FTS 索引），叠加在知识包之上
- `data/graph.db`：图存储（Kùzu 或 SQLite CTE，由 `knowgraph graph rebuild` 重建）
- `data/knowgraph.db`：早期版本的 legacy SQLite，可用 `knowgraph db rebuild` 迁移

主要持久化内容：

- 命令快照：简介、中文描述、示例、参数、分类、家族、关系、源码分析结果
- 函数：入口函数、可达函数、调用链、中英函数说明
- 批量安装场景速查表
- 全文搜索索引（FTS5）与元信息（版本、内容哈希、来源许可）

## Neo4j

Neo4j 是可选项；不安装也可以完整使用 SQLite / Kùzu 和本地 Web UI。

知识包快照可以直接导出到 Neo4j（参数化 Cypher，标签与关系类型白名单）：

```bash
knowgraph configure-neo4j          # 生成 .env 中的 NEO4J_* 配置
knowgraph export neo4j --knowledge-db data/knowledge.db
```

连接信息取自 `.env` 的 `NEO4J_*` 变量，也可用 `--url` / `--username` / `--password` / `--database` 覆盖；旧的 `sync-neo4j` 命令仅用于遗留 SQLite 图文档。默认配置为：

```text
NEO4J_URL=http://127.0.0.1:7474
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=knowgraph2026
NEO4J_DATABASE=neo4j
```

本机没有 Neo4j 时可以手动安装，例如 macOS 用 `brew install neo4j`，Debian/Ubuntu 使用 Neo4j 官方 apt 仓库，Windows 用 Neo4j Desktop（创建并启动本地 DBMS，保证 `http://127.0.0.1:7474` 可访问）。

导出完成后在 Neo4j Browser 里连接 `neo4j://127.0.0.1:7687`（用户 `neo4j`，密码取 `.env` 中的 `NEO4J_PASSWORD`），可执行：

```cypher
MATCH (n)-[r]->(m) RETURN n, r, m LIMIT 100;
```

## Current Limitations

目前需要注意：

- 调用链是 tree-sitter 静态分析结果，不是运行时 trace；深度包每个命令最多收录约 40 个可达函数
- 跨模块调用的虚线走线是启发式分道（列间空隙、上下外侧通道和区间分道），复杂调用图里仍可能有交叉
- 管线搭配与命令关系目前是规则推断，不是完整语义推理
- Neo4j 是可选导出目标，不是唯一数据源
- 图谱探索页是 Cytoscape 视图，不是完整图数据库工作台
- 本机刷新依赖系统里的 `man` / `tldr` / `--help`；man 页 NAME 段与命令名不匹配时会忽略该 man 页

## Tests

运行 Python 测试：

```bash
pytest -q
```

如果当前环境没有激活虚拟环境，也可以使用：

```bash
.venv/bin/python -m pytest -q
```

前端检查：

```bash
cd frontend
npm run typecheck
npm run build
npm run e2e       # Playwright 冒烟测试，需要已安装知识包并构建前端
```
