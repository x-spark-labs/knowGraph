# knowGraph

`knowGraph` 是一个面向 Linux 命令的知识图谱示例项目。

它目前支持：

- 解析 `man` / `tldr` / 自定义文本
- 读取 Linux 命令 `C` 源码
- 提取一级函数、二级函数和静态调用链
- 生成命令关系与三元组
- 持久化到 `SQLite`
- 通过本地 Web UI 展示图谱
- 支持中文简体 / English 切换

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

如果没有 `.venv`，`run/run.sh` 会按顺序尝试：

1. `PYTHON_BIN`
2. `.venv/bin/python`
3. `python3`
4. `python`

如果数据库文件不存在，不需要手动创建；首次分析时会自动生成 `data/knowgraph.db`。

### 2. One Command Run

最简单的方式是执行统一脚本：

```bash
bash run/run.sh
```

默认会：

1. 自动补齐本机 Neo4j 连接配置 `.env`
2. 检测 `NEO4J_URL` 是否可访问
3. 如果本机没有 Neo4j，则按当前系统尝试安装并启动本机服务
4. 分析示例源码 `samples/grep.c`
5. 优先读取当前系统里的 `grep` man/tldr/help/whatis 数据
6. 写入 `data/knowgraph.db`
7. 如果 Neo4j 可访问，自动同步 SQLite 中的图谱数据到 Neo4j
8. 启动本地 Web UI
9. 输出访问地址 `http://127.0.0.1:8000`

如果你想换一个源码文件：

```bash
bash run/run.sh /path/to/your-command.c
```

如果你本机不是用 `.venv/bin/python`，可以这样指定解释器：

```bash
PYTHON_BIN=python3 bash run/run.sh
```

如果你只想使用 SQLite 和页面，不希望脚本自动安装或启动 Neo4j：

```bash
AUTO_INSTALL_NEO4J=0 bash run/run.sh
```

如果你不希望脚本自动同步 Neo4j：

```bash
AUTO_SYNC_NEO4J=0 bash run/run.sh
```

搜索栏支持即查即分析：输入本机命令名后，系统会实时读取当前设备上的 `man`、`tldr`、`--help`、`whatis` 数据并生成图谱；如果你有本地命令源码，可以通过 `KNOWGRAPH_SOURCE_DIR` 指向源码目录：

```bash
KNOWGRAPH_SOURCE_DIR=/path/to/command/source bash run/run.sh
```

源码查找规则：

```text
$KNOWGRAPH_SOURCE_DIR/<command>.c
$KNOWGRAPH_SOURCE_DIR/<command>/<command>.c
samples/<command>.c
```

### 3. Analyze One Command

先分析一个示例命令并保存结果：

```bash
.venv/bin/python scripts/knowgraph.py analyze \
  samples/grep.c \
  --man-file scripts/demo_man_grep.txt \
  --related find sed awk
```

这条命令会：

1. 读取 `grep.c`
2. 解析命令说明
3. 提取函数、调用链、关系、三元组
4. 保存到 `data/knowgraph.db`
5. 在终端打印结构化 JSON

### 4. Run Web UI

```bash
.venv/bin/python scripts/knowgraph.py web
```

然后打开：

```text
http://127.0.0.1:8000
```

### 5. Check Current Status

```bash
.venv/bin/python scripts/knowgraph.py status
```

你会看到：

- 当前 SQLite 路径
- 已保存命令列表
- Neo4j 配置状态

## CLI Commands

统一入口脚本是 `scripts/knowgraph.py`。

常用命令：

```bash
.venv/bin/python scripts/knowgraph.py analyze <source.c> [--man-file FILE] [--tldr-file FILE]
```

```bash
.venv/bin/python scripts/knowgraph.py ingest-command grep
```

```bash
.venv/bin/python scripts/knowgraph.py web [--db-path data/knowgraph.db] [--host 127.0.0.1] [--port 8000]
```

```bash
.venv/bin/python scripts/knowgraph.py status [--db-path data/knowgraph.db]
```

```bash
.venv/bin/python scripts/knowgraph.py configure-neo4j
```

```bash
.venv/bin/python scripts/knowgraph.py sync-neo4j --all
```

另外也保留了两个兼容脚本：

- `scripts/run_demo.py`
- `scripts/run_web_demo.py`

但更推荐使用统一入口 `scripts/knowgraph.py` 或 `run/run.sh`。

### Local API and Search

```bash
knowgraph serve            # FastAPI on http://127.0.0.1:8000, prints the session token
knowgraph search "list directory"
knowgraph show grep
knowgraph graph rebuild
```

All `/api/*` routes require the session token (`X-KnowGraph-Token` header or `Authorization: Bearer`); mutating routes are POST-only (for example `/api/refresh/{name}`). OpenAPI docs are available at `/docs` when the service runs. Cheat sheet content ships with the knowledge pack and is served from `/api/cheatsheets`.

### Frontend

前端是独立工程（Vite + React + TypeScript）：

```bash
cd frontend
npm install
npm run dev      # dev server with /api proxy to 127.0.0.1:8000
npm run build    # typecheck + production build, served by knowgraph serve
npm run e2e      # Playwright smoke tests (requires an installed knowledge pack)
```

### Graph Engines

Desktop builds use the embedded Kùzu graph engine; Android and environments without Kùzu fall back to the portable SQLite CTE store.

```bash
pip install -e ".[kuzu]"          # optional embedded graph engine
knowgraph graph rebuild           # rebuild graph.db with the selected engine
knowgraph serve --graph-engine kuzu
```

Engine choice defaults to `auto` (Kùzu when installed), can be pinned with `--graph-engine sqlite|kuzu` or `KNOWGRAPH_GRAPH_ENGINE`; the active engine is reported by `/api/meta` and the Settings page.

### Knowledge Pack

离线知识包由 `build/` 下的流水线生成（构建需要本地 tldr-pages 克隆）：

```bash
python -m build.fetch_corpus --tldr-dir /path/to/tldr-pages
python -m build.build_pack
knowgraph pack install dist/knowledge-pack-2026.12.1
```

`pack update` 用于升级已安装的知识包。场景速查表内容位于 `build/cheatsheets/*.yaml`（8 张场景页），随知识包一起发布。

### Source Deep Pack

可选的源码深度包把 tree-sitter 解析结果（函数与调用链）合并进已安装的快照。语料可以来自固定清单的 GNU 源码包（清华镜像，33 个命令），也可以手工放置到 `build/sources/<command>/`：

```bash
python -m build.fetch_sources          # grep/sed/findutils/diffutils/gawk/coreutils
python -m build.build_deep_pack
knowgraph deep install dist/deep-pack-2026.12.1
```

装包后命令详情页会出现"源码结构"区块；支持 .c 与 .h 混合的跨文件分析。

### Desktop Binary

```bash
cd frontend && npm run build && cd ..
pip install pyinstaller
python packaging/build_binary.py       # dist/installer/knowgraph/
```

独立二进制的构建配置在 `packaging/`，三平台产物由 `.github/workflows/build-installers.yml` 在 GitHub Actions 中生成；macOS 实测包体约 46MB，内嵌前端与 Kùzu 图引擎。

## Architecture

### High-Level Flow

```text
Linux Command Source (.c)
        |
        v
  C Source Analyzer
        |
        +----> Primary / Secondary Functions
        +----> Static Call Chain
        +----> Purpose Hints
        |
        v
Command Parsers (man / tldr / custom)
        |
        v
Unified Domain Models
        |
        v
Relation Detector + Triple Builder
        |
        +----> SQLite Persistence
        +----> Optional Neo4j Sync
        |
        v
Local Web UI (Graph View)
```

### Module Layout

```text
knowgraph/
  config.py            -> env loading and shared settings
  domain/models.py     -> shared domain models
  application/         -> orchestration service and graph document building
  parsing/             -> parse man / tldr / custom files
  analysis/            -> source analysis, function extraction, relation detection
  infrastructure/      -> SQLite / Neo4j / live collector / translator
  interfaces/          -> CLI and local HTTP API

scripts/
  knowgraph.py         -> compatibility shim for the unified CLI
  common.py            -> compatibility shim for config
  run_demo.py          -> analyze-and-print legacy entry
  run_web_demo.py      -> local web demo entry

web/
  index.html           -> graph UI, bilingual display, zoom, pan, node detail
```

## What Each Layer Does

### 1. Parsing Layer

相关文件：

- `knowgraph/parsing/man_parser.py`
- `knowgraph/parsing/tldr_parser.py`
- `knowgraph/parsing/custom_parser.py`

作用：

- 把外部文本说明转成统一 `Command`
- 提取描述、参数、示例、来源等信息

### 2. Source Analysis Layer

相关文件：

- `knowgraph/analysis/c_source_analyzer.py`
- `knowgraph/analysis/function_extractor.py`

作用：

- 从 `C` 源码中抽取一级函数和二级函数
- 构建静态调用链
- 识别源码中的函数使用特征

### 3. Relation Layer

相关文件：

- `knowgraph/analysis/relation_detector.py`

作用：

- 生成相似命令
- 生成互补命令
- 推断管道候选关系
- 推断共享语义和共享函数特征

### 4. Graph Construction Layer

相关文件：

- `knowgraph/application/document_builder.py`

作用：

- 把命令、函数、关系转成三元组
- 形成 `GraphDocument`

### 5. Persistence Layer

相关文件：

- `knowgraph/infrastructure/sqlite_repository.py`
- `knowgraph/infrastructure/neo4j_repository.py`

作用：

- SQLite 负责本地持久化、历史复用、页面读取
- Neo4j 负责可选的图数据库同步

### 6. Presentation Layer

相关文件：

- `scripts/run_web_demo.py`
- `web/index.html`

作用：

- 提供本地 HTTP 接口
- 展示命令节点、分类节点、函数节点、关系边
- 支持缩放、拖拽、点击节点查看详情
- 支持中英双语说明

## Data Storage

默认本地数据库：

```text
data/knowgraph.db
```

当前主要持久化内容包括：

- `commands`
- `command_examples`
- `command_parameters`
- `function_calls`
- `command_relations`
- `triples`
- `source_analysis`
- `source_functions`

## Neo4j

Neo4j 是可选项；不安装也可以完整使用 SQLite 和本地 Web UI。

知识包快照可以直接导出到 Neo4j（参数化 Cypher，标签与关系类型白名单）：

```bash
knowgraph export neo4j --knowledge-db data/knowledge.db
```

连接信息取自 `.env` 的 `NEO4J_*` 变量，也可用 `--url/--username/--password/--database` 覆盖。旧的 `sync-neo4j` 命令仅用于遗留 SQLite 图文档。

`run/run.sh` 会优先检测本机 Neo4j。如果 `http://127.0.0.1:7474` 不可访问，脚本会按当前系统尝试安装并启动 Neo4j：

macOS:

```bash
brew install neo4j
brew services start neo4j
```

Debian/Ubuntu Linux:

```bash
sudo apt-get update
sudo apt-get install -y wget gnupg ca-certificates
sudo mkdir -p /etc/apt/keyrings
wget -O - https://debian.neo4j.com/neotechnology.gpg.key | sudo gpg --dearmor --yes -o /etc/apt/keyrings/neotechnology.gpg
echo "deb [signed-by=/etc/apt/keyrings/neotechnology.gpg] https://debian.neo4j.com stable latest" | sudo tee /etc/apt/sources.list.d/neo4j.list
sudo apt-get update
sudo apt-get install -y neo4j
sudo systemctl start neo4j
```

Red Hat/Fedora/Arch Linux:

```bash
sudo dnf install -y neo4j
# or
sudo yum install -y neo4j
# or
sudo pacman -S --noconfirm neo4j
```

Windows Git Bash/MSYS:

```bash
winget install --id Neo4j.Neo4jDesktop -e --source winget
```

Windows 上 Neo4j Desktop 安装后，需要在 Neo4j Desktop 中创建并启动本地 DBMS，确保 `http://127.0.0.1:7474` 可访问。

项目通过 Neo4j HTTP 地址访问它，默认地址是：

```text
http://127.0.0.1:7474
```

然后生成本机连接配置：

```bash
.venv/bin/python scripts/knowgraph.py configure-neo4j
```

这会补齐 `.env`。默认连接信息是：

```bash
PYTHONPATH=.
NEO4J_URL=http://127.0.0.1:7474
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=knowgraph2026
NEO4J_DATABASE=neo4j
```

然后运行：

```bash
.venv/bin/python scripts/knowgraph.py web
```

页面里点击 `同步并打开 Neo4j / Sync and Open Neo4j`，会先把当前命令图谱同步到 Neo4j，再跳转到 `.env` 中配置的 `NEO4J_URL`。

Neo4j Browser 的登录态由 Neo4j 和浏览器保存，knowGraph 不会在页面中自动填入数据库密码。第一次连接时使用：

```text
Protocol: neo4j://
Connection URL: 127.0.0.1:7687
Database user: neo4j
Password: .env 中的 NEO4J_PASSWORD，默认 knowgraph2026
```

后续点击按钮会复用同一个 Neo4j 浏览器标签页，避免每次打开新页面。如果浏览器或 Neo4j 清除了登录态，需要重新登录一次。

进入 Neo4j Browser 后，可以运行：

```cypher
MATCH (n)-[r]->(m) RETURN n, r, m LIMIT 100;
```

如果你使用 Neo4j Desktop 或手动安装的 Neo4j Server，只要把 `.env` 中的 `NEO4J_URL`、用户名和密码改成实际值即可。

同步数据仍可通过 CLI 执行：

```bash
.venv/bin/python scripts/knowgraph.py sync-neo4j --all
```

## Current Limitations

目前需要注意：

- 调用链是静态分析结果，不是运行时 trace
- 动态命令组合关系目前是规则推断，不是完整语义推理
- Neo4j 目前是可选同步目标，不是唯一数据源
- 页面交互已支持拖拽、缩放和节点详情，但还不是完整图数据库工作台

## Tests

运行测试：

```bash
pytest -q
```

如果当前环境没有激活虚拟环境，也可以使用：

```bash
.venv/bin/python -m pytest -q
```
