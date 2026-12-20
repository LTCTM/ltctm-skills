---
type: Meta
_organized: true
_width: wide
---

# AGENTS.md — 项目协作规范

> 本仓库以代码为本体，文档是一个独立的 Tolaria vault。改代码先看本文件；改文档先读 `docs-vault/AGENTS.md` 与 `docs-vault/TOLARIA.md`。

## 仓库分工

- `app/`：程序本体（语言与包管理器由项目决定；Python 程序通常用 uv 管理，自带 `pyproject.toml` 与测试）。
- `docs-vault/`：Tolaria 文档库，根目录是 `docs-vault/README.md`。vault 内的 wikilink 一律以 `docs-vault/` 为根（如 `[[docs/topic/index]]`），不要带 `docs-vault/` 前缀。
- `.init_hugo_env/install_hugo.py`：由 `py-scaffold-kit` 拼装的单文件安装脚本（仅 Python 标准库，内嵌文案，自带裸机下载器引导与 `LTCTM` 缓存约定），不要手改。
- `.scripts/`：文档构建链路（uv 项目）：`build_diagrams.py` → `wiki_build.py` → Hugo；`deploy_hugo.py` 负责 SSH 原子发布构建产物；`sync_build.py` 负责把未忽略源码推送到服务器远端构建，或 `--mode archive` 打包带 `.ffs_gui` / `.ffs_batch` 的 FreeFileSync 兼容压缩包（默认 tar.gz；含内嵌 pathspec 与资源模板的自包含 `sync_build.pyz`），用 `.syncignore` / `.syncprotect`（纯 gitignore 语法）排除或保护各机器独立配置。
- `.web/`：Hugo + Hextra 站点目录；`content/`、`public/`、`resources/`、`themes/`、`static/attachments/` 都是生成物，不要手改或提交。

## 代码与文档的一体化

- 统一入口在根目录 `justfile`：代码任务用 `app-*` 配方，文档任务用 `diagrams` / `hugo-*` / `deploy`，`build` 串联两者。
- **产物钩子 `pre-docs`**：`hugo-convert` 依赖 `pre-docs`。需要把 `app/` 构建出的安装包、压缩包或生成的参考文档发布到 Wiki 时，在 `pre-docs`（或它调用的 `app-dist`）里把产物写进 `docs-vault/attachments/<子目录>/`，再在笔记里用 `[下载](attachments/<子目录>/<文件>)` 引用。
- 不要让 `docs-vault/` 反向依赖 `.web/` 的生成物；文档源只引用 `docs-vault/attachments/`。
- 仓库根与 vault 根已解耦：`wiki_build.py`、`build_diagrams.py` 会自动探测 `docs-vault/`，也可以用 `--repo-root`、`--root`、`--site-dir` 显式覆盖。

## 写作与发布边界

- 可发布笔记只放在 `docs-vault/README.md` 与 `docs-vault/docs/` 下；内部 Meta 文档（`docs-vault/AGENTS.md`、`docs-vault/TOLARIA.md` 与 `docs-vault/meta/**`，其中 `meta/` 与 `docs/` 平级）不发布，发布正文里不要用 wikilink 链接它们。
- 每个内容块都要有 `index.md`（`docs/<内容块>/index.md`），`meta/` 入口页为 `meta/index.md`；`docs/` 本身与 `types/` 不需要 `index.md`，`attachments/`、`diagrams/` 是资源目录，不写笔记。
- 每个被笔记使用的 `type` 都要在 `docs-vault/types/<kebab-case>.md` 有对应说明文档，frontmatter 给出 `_icon` 与 `_color`，正文说明用途与写法；类型一览与颜色/图标登记在 `docs-vault/TOLARIA.md`，新增或修改类型时同步更新类型文档与该表。
- 功能、版本与平台支持以官方文档和仓库为准，写明核对日期；无法核实的标「待核实」，不把推测写成事实。
- 保留笔记中的全部原始官方网址；引用第三方资料时明确标注「第三方」。
- 修改笔记、移动文件或调整 `index.md` 链接后，检查 wikilink 与侧边栏排序约定（见 `docs-vault/AGENTS.md`）。
- 除非用户明确要求，不要自动运行站点构建或转换命令；改脚本后运行对应的单元测试与 `ruff format --check`。
