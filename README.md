# knowGraph

knowGraph 是一个离线的 Linux 命令知识应用：把 GNU 命令的说明、用法、真实示例、场景速查、源码函数与调用关系放在同一个本地网页里，支持按命令名或按功能搜索、查看可复制的真实命令、浏览交互式调用关系图，还可以导入自己的 C / C++ 源码做分析并导出文档。


## 快速部署

### 1. 准备环境

需要 Python 3.10+ 与 Node.js（npm）。

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev,source]"

cd frontend
npm install
npm run build
cd ..
```

`source` 额外安装了 tree-sitter 的 C / C++ 语法，用于源码分析和导入源码功能。

### 2. 准备数据

`data/` 下的数据库不进版本库，首次使用需要安装知识包；`dist/` 下已有对应包时直接执行：

```bash
.venv/bin/knowgraph pack install dist/knowledge-pack-2026.12.2
.venv/bin/knowgraph deep install dist/deep-pack-2026.12.2
.venv/bin/knowgraph graph rebuild
```

知识包提供 111 个命令的说明、用法、示例、速查表与中文描述；深度包提供 33 个 GNU 命令的源码函数与调用链。如果 `dist/` 下没有包，可以先在仓库根目录构建：

```bash
python -m build.fetch_corpus --tldr-dir /path/to/tldr-pages
python -m build.build_pack
python -m build.fetch_sources
python -m build.build_deep_pack
```

### 3. 启动服务

```bash
.venv/bin/knowgraph serve
```

打开 `http://127.0.0.1:8000` 即可使用。终端会打印 `Session token`，托管页面会自动注入 token，不需要手动填写。

常用参数：

- `--port 8787`：更换端口
- `--token verify`：固定 token，方便开发或脚本调用
- `--graph-engine sqlite` 或 `--graph-engine kuzu`：切换图存储引擎（默认自动选择）
- `--knowledge-db`、`--local-db`、`--graph-db`：指定数据库路径
- `--web-root frontend/dist`：指定前端构建目录

前端开发模式：

```bash
cd frontend
npm run dev     # /api 代理到 127.0.0.1:8000，需要同时运行 knowgraph serve
```

开发服务器不会自动注入 token，需要把 serve 启动时打印的 token 填到页面「设置」里。

## 快速上手

### 标题栏

- **首页**：搜索与入口页。
- **分类**：按分类浏览命令。
- **图谱**：命令关系与函数调用关系的图谱探索。
- **速查表**：按任务组织的场景命令组合。
- **更多**：收纳「导入 / 导出」「设置」「关于」；支持点击外部或 Esc 收起、方向键移动，路由跳转后自动收起。
- 右侧语言按钮（中文 / EN）与主题按钮（浅色 / 深色）独立放置，不放进下拉。

### 每个页面

#### 首页

![首页](assets/homepage.png)

- Hero 搜索框支持三种方式：**搜索**（综合检索）、**按功能**（按简介描述和示例找命令）、**按命令**（只匹配命令名）；按 `/` 可快速聚焦搜索框。
- 分类入口：10 个分类卡片，显示命令数量与代表命令。
- 场景速查：常用场景卡片，命令带语法着色，可直接复制。

#### 分类

![分类](assets/browse.png)

- 分类列表页展示全部分类。
- 分类详情页显示该分类下的命令卡片，顶部可按命令名过滤。

#### 命令详情

- 顶部展示命令名、分类、实现族和简介。
- **速查**：显示用法 SYNOPSIS（命令名浅蓝、选项 / 模式黄色、文件参数灰白、括号灰色）和 3 条示例。
- **完整参考**：显示全部示例、命令参数、官方文档链接、源码结构、调用关系图和函数说明。
- 每条示例包含三段：**原型**（原始命令模板）、**作用**（该条示例的说明，随中英文切换）、**参照**（把占位符替换为具体文件名后的真实命令，可直接复制）。
- 调用关系图：
  - 单击节点：高亮它的调用方、当前节点和被调用方（包括跨分支调用）。
  - 双击节点：折叠 / 展开该节点的子级。
  - 工具栏：放大、缩小、居中、全部展开、折叠分支、放大视图（Esc 退出）；支持拖拽平移与 Ctrl/⌘+滚轮缩放。
- 函数说明：按 a-z 排列，支持过滤与展开 / 收起。
- 右侧栏：相似 / 管线 / 替代关系、管线推荐、本机信息刷新；按 Esc 返回首页。

#### 图谱探索

![图谱探索](assets/graph.png)

- 三栏布局：左侧筛选（模式、起点、目标、深度、关系类型），中间画布，右侧选中节点信息与图谱说明。
- 模式支持：邻域浏览、路径发现、聚类总览（按分类或实现族）。
- 关系类型：相似、管线搭配、替代实现、所属分类、实现；其中「实现」会把命令连接到源码深度包中的入口函数，并展开函数之间的调用边。
- 当前聚焦节点为红色，邻居按关系类型着色（相似蓝、管线橙金、替代绿、所属分类粉、次级 / 函数青蓝），弱化节点半透明。
- 单击节点：右侧显示节点简介与实际用法 SYNOPSIS；双击节点：打开对应详情页（函数节点打开所属命令详情，分类节点打开分类页）。
- 图例分节点颜色与关系连线两行，图谱说明解释节点形状（圆形 = 命令、小圆角矩形 = 函数、大圆角矩形 = 分类、菱形 = 实现族）、箭头方向（源 → 目标）以及相似度口径：相似关系按两条命令 tldr 简介关键词的 Jaccard 重合度计算（阈值 0.12，每个命令最多 5 条），表示语义相近而非用法相同。

#### 速查表

- 8 张场景卡片，按任务列出可直接复制的命令与简短说明。
- 长命令在命令框内横向滚动，复制按钮固定在右侧，不遮挡命令。

#### 导入 / 导出

![导入 / 导出](assets/import-export.png)

- 导入源码：点击或拖拽 `.c`、`.h`、`.cpp`、`.cc`、`.cxx`、`.hpp`、`.hh` 等文件，可一次多选或多次添加；已选文件会累计到列表中，重复文件自动跳过，并支持逐个移除；命令名自动识别（优先取包含 `main` 函数的源文件名），无需手动填写；也可以从下拉框载入已安装的深度包命令。
- 分析后即时预览调用关系图与函数说明（选中、高亮行为与详情页一致）。
- 导出支持 Markdown（含 Mermaid 调用图）、TXT、Word（docx，内嵌调用图图片）和 JSON，可自定义文件名（扩展名随格式自动调整）并选择说明语言。

#### 设置 / 关于

- **设置**：语言、主题、API 令牌（密码框 + 显示 / 隐藏切换）、知识包版本与图引擎信息。
- **关于**：版本、知识包、图引擎信息卡，数据来源链接、许可说明和常用页面入口。

## 进阶

- 调用图与图谱默认使用内嵌 Kùzu 图引擎，不可用时回退到 SQLite；可用 `knowgraph graph rebuild` 重建 `data/graph.db`。
- 需要导出到 Neo4j 时：

```bash
knowgraph configure-neo4j
knowgraph export neo4j --knowledge-db data/knowledge.db
```

- 示例在构建时会把 tldr 的 `{{占位符}}` 替换为真实文件名和参数；用法 SYNOPSIS 来自 `build/usage.yaml`（可用 `python -m build.generate_usage` 从缓存的 GNU man 页面重新生成），没有中文 tldr 页的示例说明由 `build/example_descriptions_zh.yaml` 补全。
- 桌面二进制：

```bash
cd frontend && npm run build && cd ..
pip install pyinstaller
python packaging/build_binary.py
```

## 测试

```bash
.venv/bin/pytest -q

cd frontend
npm run typecheck
npm run build
npm run e2e     # Playwright，需要已安装知识包并构建前端
```
