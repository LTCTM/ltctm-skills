---
name: tolaria-docs-kit
description: 搭建并维护 Tolaria 文档库与静态站（默认 Hugo + Hextra，可扩展 Blume 等 Builder 渲染器）：初始化 docs/code 项目骨架、转换 wikilink/frontmatter、生成站点骨架、编译 d2 流程图、SSH 部署，并支持源码同步远端构建与 FreeFileSync 兼容同步包。当用户提到 Tolaria、docs-vault、wiki_build、Hugo + Hextra、Blume、多渲染器文档站、docs-as-code、侧边栏排序、源码同步/远端构建或打包同步时使用。
---

# tolaria-docs-kit

把 Tolaria vault 接入可部署的静态站：转换 wikilink/frontmatter、生成站点骨架、编译 d2 流程图并通过 SSH 原子部署；默认渲染器为 Hugo + Hextra，可通过 `Builder` 注册表扩展 Blume 等其他静态站渲染器。同时提供 `sync_build.py`，把未忽略源码同步到 Linux 服务器远端构建，或打包成与 FreeFileSync 14 兼容的同步包供 Windows 端合并。

版本号以 `pyproject.toml` 的 `version` 为准。

## 什么时候用

- 从零新建以文档为主体的 Tolaria + Hugo Wiki 仓库。
- 给代码项目（Python/uv、Node、Go、Rust 等）增加同仓的 `docs-vault/` 文档库，并让代码产物能一键进入文档附件。
- 在已有这套架构的仓库里维护转换脚本、调整侧边栏 `weight` 排序策略或排查 `--strict` 构建告警。
- 需要在同一套 vault 上接入 Hugo 以外的静态站渲染器（如 Blume），或为未来更换渲染器保留扩展点。
- 需要把未忽略的源码同步到 Linux 服务器由服务器执行 `uv run` / `just build`，或打包成与 FreeFileSync 兼容的压缩包（默认 `.tar.gz`）发到另一台 Windows 电脑用 FreeFileSync 合并，同时保护各机器独立的配置文件、按模式清理目标端废弃文件（如 `b.py`，模式与示例见 [references/freefilesync-modes.md](references/freefilesync-modes.md)）。

## 两种架构怎么选

| 模式 | 适用场景 | Vault 根目录 | 项目级与库级规范 |
| --- | --- | --- | --- |
| `docs`（以文档为本体） | 软件评测、知识库、纯文档站 | 仓库根目录 `.` | 根 `AGENTS.md` + 根 `TOLARIA.md` |
| `code`（以代码为本体） | 程序与文档同仓（`app/` + `docs-vault/`） | `docs-vault/` | 根 `AGENTS.md`（项目分工）+ `docs-vault/AGENTS.md`（写作规范）+ `docs-vault/TOLARIA.md` |

两种模式的完整目录树、根目录解耦原理与 `pre-docs` 钩子设计见 [references/architecture.md](references/architecture.md)。

## 开始前先问用户

本 skill 的可选参数和项目约定较多，agent **不要静默使用默认值替用户决定安装细节**。开始初始化、构建或部署前，主动把用户尚未明确的选项列成简短问题询问；用户已经明确说过的不要重复问，用户明确说“按默认”后再使用默认值。

至少确认这些细节（未明确时逐项询问）：

- **项目模式**：`docs`（vault 在仓库根目录，适合软件评测/知识库/纯文档站）还是 `code`（`app/` 程序 + `docs-vault/` 文档库，适合同仓代码项目）。
- **项目标识与冲突**：目标目录、`--name`（kebab-case 项目名/站点目录名）、`--title`、`--description`、是否需要 `--repo-url` 导航栏仓库链接。目标目录已有同名文件时 `init_project.py` 默认整体中止；询问是保留原文件手工合并，还是确认冲突清单后使用 `--force`，不要直接覆盖。
- **渲染器与站点目录**：默认 `hugo`（Hugo + Hextra）；用户提到 Blume 或其他静态站时，确认 `--target`、独立 `--site-dir`（如 `.web-blume`）及对应站点骨架。
- **目录排序规则（重点）**：确认全站默认的 `--sidebar-order`（默认 `links`；可选 `links-interleaved`、`weight`、`title`、`filename`、`date-desc`、`date-asc`）与 `--sidebar-group-order`（默认 `auto`；可选 `dirs-first`、`pages-first`）。说明默认行为是「按入口页 wikilink 首次出现顺序，子目录组与普通页面组各自成组，组间按最靠前链接位置决定」，单目录可在 `index.md` frontmatter 覆盖，单页可用整数 `weight` 钉住；用户没有偏好时也要先说明默认值并请其确认，不要假设用户接受按标题或文件名排序。
- **旧构建清理**：默认每次 `wiki_build.py` 会先清除旧构建产物（内容、附件以及 Hugo 的 `public`/`resources` 或 Blume 的 `dist`/`.blume`/`.blume-verify`），推荐保留默认；如果用户需要保留旧产物做对比或快速预览，再说明可用 `--no-clean`。
- **部署（仅当用户要部署时）**：确认 `deploy.config.toml` 的 `ssh_user`、`host_env`（存放服务器主机名/IP 的环境变量名）、`remote_base`、`remote_name`；确认 SSH 密钥/端口是否已写入 `~/.ssh/config`；确认产物目录是否就是默认的 `<site-dir>/public`，非 Hugo 渲染器（如 Blume 的 `.web-blume/dist`）需要 `--out`。
- **源码同步 / 远端构建 / FreeFileSync 兼容打包（仅当用户要把源码发到服务器或其他电脑构建时）**：用 `.scripts/sync_build.py`（或 `just sync-build`），不要与 `deploy_hugo.py` 混淆。确认 `--mode ssh`（默认，需 `sync.config.toml` 的 `ssh_user` / `host_env` / `remote_base` / `remote_name` / `build_command`，服务器需先装过 `install_hugo.py` 工具链；可选 `--mirror`、`--stage-only`）还是 `--mode archive`（零配置生成 `<project>-sync.tar.gz`，可用 `--format zip` 或 `--out *.zip` 改用 zip，内含 `files/`、`<project>.ffs_gui`、`<project>.ffs_batch`、`apply-sync.cmd`/`.sh`、`sync_build.pyz`、`SYNC-README.md`；Windows 端使用 FreeFileSync GUI 预览合并（`apply-sync.cmd` 默认打开 `.ffs_gui`，`.ffs_batch` 负责批处理），也可用自包含的 `sync_build.pyz --mode apply` 直接 `python` 运行；Linux 服务器通过 `--mode ssh` 全自动处理）；重点确认哪些**已被 git 跟踪但各机器不同的配置文件**（如 `app/sensitive_api_config.json`、`.web/hugo.yaml`）需要写进 `.syncprotect`（目标已存在绝不覆盖、不存在首次写入、永不清理，FreeFileSync 中进入全局 `<Exclude>`），是否有已跟踪文件需要写进 `.syncignore` 排除（两个文件都是纯 `.gitignore` 语法），以及目标端是否需要删除 `b.py` 这类多余文件（用 `--mirror` / `--sync-variant mirror`，三种同步模式与完整例子见 `references/freefilesync-modes.md`）；archive 模式默认从 `files/` 省略受保护文件，全新机器首次部署才加 `--include-protected`。FreeFileSync 14 XML/过滤器细节、原始来源 URL 与本机 14.13 实测见 `references/freefilesync-compat.md`。
- **站点工具安装（仅当需要安装或更新 Hugo/Hextra/d2 时）**：确认复用系统已有 Hugo（默认，需 >= 0.146.0）还是强制站点内副本 `--own`（CI 推荐）；是否需要固定版本（`--tool-version hugo=...` / `hextra=...`）；是否需要 `--force` 强制重装。单文件安装器有大量可选参数，第一次安装前先说明默认行为。
- **分类与视图**：脚手架会生成 `types/` 类型文档——项目使用的每个 `type`（默认 `Guide`、`Meta`）都要有对应的 `types/<kebab-case>.md`，说明用途、适用范围与写法，并在 frontmatter 给出 `_icon` 与 `_color`；`types/` 不需要 `index.md`，类型一览与约定写进 `TOLARIA.md` 的「类型（Types）」一节；新增 `type` 时必须同步补充类型文档并更新该表。`views/` 仍不预置、按需创建；站点标题徽标还要求 `.web/assets/icons/note-types/<icon>.svg` 存在同名 SVG（skill 不预置 SVG）。开始前询问是否需要自定义类型、图标或视图，并说明 `type: Meta` 是保留的内部文档类型、不发布。

询问方式：一次只给 3–5 个关键问题，并标出默认选项与影响，不要把全部高级参数倾倒给用户；动手前用一句话复述将采用的配置（例如「默认按 wikilink 顺序排序、目录组与页面组自动分组，需要按标题排序吗？」）。

## 快速初始化

`scripts/init_project.py` 只用 Python 标准库，可直接运行：

```bash
# 模式一：以文档为本体（在 my-wiki/ 下生成）
python <skill-dir>/scripts/init_project.py my-wiki --mode docs --title "我的文档" --repo-url "https://example.com/repo"

# 模式二：以代码为本体（在 my-tool/ 下生成 app/ 与 docs-vault/）
python <skill-dir>/scripts/init_project.py my-tool --mode code --title "我的工具"
```

生成后进入目标目录。首次自举直接运行单文件安装脚本，不提前同步 `.scripts` 依赖（已装全局 `just` 时也可用 `just install-hugo`）：

```bash
uv run --no-project python .init_hugo_env/install_hugo.py .web   # 安装 Hugo、Hextra、d2 到 .web/

uv run --project .scripts just hugo-dev       # 同步 .scripts 环境，清理旧构建产物后转换内容并启动本地预览
uv run --project .scripts just hugo-build     # 严格校验，默认清理旧构建产物并构建到 .web/public
```

默认构建会先清理旧构建产物；只有需要保留旧产物做对比时才加 `--no-clean`（如 `just hugo-build --no-clean`）。

**在已有仓库上接入时**：`init_project.py` 默认遇到同名文件会整体中止、不写任何内容。不要直接对已有根 `README.md` / `AGENTS.md` 使用 `--force` 覆盖；先保留并合并原有项目说明，或先确认冲突清单后再决定是否加 `--force`。

## 维护与修改规则

1. **先分清三个根目录**：`repo_root`（放 `.scripts/`、`.web/`、`justfile`）、`vault_root`（放 `README.md`、`docs/`、`meta/`、`types/`、`attachments/`、`diagrams/`；`docs/` 与 `meta/` 平级，每个内容块都有 `docs/<内容块>/index.md`，`meta/` 及其子目录带 `index.md`（入口页 `meta/index.md`）；`docs/` 本身与 `types/` 目录不需要 `index.md`；资源目录 `attachments/`、`diagrams/` 不写笔记；每个 `type` 在 `types/` 有对应说明文档，类型一览写进 `TOLARIA.md`）、`site_dir`（默认 `.web/`）。`wiki_build.py` 与 `build_diagrams.py` 会自动探测 `docs-vault/`，也支持 `--repo-root` / `--root` / `--site-dir` 覆盖。
2. **不要手改生成物**：`.web/content/`、`.web/public/`、`.web/resources/`、`.web/themes/`、`.web/static/attachments/` 以及 `attachments/diagrams/*.svg` 都是构建产物；改站点外观改 `.web/hugo.yaml`、`.web/layouts/`、`.web/assets/css/custom.css`，改图改 `diagrams/*.d2`。默认转换会先清理旧构建产物（内容、附件以及 Hugo/Blume 的 `public`/`resources`/`dist` 等）再重建，避免旧页面和旧附件残留；只有显式传 `--no-clean` 才保留旧产物。
3. **排序不要写死**：默认按入口页 wikilink 顺序（目录组与页面组分组）。需要调整时按层级选择，详见 [references/writing-and-ordering.md](references/writing-and-ordering.md)：
   - 单页钉住位置：frontmatter 写整数 `weight`（在 `links` / `links-interleaved` / `weight` 模式下生效，自动序号跳过已占用值）。
   - 单目录改策略：`index.md` 写 `sidebar_order`（`links`、`links-interleaved`、`weight`、`title`、`date-desc`、`date-asc`、`filename`）与 `sidebar_group_order`（`auto`、`dirs-first`、`pages-first`）。
   - 全站改默认：`wiki_build.py --sidebar-order ... --sidebar-group-order ...`。
4. **单一权威出口**：跨页结论只写在入口页，单款细节只写在单页；保留所有原始官方网址，无法核实的标 `verification: 待核实`。
5. **区分发布区、Meta 元文档区与类型文档**：`README.md` 与 `docs/**` 是发布区，只写面向读者的内容；仓库内部文档（构建、脚本、justfile 配方、协作约定）统一写 `type: Meta` + `_width: wide`，放根目录（`AGENTS.md`、`TOLARIA.md`、可选的 `build-and-dist.md`）或 `meta/`（与 `docs/` 平级，入口页 `meta/index.md`）。每个被笔记使用的 `type` 都要在 `types/<kebab-case>.md` 有对应说明文档（`type: Type`、`_icon`、`_color`、正文说明用途与写法）；`types/` 不设 `index.md`，类型一览与颜色/图标登记在 `TOLARIA.md`，新增 `type` 时同步补文档与登记表。`Meta` 是本 skill 的保留类型：`wiki_build.py` 只从 `README.md` 与 `docs/<内容块>/` 读取发布笔记，`meta/`、`types/` 与 `type: Meta` 笔记都不会发布；`views/` 由项目按需自定义。不要为 `.scripts/` 另建第二套 docs 系统，项目细节不写进发布正文。详见 [references/architecture.md](references/architecture.md)。
6. **渲染器可扩展**：默认 `--target hugo`；新增渲染器时在 `.scripts/wiki_builders.py` 继承 `Builder` 并用 `@register_builder` 注册（配合独立 `--site-dir`、站点骨架与 `justfile` 配方），不要改共享的 vault 解析、wikilink 转换与 `order_children` 排序逻辑。完整契约与 Blume 示例见 [references/renderers.md](references/renderers.md)。

## 构建、部署与渲染器

`.scripts/` 是独立 uv 项目（运行依赖 `pyyaml`、`lxml`、`pathspec`，dev 依赖含 `pytest`、`ruff`、`rust-just`），并提供脚本运行时 assets 目录 `.scripts/assets/`（`*.template`，由 `init_project.py` 从 `assets/templates/scripts/assets/` 原样复制）。`deploy_hugo.py` 仅用标准库；同步链路包含三块：`sync_build.py`（本地编排：`--mode ssh|archive|apply|write-ffs|extract-resources`）、`sync_ffs.py`（本地用 `lxml.etree` 生成 FreeFileSync 14 `XmlFormat="23"` 的 `.ffs_gui` / `.ffs_batch`、启动脚本与 README）、`sync_bundle.py`（本地用 `pathspec.GitIgnoreSpec` 解析 `.gitignore` 规则，其余用标准库，被打包成 `sync_build.pyz` 的 `__main__.py` 并内嵌 `pathspec` 与 `.scripts/assets/`）。`sync_build.pyz` 可直接 `python sync_build.pyz --mode apply|apply-bundle|extract-resources` 运行（Python 3.11+，自包含，目标端无需安装第三方包）；Linux 服务器通过 `--mode ssh` 全自动同步并构建，Windows 端使用 FreeFileSync GUI 或 `sync_build.pyz --mode apply` 合并。纯 gitignore 语法的 `.syncignore`（额外排除）与 `.syncprotect`（防覆盖保护）配合各机独立的 `sync.config.toml` 防止覆盖服务器或另一台电脑的配置。`.init_hugo_env/install_hugo.py` 是由 `py-scaffold-kit` 拼装的零依赖单文件脚本（内嵌 JSON 文案，保留 `LTCTM` 全局缓存约定与裸机 aria2 自举），可脱离 `.scripts` 环境单独运行。命令参数、源码同步、FreeFileSync 兼容与 SSH 原子部署见 [references/build-and-deploy.md](references/build-and-deploy.md) 与 [references/freefilesync-compat.md](references/freefilesync-compat.md)，多渲染器接入方式见 [references/renderers.md](references/renderers.md)，skill 入口脚本与生成脚本的 JSON / 错误码 / 退出码契约见 [references/cli.md](references/cli.md)。

所有 skill 入口脚本与生成到项目的构建脚本都只面向机器调用：成功时 stdout 输出一行带 `schema_version` 与 `ok` 的 JSON，失败时 stderr 输出带 `kind` / `code` / `message` 的 JSON 并以 `1` 退出，用法错误以 `2` 退出；不输出人类表格、彩色文本或中文提示（`--help` 的帮助文本与单文件安装器 `install_hugo.py` 面向人的输出分支除外）。

## 测试与模板维护

- 运行测试与静态检查：`uv run --project <skill-dir> pytest` 与 `uv run --project <skill-dir> ruff check <skill-dir>/scripts <skill-dir>/tests`。
- 项目资源集中在 `assets/`：`assets/templates/` 按脚手架落点分目录（`scripts/`、`scripts/assets/`、`init_hugo_env/`、`site/`、`common/`、`vault/`、`mode-docs/`、`mode-code/`）。`.tpl` 模板由 `init_project.py` 替换 `{{UPPER_SNAKE}}` 并去掉扩展名，`.template` 资源由脚本运行时读取并原样复制（例如 `assets/templates/scripts/assets/*.template` → 目标 `.scripts/assets/`，同时内嵌进 `sync_build.pyz`）。`assets/installer-src/` 放安装器业务积木与配方，`scripts/` 放业务逻辑脚本，`assets/` 只放静态资源与模板。`vault/types/` 为脚手架默认类型 `Guide`、`Meta` 生成说明文档（不生成 `types/index.md`），类型一览写在 `vault/TOLARIA.md`；新增默认类型时同步补模板、`TOLARIA.md` 类型表与测试。修改模板后直接运行上述测试，覆盖脚手架结构、双模式构建与单文件安装器行为。
- **不要手改 `assets/templates/init_hugo_env/install_hugo.py`**：它的业务积木与配方在 `assets/installer-src/install_hugo/`。需要调整版本、文案或安装逻辑时改那里的 `.pyfrag` / `install_hugo.json`，再运行 `python <skill-dir>/scripts/build_installer.py`（自动定位同级的 `py-scaffold-kit`，或用 `--scaffold-kit` 指定），重新拼装并校验分支纯度。通用积木（如 `net.download`、`core.paths`）的改动在 `py-scaffold-kit` 里进行。
