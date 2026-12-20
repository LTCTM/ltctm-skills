# Agent Skills

本仓库包含三个可独立安装、可组合使用的 agent skill：`py-scaffold-kit`、`web-evidence-cache`、`tolaria-docs-kit`。

三个 skill 各自是完整的 uv 项目，自带 `SKILL.md`、中文 `references/` 文档、脚本或 Python 包、测试与 `pyproject.toml`；不依赖任何宿主项目的目录、脚本或配置。可以只取其中一个使用，也可以把整个仓库作为技能集合一起携带。

## 包含的 skill

| Skill | 版本 | 解决什么问题 | 典型触发 |
| --- | --- | --- | --- |
| [`py-scaffold-kit`](py-scaffold-kit/SKILL.md) | `2026.12.20.2` | 用受管代码块（`.pyfrag`）与 JSON 配方拼装可读、自包含、import 统一的单文件 Python 脚本；内置平台/下载/校验/版本缓存/安装判定等通用积木，以及增量构建与 vendoring 工具。 | 写安装器、下载器、引导脚本或单文件 CLI；需要机器段只流转符号 code/JSON、人类段在输出末端渲染中文提示。 |
| [`web-evidence-cache`](web-evidence-cache/SKILL.md) | `2026.12.20.2` | 本地网页证据索引：Markdown 记录导入导出、SQLite 查询与统计、host 健康记录、GitHub/npm/PyPI 现取事实，适合给结论保留可复核的 URL 与观察日期。 | 收集/核对软件版本、许可证、仓库指标等事实；需要避免重复抓取、标记过期证据或记录第三方来源。 |
| [`tolaria-docs-kit`](tolaria-docs-kit/SKILL.md) | `2026.12.20.10` | 搭建并维护「Tolaria vault + 静态站」文档工程：初始化 `docs`/`code` 两种项目骨架，把 wikilink/frontmatter 转成 Hugo + Hextra（可扩展其他 `Builder` 渲染器），编译 d2 流程图并做一致性校验，SSH 原子部署静态产物，或同步未忽略源码到服务器远端构建 / 生成 FreeFileSync 14 兼容同步包（默认 `tar.gz`；本地 `sync_build.py` + `sync_ffs.py` 用 lxml 生成 `.ffs_gui`/`.ffs_batch`；`sync_bundle.py` 用 pathspec 解析 `.gitignore`，与 pathspec 和 assets 一起打包为自包含 `sync_build.pyz`；`.syncignore`/`.syncprotect` 保护各机配置）。 | 新建文档库/Wiki、给代码仓库增加 `docs-vault/`、调整侧边栏排序、扩展 Blume 等渲染器、部署静态站、源码同步远端构建或打包给 FreeFileSync 合并。 |

版本号以各 skill 目录下 `pyproject.toml` 的 `[project].version` 为准。版本采用 `YYYY.MM.DD.N` 日期稿次格式（例如 `2026.12.20.1`）：`YYYY.MM.DD` 是修改日期，`N` 是当天第 N 稿，从 `1` 开始；当天每修改一次递增 `N`，次日重新从 `1` 开始。只使用数字与点，保证符合 PEP 440 且按日期与稿次单调递增（`uv` / `pip` 可直接比较）。

三个 skill 之间的关系：

- `py-scaffold-kit` 是基础能力库，其他 skill 可以独立使用它，也可以只复制它的文档与积木约定。
- `tolaria-docs-kit` 的 `scripts/build_installer.py` 可选地调用同级目录 `../py-scaffold-kit` 重新拼装单文件安装器（也可用 `--scaffold-kit` / `PY_SCAFFOLD_KIT` 指定路径）；其余功能不依赖另外两个 skill。
- `web-evidence-cache` 不依赖另外两个 skill。
- 三者共用统一的机器调用契约与部分机器级全局路径（见下文）。

## 快速使用

按 agent 的 skill 安装方式复制或链接需要的 skill 目录即可（例如放到 `~/.agents/skills/` 或项目约定的 skill 目录），也可以在仓库内直接用 uv 运行与测试：

```bash
# 每个 skill 都是独立的 uv 项目；进入对应目录运行
cd py-scaffold-kit && uv run --locked pytest
cd web-evidence-cache && uv run --locked pytest
cd tolaria-docs-kit && uv run --locked pytest

# 在仓库根目录运行 skill 的入口脚本或包
uv run --project py-scaffold-kit python py-scaffold-kit/scripts/assemble.py --recipe path/to/recipe.json
uv run --project web-evidence-cache python -m evidence_cache --help
uv run --project tolaria-docs-kit python tolaria-docs-kit/scripts/init_project.py ./my-wiki --mode docs
```

在宿主项目里调用时通过 `--project <本仓库>/<skill>` 或把 skill 安装到 agent 的技能目录；skill 不假设自己位于任何特定项目路径下。

## 仓库布局

```text
.
├── README.md
├── .gitignore
├── py-scaffold-kit/
│   ├── SKILL.md
│   ├── references/            # 中文说明：结构、积木清单、拼装、增量构建、机器接口
│   ├── scripts/               # 机器调用入口（assemble / check_blocks / recipe_build / vendor）
│   ├── kit/                   # 可拼装积木（machine / human 分支）
│   ├── manifest.json
│   ├── tests/
│   ├── pyproject.toml
│   └── uv.lock
├── web-evidence-cache/
│   ├── SKILL.md
│   ├── references/            # 中文说明：命令、记录格式、host/抓取、存储与时间
│   ├── evidence_cache/        # 多模块 Python 包（cli / commands / store / records / network）
│   ├── tests/
│   ├── pyproject.toml
│   └── uv.lock
└── tolaria-docs-kit/
    ├── SKILL.md
    ├── references/            # 中文说明：架构与模式、构建部署、渲染器、写作排序、机器接口
    ├── scripts/               # init_project / build_installer
    ├── assets/                # 模板、站点骨架、安装器源码、脚本运行时 assets 与单文件模板
    ├── tests/
    ├── pyproject.toml
    └── uv.lock
```

统一约定：

- 文档目录统一为 `references/`，放面向人类可读的完整中文文档，不叫 `docs/`。
- `scripts/` 保持扁平放独立脚本；多模块可导入包放在 skill 根目录（如 `evidence_cache/`），用 `python -m <package>` 或 `[project.scripts]` 入口调用，不在 `scripts/` 里再嵌一层包目录。
- `SKILL.md` 是唯一入口：frontmatter 写 `name` / `description`，正文给出触发条件、能力边界与 `references/` 索引。

## assets 规范

`assets/` 放**随 skill 分发的非 Python 静态资源与模板**；业务逻辑脚本放 `scripts/` 或可导入包目录，不要混进 `assets/`。`tolaria-docs-kit` 按以下约定组织：

- `assets/templates/`：脚手架模板，按生成到目标项目的落点分组：`scripts/` → 目标 `.scripts/`（其子目录 `scripts/assets/` → 目标 `.scripts/assets/`）、`init_hugo_env/` → `.init_hugo_env/`、`site/` → `.web/`、`common/` → 仓库根、`vault/` → vault 根、`mode-docs/` 与 `mode-code/` → 按模式写入仓库根。
- 模板扩展名区分渲染方式：
  - `.tpl`：由 `init_project.py` 渲染 `{{UPPER_SNAKE}}` 占位符并去掉 `.tpl` 扩展名（如 `hugo.yaml.tpl` → `hugo.yaml`）。
  - `.template`：运行时由脚本读取的资源，由 `init_project.py` 原样复制（例如 `assets/templates/scripts/assets/*.template` → 目标 `.scripts/assets/`，并由 `sync_build.py` 打包进 `sync_build.pyz` 的 `assets/` 供自解压）。
- 脚本私有资源放在对应脚本目录的 `assets/` 下（例如 `.scripts/assets/`），文件名带 `.template`。
- `assets/installer-src/`：`py-scaffold-kit` 的安装器业务积木（`.pyfrag`）与配方（`recipe.json`、`install_hugo.json`），由 `scripts/build_installer.py` 拼装生成 `assets/templates/init_hugo_env/install_hugo.py`；生成物不手改。
- 测试与静态检查产物（`__pycache__/`、`.ruff_cache/`、`.pytest_cache/`）不得进入 `assets/` 模板树；`init_project.py` 复制模板时会跳过这些缓存目录。

## 脚本只考虑机器调用

三个 skill 的 CLI 都是机器 / agent 接口，不为人类终端交互妥协：

- 不交互、不读终端输入（除非显式参数如 `import -`）、不等待确认；破坏性操作要求显式 `--yes` / `--force`。
- 成功时 stdout 输出一行 JSON（带 `schema_version` 与 `ok`）；只有载荷本身是非 JSON 文本时例外（例如 `export --url` 输出 Markdown），并在该 skill 的 `references/` 中说明。
- 失败时 stderr 输出 JSON 错误对象：`{"schema_version": 1, "ok": false, "error": {"kind": "...", "code": "...", "message": "..."}}`。`kind` 常用 `usage`、`conflict`、`not_found`、`error`，按需扩展 `verify`、`browser_install_required` 等稳定分类；各 skill 的完整错误码表在 `references/`。
- 退出码：`0` 成功；`1` 运行时 / 业务 / 校验失败；`2` 用法错误；`130` 被中断。
- 输出与内部错误码只用短英文 code；中文只出现在 `references/`、`SKILL.md` 与需要生成中文内容的模板里。
- 命令行按「操作 + 资源」聚类，用尽量少的命令与正交长参数覆盖完整功能（例如 `query --view ...`、`fetch --source ... --target ...`），不提供 `--table`、彩色表格、交互向导、重复别名等人类便利输出。

## 共享全局数据

多个 skill 需要跨项目共享同一份机器级工具与缓存，不在 skill 内各自维护私有全局目录：

| 数据 | 位置 / 环境变量 | 归属与使用方 |
| --- | --- | --- |
| 共享可执行文件（aria2 / aria2-next 等） | `LOCAL_BIN`：`~/.local/bin`（Windows 为 `%USERPROFILE%\.local\bin`） | `py-scaffold-kit` 的 `net.download` 负责探测与自动引导安装；其他脚本直接复用 |
| 版本缓存 SQLite | `VERSION_CACHE_FILE = LTCTM_HOME / "version-cache.sqlite"`；`LTCTM_HOME` 在 Windows 为 `%APPDATA%\LTCTM-softwares`，Linux/macOS 为 `~/.local/share/LTCTM-softwares` | `py-scaffold-kit` 的 `core.paths` + `release.cache` 定义；需要版本查询 / 回退的脚本共享 |
| 下载暂存目录 | `STAGING_DIR = LTCTM_HOME / "temp"` | `py-scaffold-kit` 的 `net.download` 下载后暂存再原子提交 |
| 网络镜像 / 代理约定 | `GITHUB_MIRROR`、`CLASH_PROXY` 等环境变量 | 需要访问 GitHub 的 skill 复用同一套变量与回退顺序 |
| 项目内部目录 | 默认 `<project>/.cache`，可用 `PROJECT_INTERNAL_DIR` 配置任意相对 / 绝对路径 | 只放**当前项目**可丢弃的数据（取证缓存 `evidence/`、构建戳 `scaffold-build/`、本地脚手架源等）；机器级共享数据不要放这里 |

上述机器级路径以 `py-scaffold-kit` 的 `core.paths` 积木为唯一事实来源（`LOCAL_BIN`、`APP_DATA`、`LTCTM_HOME`、`STAGING_DIR`、`VERSION_CACHE_FILE`）；其他 skill 通过生成脚本或文档复用同一约定，不另建 `~/.xxx` 私有缓存。项目级数据与机器级全局数据分开：项目内部目录随仓库迁移或丢弃，版本缓存与下载器跨项目复用。

## 开发与维护

- 每个 skill 独立管理依赖、测试与 lint，在自己目录下运行 `uv run --locked pytest`、`uv run --locked ruff check ...`、`uv run --locked ruff format --check ...`。
- 测试离线优先，覆盖 CLI 的 JSON 契约、退出码、错误码、边界行为与生成产物；不依赖宿主项目文件。
- 改脚本 CLI 时同步更新 `SKILL.md`、`references/` 与测试，保持三处一致。
- 更新某个 skill 后把其 `pyproject.toml` 的 `version` 改为当天日期的下一个稿次（`YYYY.MM.DD.N`，如 `2026.12.20.2`），并运行 `uv sync` 刷新 `uv.lock`。
- 不在 skill 内硬编码宿主项目路径、项目专属目录或本机用户名；跨 skill 协作通过同仓库相对路径或显式参数（`--scaffold-kit`、`PY_SCAFFOLD_KIT`）完成。
- 本仓库整体可独立移动或拆出作为单独 Git 仓库，不依赖原宿主仓库的任何构建脚本。
