# 构建、部署与模板同步

> `init_project.py` / `build_installer.py` 与模板生成到项目的 `.scripts/` 脚本都遵守统一的机器调用契约：stdout 输出 JSON（`schema_version`、`ok`），失败时 stderr 输出 JSON 错误（`kind` / `code` / `message`）并以退出码区分用法错误（`2`）与运行 / 校验失败（`1`）。完整错误码与 JSON 示例见 [cli.md](cli.md)。

## 环境安装（`.init_hugo_env/install_hugo.py`）

单文件、仅 Python 标准库，不需要 `pip install`，也不依赖 `.scripts/.venv` 或 sidecar JSON（没有可用系统 Python 时，把下面的 `python` 换成 `uv run --no-project python`）：

```bash
# 安装或复用系统 Hugo（>= 0.146.0），并把 Hextra 与 d2 装进 .web/
python .init_hugo_env/install_hugo.py .web

# 强制使用站点内 Hugo（CI 推荐）
python .init_hugo_env/install_hugo.py .web --own

# 只读检查 / 查看计划（不会创建目录或写盘）
python .init_hugo_env/install_hugo.py .web --check
python .init_hugo_env/install_hugo.py .web --dry-run

# 固定版本或强制重装
python .init_hugo_env/install_hugo.py .web --tool-version hugo=0.172.4 --tool-version hextra=0.13.0 --force
```

- Hugo 支持 Windows amd64、Linux amd64/arm64；Hextra 装在 `.web/themes/hextra/`，版本记号写在 `.web/themes/hextra/.ltctm-hextra.version`。
- d2 优先复用 PATH 上可用的副本，否则装进 `.web/bin/`；脚本从不修改系统 Hugo。
- 下载走 `py-scaffold-kit` 的 `net.download`：优先使用已有下载器，缺失时在支持的平台上自动引导安装 aria2-next / aria2c 到 `~/.local/bin`，失败再回退标准库 `urllib`，并尝试 GitHub 镜像；版本查询缓存遵循 `LTCTM` 全局约定（`LTCTM-softwares/version-cache.sqlite`）。

## 转换器（`.scripts/wiki_build.py`）

```bash
uv run --project .scripts .scripts/wiki_build.py --strict
```

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--repo-root` | `.scripts/` 上级目录 | 仓库根（`.web/` 所在处） |
| `--root` | 自动探测 `<repo>/docs-vault/`，否则 `<repo>` | vault 根 |
| `--target` | `hugo` | 渲染器目标，取值来自 `wiki_builders.BUILDERS` 注册表（默认 `hugo`；新增方式见 [references/renderers.md](renderers.md)，如 Blume） |
| `--site-dir` | 随目标而定（Hugo 为 `.web`） | 站点目录，多个渲染器各自使用独立目录 |
| `--out` | `<site-dir>/<CONTENT_SUBDIR>`（Hugo 为 `content`） | 内容输出目录（相对路径按 `--repo-root` 解析） |
| `--sidebar-order` | `links` | 全站默认排序策略 |
| `--sidebar-group-order` | `auto` | 全站默认组序（`auto` / `dirs-first` / `pages-first`） |
| `--strict` | 关闭 | 把未解析 wikilink、入口页缺链、非法 `weight` / `sidebar_order`、站点专用 frontmatter 等告警视为失败；`type: Meta` 的笔记会被跳过，不参与发布与链接校验 |
| `--clean` / `--no-clean` | 默认开启清理 | 转换前先删除旧生成产物（内容输出、附件输出，以及渲染器的 `public`/`resources` 或 `dist`/`.blume`/`.blume-verify`），用于清除旧页面和旧附件；保留配置、模板与主题。`--no-clean` 跳过清理，仅适合本地快速预览 |

默认 Hugo 渲染器的路由规则：`README.md` → `/` 与 `_index.md`；`docs/<块>/index.md` → `/<块>/` 与 `<块>/_index.md`；`docs/<块>/page.md` → `/<块>/page/` 与 `<块>/page.md`。URL 会剥掉 `docs/` 前缀与存量 `01-` 数字前缀，并带尾斜杠。首页自动带 `cascade: { type: docs }`。其他渲染器由各自 `Builder` 的 `route_for` / `output_path` 定义路由与输出文件名。

## 流程图（`.scripts/build_diagrams.py`）

```bash
uv run --project .scripts .scripts/build_diagrams.py          # 增量编译 + 一致性校验
uv run --project .scripts .scripts/build_diagrams.py --check  # 只校验不编译
```

d2 查找顺序：`<repo_root>/<site_dir>/bin/d2(.exe)` → 系统 `PATH`。支持 `--repo-root`、`--root`、`--site-dir`。

## 部署（`.scripts/deploy_hugo.py`）

1. 复制根目录 `deploy.config.example.toml` 为 `deploy.config.toml`（已被 `.gitignore` 排除），填写：
   - `ssh_user`：SSH 登录用户名；
   - `host_env`：存放服务器主机名或 IP 的**环境变量名**；
   - `remote_base`：远端 `$HOME` 下的父目录（如 `sites`）；
   - `remote_name`：站点目录名。
2. 执行 `uv run --project .scripts just deploy`（或 `python .scripts/deploy_hugo.py --site-dir .web --config deploy.config.toml`；渲染器的产物不在 `<site-dir>/public` 时加 `--out <构建产物目录>`，例如 Blume 的 `--site-dir .web-blume --out .web-blume/dist`）。

部署脚本把 `<site-dir>/public/`（或 `--out` 指定目录）打成内存 tar.gz，经单条 SSH 连接传到远端，解包到同级临时目录后原子切换为 `$HOME/<remote_base>/<remote_name>`（旧目录先备份再删除）。远端只需要 `sh`、`tar`、`mktemp`，认证使用本机 SSH 私钥，非默认端口写在 `~/.ssh/config`。

## 源码同步与远端构建（`.scripts/sync_build.py`）

`deploy_hugo.py` 是「本地构建 → 只上传静态产物」；`sync_build.py` 是另一种特殊构建：**把当前所有未被 `.gitignore` 排除的源码文件推送到 Linux 服务器，让服务器自己执行 `uv run` / `just build`**；也可以打包成 **FreeFileSync 兼容的压缩包**（默认 `.tar.gz`，`files/` 中小文件多时整包 gzip 压缩更划算；也支持 `--format zip` 或 `--out *.zip` 生成 zip），手动发到另一台 Windows 电脑，由对方安装的 FreeFileSync 完成对比、合并与冲突处理。未 `git commit` 的新文件只要没被 `.gitignore` 排除，也会被一并同步。

> FreeFileSync 的 Update / Mirror / Two-way 三种同步模式与 `b.py` 示例见 [freefilesync-modes.md](freefilesync-modes.md)；FreeFileSync 14.x 的 XML 格式、过滤器语义、双 `<Pair>` 反选例外法、原始来源 URL 与本机 14.13 实测见 [freefilesync-compat.md](freefilesync-compat.md)。

### 文件筛选顺序与 `.syncignore` / `.syncprotect`

1. **第一层 `.gitignore`**：优先用 `git ls-files -z --cached --others --exclude-standard` 取「已跟踪 + 未跟踪但未忽略」的文件（自动遵守各级 `.gitignore`、`.git/info/exclude` 与全局 gitignore）；无 git 或非 git 目录时自动回退到内置纯 Python `.gitignore` 遍历（也可用 `--no-git` 强制回退）。`.venv/`、`output/`、`.web/bin/`、`.web/themes/`、`*.svg` 等生成物不会同步。
2. **第二层 `.syncignore` 与 `.syncprotect`（随仓库提交）**：两个文件都是**纯 `.gitignore` 语法**（`#` 注释、`!` 反选、`**` 通配、尾部 `/` 目录限定），分别处理「已被 git 跟踪、但不想同步或不能覆盖目标机器」的文件：
   - `.syncignore`（额外排除）：不打包、不上传；若之前同步过，远端对应受管文件会在下次同步时清理。
   - `.syncprotect`（防覆盖保护）：**目标机器已存在时绝不覆盖**（保留服务器 / 另一台电脑自己的配置）；目标机器不存在时首次写入（SSH 模式方便全新机器自举）；即使本地删除该文件，也绝不会清理目标机器上的受保护文件。在 FreeFileSync 配置中它会进入全局 `<Exclude>`，所有文件夹对都生效，镜像模式也不会删除对方配置。只写正向保护路径，不要用 `!` 反选：FreeFileSync 全局 `<Exclude>` 无法表达撤保护，出现 `!` 时会被忽略并在 JSON `warnings` 中提示（`sync_build` 自身引擎仍支持取消保护）。
   - 典型例子：把 `app/sensitive_api_config.json`、`.web/hugo.yaml` 等已提交默认模板、但各机器端点/端口不同的配置写进 `.syncprotect`。
3. **第三层 `sync.config.toml` 的 `exclude` / `protect` 数组与 `--exclude` / `--protect` 参数**：只对本机生效的临时规则，不必提交到仓库。

### 打包 FreeFileSync 兼容压缩包（`--mode archive`，零配置可用）

```bash
# 默认生成 <repo-root>/<project>-sync.tar.gz（*.tar* / *.zip 已在模板 .gitignore 中忽略）
# 默认不打包 .syncprotect 中的文件，防止在另一台 Windows 电脑上解压时覆盖对方本地配置
uv run --project .scripts .scripts/sync_build.py --mode archive

# 需要在目标端删除多余文件时用镜像模式（FreeFileSync Mirror，示例见 freefilesync-modes.md）
uv run --project .scripts .scripts/sync_build.py --mode archive --mirror

# 全新电脑首次部署需要默认配置时加 --include-protected；也可指定输出路径与格式
uv run --project .scripts .scripts/sync_build.py --mode archive --include-protected --out full.tar.gz
uv run --project .scripts .scripts/sync_build.py --mode archive --out source.zip   # .zip 后缀自动用 zip
```

压缩包内容（默认为 tar.gz）：

```text
<project>-sync.tar.gz
├── files/...                  # 已按 .gitignore/.syncignore 过滤的源码（默认省略 .syncprotect 文件）
├── <project>.ffs_gui          # FreeFileSync GUI 配置（XmlFormat=23，打开后预览差异再点 Synchronize）
├── <project>.ffs_batch        # FreeFileSync 批处理配置（AutoClose+Cancel，可无界面运行）
├── apply-sync.cmd             # Windows 启动器：apply-sync.cmd "D:\target\proj" [--batch]
├── apply-sync.sh              # Linux/macOS 启动器
├── sync_build.pyz             # 单文件 zipapp（自包含，内嵌 pathspec 与 .scripts/assets/ 模板，可自解压）
├── .sync-payload.json         # 同步清单、规则与 protected/excluded 信息
└── SYNC-README.md             # 中文使用说明
```

- **FreeFileSync 模式映射**（完整说明与 `a.py` / `b.py` 示例见 [freefilesync-modes.md](freefilesync-modes.md)）：`--sync-variant update`（默认，只新增/覆盖、不删目标文件）、`--mirror` / `--sync-variant mirror`（镜像：删除目标端独有的未忽略/未保护文件，例如目标端遗留的旧脚本 `b.py`）、`--sync-variant two-way`（双向合并，FreeFileSync 会用 `sync.ffs_db`）；`--compare` 默认 `content`（同长度同秒修改也能识别）；`--deletion-policy` 默认 `recycle-bin`（Windows 回收站），可选 `permanent` / `versioning`（需 `--versioning-folder`）。
- **过滤器翻译**：`.gitignore` / `.syncignore`（以及 `sync.config.toml` 的 `exclude` 与 `--exclude`）的排除规则翻译为 FreeFileSync `<Exclude>` 项（如 `*.log` → `*\*.log`、`build/` → `*\build\`、`/dist/` → `\dist\`）；这些规则中的 `!` 反选（如 `!*_claims.txt`）按 FreeFileSync 官方手册的双文件夹对例外法生成第二条 `<Pair>`（第一条本地 `<Filter>` 放排除，第二条本地 `<Include>` 放反选）；`.syncprotect` 与 `sync.ffs_db`/`sync.ffs_lock` 放全局 `<Exclude>`，其中 `!` 反选无法用全局 `<Exclude>` 表达，会被忽略并写入 JSON `warnings`。无法用 FreeFileSync 过滤器表达的 `|`/`;` 规则也会写入 JSON `warnings`。
- `sync.config.toml` 的 `build_command` 会写入 `<PostSyncCommand Condition="Completion">`，FreeFileSync 同步成功后可自动执行构建；`--cmd` 可覆盖。
- 本地配置生成由 `sync_build.py` + `sync_ffs.py` 完成（运行在 `.scripts` uv 环境，用 `lxml.etree` 构造 FreeFileSync 14 XML，用 `pathspec.GitIgnoreSpec` 匹配 `.gitignore`）；`sync_build.py --mode write-ffs --out DIR [--target PATH] [--mirror]` 可在目标目录重新生成 `.ffs_gui`/`.ffs_batch`，带 `--target` 时把源/目标写成绝对路径，可直接双击 `.ffs_gui`。
- `sync_build.pyz` 是带 shebang 的 Python zipapp：由 `sync_bundle.py` 作为 `__main__.py`，内嵌 `pathspec` 与 `.scripts/assets/` 模板（`apply-sync.cmd.template`、`apply-sync.sh.template`、`SYNC-README.md.template`）。可在没有 `.scripts/.venv` 的机器上直接用 `python sync_build.pyz ...`（Linux 用 `python3 sync_build.pyz ...`，Python 3.11+，目标端无需安装第三方包）运行：
  - `--mode apply --archive PKG --dest DIR [--mirror] [--cmd CMD]`：不装 FreeFileSync 时的等价同步引擎（见下）。
  - `--mode apply-bundle --bundle DIR --dest DIR`：`--mode ssh` 远端脚本调用的内部形态，对已解压负载执行同一逻辑。
  - `--mode extract-resources --out DIR`：把内嵌 assets 模板自解压出来。
- `--dry-run` 只输出计划 JSON，不写压缩包、不连接服务器。

### 推送到 Linux 服务器并远端构建（`--mode ssh`，默认模式）

1. 复制根目录 `sync.config.example.toml` 为 `sync.config.toml`（已被 `.gitignore` 排除），填写 `ssh_user`、`host_env`（存放服务器主机名/IP 的环境变量名）、`remote_base`（默认 `builds`）、`remote_name`、`build_command`（默认 `uv run --project .scripts just build`）及可选的 `out`（`--mode archive` 输出路径）、`sync_variant` / `compare` / `deletion_policy` / `exclude` / `protect`。
2. 首次在服务器上构建前，先在服务器上安装一次工具链（Linux 版 Hugo / Hextra / d2）：
   ```bash
   uv run --no-project python .init_hugo_env/install_hugo.py .web
   ```
3. 执行同步与远端构建：
   ```bash
   uv run --project .scripts just sync-build                       # 同步 + 远端 just build
   uv run --project .scripts .scripts/sync_build.py --mirror       # 镜像同步（清理服务器上多余且未忽略/未保护的文件，见 freefilesync-modes.md）
   uv run --project .scripts .scripts/sync_build.py --cmd "cd app && uv run pytest"   # 自定义远端命令
   uv run --project .scripts .scripts/sync_build.py --no-build     # 只同步源码，不构建
   uv run --project .scripts .scripts/sync_build.py --stage-only   # 只上传到 <remote>.incoming 并写 FreeFileSync 配置，不落盘不构建
   ```

Linux 服务器没有 GUI，默认 `--mode ssh` 全自动完成，不需要 FreeFileSync：单条 SSH 连接把 tar.gz（`files/` + `sync_build.pyz` + `.sync-payload.json` + FreeFileSync 配置）流式传到 `$HOME/<remote_base>/.<remote_name>.sync.XXXXXX`，远端解包后直接用 `python3`（或 `python`）执行 `sync_build.pyz --mode apply-bundle --bundle <tmp> --dest <dest>`（自包含，内嵌 `pathspec`，目标端无需安装第三方包），再在 `$dest` 执行 `build_command`。

- 远端工作区 `$HOME/<remote_base>/<remote_name>` 是**持久目录**：`.venv/`、`.web/bin/`、`.web/themes/`、`.git/` 与受 `.syncprotect` 保护的文件都不会被删或覆盖。
- 默认按 Update 语义清理「上次同步过、本次已删除或新增 `.syncignore` 排除、且未受保护」的受管文件（`.sync-build-files` 清单）；加 `--mirror` 时会先通过只读 SSH `find` 获取远端文件列表，在本地按 `.gitignore`/`.syncignore`/`.syncprotect` 过滤后把待删清单随负载发送，从而清理以前从未经 `sync_build.py` 同步过的多余文件（例子见 [freefilesync-modes.md](freefilesync-modes.md)）。
- `--stage-only` 仅作为可选排查/预览入口：不修改 `$dest`，只把源码快照原子替换到 `$HOME/<remote_base>/.<remote_name>.incoming/`，并把 `<remote_name>.ffs_gui` / `<remote_name>.ffs_batch` / `<remote_name>.pyz` 放到 `$HOME/<remote_base>/`；常规 Linux 服务器构建请使用默认的全自动模式。
- 远端脚本自动把 `$HOME/.local/bin` 与 `$HOME/.cargo/bin` 加入 `PATH`；远端只需要 POSIX `sh`、`tar`、`mktemp` 与 Python（3.11+），服务器不需要 `.git`。
- 远端日志实时输出到本地 **stderr**，本地 **stdout** 保持单行 JSON 契约；远端命令非零退出时返回 `error/ssh_failed` 并透传 `exit_code`。

### 本地应用压缩包（`--mode apply`）

未安装 FreeFileSync 的机器可用与 SSH 远端相同的引擎落盘：

```bash
uv run --project .scripts .scripts/sync_build.py --mode apply --archive "demo-sync.tar.gz" --dest "D:\path\to\target"
uv run --project .scripts .scripts/sync_build.py --mode apply --archive "demo-sync.tar.gz" --dest "D:\path\to\target" --mirror --cmd "uv run --project .scripts just build"
```

`--mode apply` 安全解压（拒绝 `..`/绝对路径）后读取 `.sync-payload.json`：跳过目标端已存在的受保护文件；默认清理上次受管清单中已移除的受保护外文件，`--mirror`（或压缩包本身是 mirror 变体）时再按包内规则清理目标端多余的未忽略/未保护文件；写回 `.sync-build-files` / `.sync-build-protect`；`--dry-run` 只输出计划。`--mode apply-bundle --bundle DIR --dest PATH` 是 `sync_build.pyz` 被远端脚本调用的内部形态（对已解压目录执行同一逻辑）。

## justfile 配方

| 配方 | 作用 |
| --- | --- |
| `just diagrams` / `just diagrams-check` | 编译并校验 d2 / 只校验 |
| `just pre-docs` | 文档转换前的产物钩子（`code` 模式默认调用 `app-dist`） |
| `just hugo-convert` | `diagrams` → `pre-docs` → `wiki_build.py --strict`；默认先清除旧生成物，可追加 `--no-clean` 保留 |
| `just hugo-dev` / `just hugo-build` | 本地预览 / 构建到 `.web/public`；默认先清除旧构建产物，可追加 `--no-clean` 保留旧产物 |
| `just install-hugo` | 内部走 `--no-project` 运行 `.init_hugo_env/install_hugo.py .web` |
| `just build`（`code` 模式） | `app-build` + `hugo-build` |
| `just deploy` | 构建并 SSH 发布静态产物 |
| `just sync-build` | 同步未忽略源码到服务器并远端构建（需 `sync.config.toml`）；追加 `--mode archive` 生成 FreeFileSync 兼容压缩包（默认 tar.gz，可加 `--mirror`） |
| `just test` / `just format-check` | 运行 `.scripts` 测试 / ruff 格式检查 |

`justfile` 会把 `.web/bin` 临时放到子进程 `PATH` 最前，因此 `hugo-dev` / `hugo-build` 优先使用项目内 Hugo。多渲染器项目可为额外渲染器增加独立配方（例如 Blume 的 `blume-convert` / `blume-build`），默认 `hugo-*` 配方不变；转换器通过 `--target` 选择渲染器、`--site-dir` 隔离站点目录，接入方式见 [references/renderers.md](renderers.md)。

> 本页的命令、justfile 配方与部署说明属于**内部 Meta 文档**范畴，应写在仓库根目录的 `build-and-dist.md` 或 `meta/*.md` 里（`meta/` 与 `docs/` 平级，`type: Meta`，不发布），不要混入发布区 `docs/` 的工具页或指南。

> `scaffolds` / `scaffolds-check` / `install-hugo` 的配方内部都用 `uv run --no-project python`，不依赖 `.scripts` 第三方依赖；但若外层写成 `uv run --project .scripts just install-hugo`，uv 会在启动 `just` 之前先同步 `.scripts/.venv`。裸机首次自举请直接运行 `install_hugo.py`，或用已有的全局 `just` / `uvx --from rust-just just install-hugo`，之后再执行需要 `.scripts` 环境的 `hugo-dev` / `hugo-build` / `test`。

## 模板维护

skill 内所有项目模板都放在 `assets/templates/` 下：

- `scripts/`：写入目标项目 `.scripts/` 的构建/部署/同步脚本与 `pyproject.toml`：`wiki_build.py`、`wiki_builders.py`、`build_diagrams.py`、`deploy_hugo.py`、`sync_build.py`、`sync_bundle.py`、`sync_ffs.py`。
- `scripts/assets/`：写入目标项目 `.scripts/assets/` 的脚本运行时 assets 模板（`apply-sync.cmd.template`、`apply-sync.sh.template`、`SYNC-README.md.template`），使用 `.template` 后缀原样复制（区别于脚手架渲染的 `.tpl`）；`sync_ffs.py` 读取它们，打包 `sync_build.pyz` 时内嵌进 zipapp 的 `assets/`。
- `init_hugo_env/install_hugo.py`：由 `py-scaffold-kit` 拼装的单文件环境安装脚本（通过配方 `embed_data` 内嵌 `install_hugo.json`，无 sidecar）。**不要手改**；业务积木、配方与文案在 `assets/installer-src/install_hugo/`，通用积木规则归 `py-scaffold-kit`。
- `site/`：写入 `.web/` 的 `hugo.yaml.tpl`、`layouts/`、`assets/` 与 `gitignore`。
- `common/`：写入仓库根目录的 `deploy.config.example.toml`、`sync.config.example.toml`、`.syncignore` 与 `.syncprotect`。
- `vault/`、`mode-docs/`、`mode-code/`：文档库与两种根目录模式的模板；`*.tpl` 中的 `{{UPPER_SNAKE}}` 占位符由 `init_project.py` 渲染，`{{ .Title }}` 等 Hugo 模板语法保持原样。

修改模板或安装器配方后运行：

```bash
# 改了 assets/installer-src/ 时先重新拼装（自动调用 py-scaffold-kit 并校验分支纯度）
python <skill-dir>/scripts/build_installer.py

uv run --project <skill-dir> pytest
uv run --project <skill-dir> ruff check <skill-dir>/scripts <skill-dir>/tests
```
