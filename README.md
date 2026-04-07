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

项目优先使用仓库内的 Python 虚拟环境：

```bash
.venv/bin/python --version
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

1. 分析示例源码 `samples/grep.c`
2. 读取 `scripts/demo_man_grep.txt`
3. 写入 `data/knowgraph.db`
4. 启动本地 Web UI
5. 输出访问地址 `http://127.0.0.1:8000`

如果你想换一个源码文件：

```bash
bash run/run.sh /path/to/your-command.c
```

如果你本机不是用 `.venv/bin/python`，可以这样指定解释器：

```bash
PYTHON_BIN=python3 bash run/run.sh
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
.venv/bin/python scripts/knowgraph.py web [--db-path data/knowgraph.db] [--host 127.0.0.1] [--port 8000]
```

```bash
.venv/bin/python scripts/knowgraph.py status [--db-path data/knowgraph.db]
```

另外也保留了两个兼容脚本：

- `scripts/run_demo.py`
- `scripts/run_web_demo.py`

但更推荐使用统一入口 `scripts/knowgraph.py` 或 `run/run.sh`。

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
scripts/
  knowgraph.py         -> unified CLI entry
  common.py            -> env loading and shared bootstrap
  run_demo.py          -> analyze-and-print legacy entry
  run_web_demo.py      -> local HTTP server

core/command_engine/
  parser/              -> parse man / tldr / custom files
  analyzer/            -> source analysis, function extraction, relation detection
  models.py            -> shared domain models
  services.py          -> main orchestration service

core/knowledge_graph/
  builder/             -> graph document and triple building
  query/               -> cypher/query helpers

infrastructure/
  sqlite_repository.py -> persistent local storage
  neo4j_repository.py  -> optional Neo4j sync/query
  mysql_repository.py  -> reserved SQL export adapter

web/
  index.html           -> graph UI, bilingual display, zoom, pan, node detail
```

## What Each Layer Does

### 1. Parsing Layer

相关文件：

- `core/command_engine/parser/man_parser.py`
- `core/command_engine/parser/tldr_parser.py`
- `core/command_engine/parser/custom_parser.py`

作用：

- 把外部文本说明转成统一 `Command`
- 提取描述、参数、示例、来源等信息

### 2. Source Analysis Layer

相关文件：

- `core/command_engine/analyzer/c_source_analyzer.py`
- `core/command_engine/analyzer/function_extractor.py`

作用：

- 从 `C` 源码中抽取一级函数和二级函数
- 构建静态调用链
- 识别源码中的函数使用特征

### 3. Relation Layer

相关文件：

- `core/command_engine/analyzer/relation_detector.py`

作用：

- 生成相似命令
- 生成互补命令
- 推断管道候选关系
- 推断共享语义和共享函数特征

### 4. Graph Construction Layer

相关文件：

- `core/knowledge_graph/builder/batch_loader.py`
- `core/knowledge_graph/builder/incremental.py`

作用：

- 把命令、函数、关系转成三元组
- 形成 `GraphDocument`

### 5. Persistence Layer

相关文件：

- `infrastructure/sqlite_repository.py`
- `infrastructure/neo4j_repository.py`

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

如果你想启用 Neo4j，把这些内容写入 `.env`：

```bash
PYTHONPATH=.
NEO4J_URL=http://127.0.0.1:7474
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your-password
NEO4J_DATABASE=neo4j
```

然后运行：

```bash
.venv/bin/python scripts/knowgraph.py web
```

页面里点击 `同步到 Neo4j / Sync to Neo4j`，即可把当前命令图谱推送到 Neo4j。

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
