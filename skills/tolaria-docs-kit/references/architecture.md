# 架构与两种模式

## 设计目标

把「知识管理（Tolaria）」「静态站点生成（Hugo + Hextra）」与「程序代码」放在同一个 Git 仓库里，同时保持各自边界清晰：

- 写作者只在 vault 里写 Markdown、wikilink 和 d2，不需要懂 Hugo 模板。
- 转换器只认固定约定（`README.md` + `docs/<块>/index.md` + `attachments/` + `diagrams/`；`types/` 供类型说明与标题徽标读取），不绑定具体业务目录；`meta/` 与 `docs/` 平级，只放内部 Meta 文档、不发布。
- 每个内容块都要有入口页 `docs/<块>/index.md`，`meta/` 的入口页是 `meta/index.md`；`docs/` 本身、`types/` 目录不需要 `index.md`，资源目录 `attachments/`、`diagrams/` 不写笔记。
- 每个被笔记使用的 `type` 都要在 `types/<kebab-case>.md` 有对应说明文档（`type: Type`、`_icon`、`_color`、正文说明用途与写法）；类型一览与颜色/图标登记在 `TOLARIA.md`。
- 站点目录 `.web/` 完全可重建，生成物不进 Git。

## 模式一：以文档为本体（`--mode docs`）

```text
<project>/
├── attachments/            # 图片、附件、d2 生成的 SVG、供下载的产物
├── diagrams/               # d2 源码（按内容块建子目录）
├── docs/                   # 可发布内容区：每个内容块必须有 index.md（docs/ 本身不需要）
│   └── getting-started/
│       └── index.md
├── meta/                   # 与 docs/ 平级：工程约定等内部 Meta 文档（type: Meta，不发布）
│   └── index.md            # meta/ 入口页，链接本目录下的 Meta 笔记
├── types/                  # 类型说明文档：每个 type 一份，含 _icon / _color；不需要 index.md（一览见 TOLARIA.md）
│   ├── guide.md            # Guide 类型说明
│   └── meta.md             # Meta 类型说明
├── views/                  # 可选：项目自定义视图（skill 不预置，按需创建）
├── .init_hugo_env/
│   └── install_hugo.py     # py-scaffold-kit 拼装的单文件脚本：安装 Hugo extended + Hextra + d2
├── .scripts/               # uv 项目：wiki_build / wiki_builders / build_diagrams / deploy_hugo / sync_build / sync_bundle / sync_ffs + assets/ 运行时资源
├── .web/                   # 默认渲染器 Hugo + Hextra 站点（其他渲染器可另设站点目录，如 .web-blume/）
├── justfile                # 统一命令入口
├── README.md               # 站点首页（Tolaria Guide）
├── AGENTS.md               # 文档库协作规范
├── TOLARIA.md              # Tolaria 通用约定
├── deploy.config.example.toml
├── sync.config.example.toml
├── .syncignore             # sync_build 额外排除规则（纯 .gitignore 语法）
├── .syncprotect            # sync_build 防覆盖保护规则（纯 .gitignore 语法，保护各机器独立配置）
├── .gitignore
└── <project>.code-workspace
```

适合软件选型库、团队知识库、产品手册等「文档本身就是产品」的仓库。

## 模式二：以代码为本体（`--mode code`）

```text
<project>/
├── app/                    # 程序本体（如 Python uv 项目，独立 pyproject.toml）
├── docs-vault/             # 整个文档是一个独立 Tolaria vault；每个内容块与 meta/ 都有 index.md
│   ├── attachments/        # 资源目录，不写笔记
│   ├── diagrams/           # d2 源码目录，不写笔记
│   ├── docs/               # 可发布内容区：每个内容块必须有 index.md（docs/ 本身不需要）
│   │   └── getting-started/
│   │       └── index.md
│   ├── meta/               # 与 docs/ 平级：内部 Meta 文档（type: Meta，不发布）
│   │   └── index.md
│   ├── types/              # 类型说明文档：每个 type 一份，含 _icon / _color；不需要 index.md（一览见 TOLARIA.md）
│   │   ├── guide.md
│   │   └── meta.md
│   ├── views/              # 可选：项目自定义视图（skill 不预置，按需创建）
│   ├── README.md           # 文档库首页（wikilink 以 docs-vault/ 为根）
│   ├── AGENTS.md           # 文档库写作与排序规范
│   └── TOLARIA.md          # Tolaria 通用约定（不进入 Hugo 构建）
├── .init_hugo_env/
│   └── install_hugo.py
├── .scripts/               # 含 wiki_build / build_diagrams / deploy_hugo / sync_build / sync_bundle / sync_ffs + assets/
├── .web/
├── justfile                # 统一 app-*、pre-docs、hugo-*、build、deploy、sync-build
├── README.md               # 项目级 README（介绍代码与仓库结构）
├── AGENTS.md               # 项目级 AGENTS（代码/文档分工与产物联动）
├── deploy.config.example.toml
├── sync.config.example.toml
├── .syncignore
├── .syncprotect
├── .gitignore
└── <project>.code-workspace
```

### 为什么 `TOLARIA.md` 放在 `docs-vault/` 内

- Hugo 转换器只发布 `README.md` 与 `docs/**/*.md`，所以 `docs-vault/TOLARIA.md` 和 `docs-vault/AGENTS.md` **都不会被发布**。
- 在 Tolaria 应用里直接把 `docs-vault/` 打开为 vault 时，`TOLARIA.md` 与 `AGENTS.md` 都在 vault 索引内，可以用 `[[TOLARIA]]` 互链，内置 AI agent 也能直接读到。
- 仓库根目录另有项目级 `AGENTS.md`，负责代码与文档的分工，避免项目工程规则污染文档库规范。

### 代码与文档如何「一体化」

一体化不是把代码塞进文档目录，而是统一命令入口 + 单向产物管道：

1. **统一入口**：根 `justfile` 提供 `app-build`、`app-test`、`app-dist`、`pre-docs`、`hugo-*`、`build`、`deploy`、`sync-build`。
2. **单向产物钩子 `pre-docs`**：`hugo-convert` 依赖 `pre-docs`（默认调用 `app-dist`）。当需要发布 `app/` 的构建产物（如 `.pyz`、`.zip`、校验和或自动生成的 CLI 参考）时，在 `app-dist` 中把产物写入 `docs-vault/attachments/app/`。
3. **文档只引用 vault 内附件**：笔记用 `[下载](attachments/app/<file>)` 引用；`wiki_build.py` 会把 `docs-vault/attachments/` 复制到 `.web/static/attachments/`。文档源不引用 `.web/` 或 `app/` 的临时目录。
4. **两种发布/构建路径**：`deploy`（`deploy_hugo.py`）在本地构建静态站并原子替换远端产物目录；`sync-build`（`sync_build.py`）把未被 `.gitignore` 排除的源码同步到服务器持久工作区，由服务器自己运行 `uv` / `just` 构建，或用 `--mode archive` 生成与 FreeFileSync 14 兼容的同步包（含 `.ffs_gui` / `.ffs_batch` / 启动器 / 内嵌资源的单文件 `sync_build.pyz`，由目标端的 FreeFileSync 完成合并，或 `sync_build.pyz --mode apply` 等价落盘），各机器独立配置通过纯 gitignore 语法的 `.syncignore`（额外排除）与 `.syncprotect`（防覆盖保护）管理。

## 单 vault 两层文档模型：发布区与 Meta 元文档区

同一个 Tolaria vault 里有两类文档，由类型与构建器边界分开，而不是再建第二套 docs 系统：

| 区域 | 文件 | 类型 | 是否发布 | 写什么 |
| --- | --- | --- | --- | --- |
| 发布区 | `README.md`、`docs/**` 中 `type` 不是 `Meta` 的笔记 | 由项目自定义；每个 `type` 在 `types/` 有说明文档（含 `_icon` / `_color`） | 是 | 面向读者的内容；不写仓库内部命令、justfile 配方、脚本布局或内部文档路径 |
| Meta 元文档区 | 根目录 `AGENTS.md`、`TOLARIA.md`、可选的 `build-and-dist.md`，以及 `meta/` 目录（与 `docs/` 平级，入口页 `meta/index.md`）等 `type: Meta` 笔记 | `Meta`（本 skill 保留类型） | 否 | 构建/脚本/协作约定、命令速查、部署与模板说明 |

规则：

- **`Meta` 是保留类型**：`wiki_build.py` 只从 `README.md` 与 `docs/<内容块>/` 读取发布笔记，`meta/` 下的文档不会进入站点；即使 `type: Meta` 的笔记放在 `docs/<内容块>/` 里也会被跳过，`--strict` 也不把它当作必须链接的子页。其余 `type` 由项目自行定义。
- **目录入口页齐全**：每个内容块都要有 `docs/<块>/index.md`，`meta/` 及其子目录要有 `index.md`（入口页 `meta/index.md`）；`docs/` 本身与 `types/` 目录不需要 `index.md`，资源目录 `attachments/`、`diagrams/` 不写笔记。
- **meta 与 docs 平级**：`meta/` 直接放在 vault 根目录（`docs-vault/meta/` 或 `docs` 模式的仓库根 `meta/`），不要嵌套成 `docs/meta/`。
- **不要套娃**：工程约定文档统一放 `meta/`（或根目录），本身就是同一个 vault 的 Meta 笔记（`type: Meta` + `_width: wide`）；复用 Tolaria 的搜索与视图，不要在 `.scripts/` 等子目录再建 `types/`、`views/`、`index` 或独立构建。
- **类型文档齐全**：脚手架在 `types/` 为每个默认类型（`Guide`、`Meta`）生成说明文档并给出 `_icon` / `_color`；`types/` 不设 `index.md`，类型一览、颜色与图标统一维护在 `TOLARIA.md` 的「类型（Types）」一节。新增 `type` 时必须同步新增 `types/<kebab-case>.md` 并更新 `TOLARIA.md` 类型表。`views/` 仍不预置，项目需要时自行在 `views/*.yml` 建视图；`types/` 与 `views/` 不存在时构建器自动忽略。
- **物理位置服从职责**：仓库级规范放根目录；工程约定文档放 `meta/`，由 `meta/index.md` 与根目录的 `AGENTS.md` / `build-and-dist.md` 提供入口。
- **放不下就换模式**：如果项目工程文档很多、混在内容 vault 里影响浏览，应改用 `code` 模式把 `docs-vault/` 独立出来，而不是在 `.scripts/` 里再搭一套文档体系。
- **发布区不泄露内部细节**：`docs/` 里的工具页只写公开工具本身的用法与选型；本仓库的 justfile、目录结构、构建命令等放 Meta 文档（如 `build-and-dist.md`、`meta/*.md`），不写进发布正文。

## 渲染器扩展

`wiki_builders.py` 把「渲染器无关核心」（vault 解析、wikilink 转换、附件复制、多策略侧边栏排序）与「渲染器层」分开：每个渲染器是一个 `Builder` 子类，通过 `@register_builder` 写入 `wiki_builders.BUILDERS`，`wiki_build.py --target <name>` 自动可选；默认注册的是 Hugo + Hextra。不同渲染器通过 `--site-dir` 使用独立站点目录（例如 Hugo 用 `.web/`，Blume 用 `.web-blume/`），互不干扰。

新增渲染器的完整契约、Blume 的 `BlumeBuilder` 实现与接入步骤见 [references/renderers.md](renderers.md)。核心原则是：只在子类里处理渲染器差异（目录布局、入口页文件名、日期键、摘要/首屏引用块、侧边栏元数据格式），不改共享层。

## 三个根目录的解耦

| 概念 | 默认值 | 作用 | 覆盖参数 |
| --- | --- | --- | --- |
| `repo_root` | `.scripts/` 的上级目录 | 定位 `.web/`、`deploy.config.toml` | `--repo-root` |
| `vault_root` | 若 `<repo_root>/docs-vault/` 存在则用它，否则用 `repo_root` | 读取 `README.md`、`docs/`、`meta/`、`types/`、`attachments/`、`diagrams/`（`docs/` 与 `meta/` 平级；`views/` 可选） | `--root` |
| `site_dir` | `.web` | Hugo 站点目录（相对 `repo_root`） | `--site-dir` |

因此同一套 `.scripts/` 无需修改即可同时服务两种模式；`justfile` 中也无需写平台相关的路径判断。

## 项目内部目录

项目内部目录用来放缓存、临时构建戳、本地脚手架源、取证缓存等可丢弃内容，默认 `.cache/`，也可以按项目约定改成任意目录（例如 `cache/`、`.state/`、`var/state/`；工具侧可通过 `PROJECT_INTERNAL_DIR` 或项目自身配置读取）。skill 模板的 `.gitignore` 默认忽略 `/.cache/`，改名时同步调整。内部目录不要放进发布区 `docs/`。

## `.web/` 站点骨架说明

`init_project.py` 会把以下骨架复制到 `.web/`：

- `hugo.yaml`：中文 FlexSearch、`llms.txt` 与每页 Markdown 输出、亮暗主题、DeepSeek / 通义千问上下文菜单（`{markdown_url}` 由 `head-end.html` 在浏览器端补全为绝对 URL）。
- `layouts/docs/single.html` 与 `list.html`：覆盖 Hextra 的 docs 布局，在 H1 前渲染 `custom/note-type-icon.html`。
- `layouts/_partials/custom/note-type-icon.html`：读取转换器从 `types/*.md` 写入的 `params.noteIcon` / `params.noteColor`，仅当 `assets/icons/note-types/<icon>.svg` 存在时渲染图标；skill 不预置 SVG，项目按类型文档给出的 `_icon` 名称放入对应文件。
- `assets/css/custom.css`：宽屏 94% 宽度、站内链接橘黄色、类型徽标配色。

升级 Hextra 版本后，应对照新版主题 diff `layouts/docs/single.html` 与 `list.html`，确认 partial 名称和 CSS 类名没有变化。
