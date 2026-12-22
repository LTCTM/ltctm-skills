# 机器调用契约与完整命令参考

本页面向需要由 agent / 构建脚本调用本 skill 的读者，集中说明 `scripts/` 下的 skill 入口脚本，以及模板生成到目标项目 `.scripts/` 的构建脚本的命令、JSON 输出、错误码与退出码。命令背后的转换规则、渲染器契约与部署流程见 [architecture.md](architecture.md)、[renderers.md](renderers.md) 与 [build-and-deploy.md](build-and-deploy.md)。

## 总则

1. **stdout 只输出机器可解析数据**：默认一次调用输出一个 JSON 对象，包含 `schema_version`（当前为 `1`）与 `ok`。唯一的非 JSON stdout 例外是 `--help`（英文帮助文本）与 `deploy_hugo.py` 不产生文档载荷（部署结果也是 JSON）。
2. **stderr 只输出 JSON 错误或日志**：
   - 错误对象：

     ```json
     {"schema_version": 1, "ok": false, "error": {"kind": "conflict", "code": "files_exist", "message": "target files already exist", "files": [".../README.md"]}}
     ```

     `kind` 取 `usage`、`conflict`、`verify`、`error`；`code` 是短英文错误码；附加字段（`files`、`errors`、`warnings`、`exit_code`）只在该错误需要时出现。
   - 日志行（`web-evidence` 等其他 skill 的经验同样适用）是每行一个 JSON 对象。
3. **退出码**：`0` 成功；`1` 运行时、冲突或校验失败；`2` 命令行用法错误（`argparse` 失败也输出 JSON 错误到 stderr）；`130` 被中断。
4. **控制流只用 JSON 友好值与短英文字符串**：脚本内部异常、返回码与错误类别不夹杂中文；中文只留在 `references/` 文档、模板生成的笔记与 `install_hugo.py` 的人类输出分支中。
5. **不交互**：不读 stdin、不提问、不等待确认；覆盖已有文件由 `init_project.py --force` 显式确认。

## skill 入口脚本

### `scripts/init_project.py`

初始化 Tolaria + Hugo（Hextra）项目骨架，仅用 Python 标准库，支持 `docs` 与 `code` 两种模式。

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `target` | 是 | 目标项目目录（位置参数） |
| `--mode docs\|code` | 是 | `docs`：vault 在仓库根目录；`code`：`app/` + `docs-vault/` |
| `--name NAME` | 否 | kebab-case 项目名；默认从目录名推导，无法推导时要求显式传入 |
| `--title TITLE` | 否 | 站点与首页标题，默认取目录名 |
| `--description TEXT` | 否 | 站点描述 |
| `--repo-url URL` | 否 | 站点导航栏的仓库链接 |
| `--force` | 否 | 覆盖已存在的目标文件（默认遇到冲突整体中止、不写任何内容） |

成功输出：

```json
{"schema_version": 1, "ok": true, "mode": "docs", "target": "C:\\work\\my-wiki", "count": 42, "files": ["C:\\work\\my-wiki\\README.md", "..."]}
```

错误：

| `kind` | `code` | 触发条件 |
| --- | --- | --- |
| `conflict` | `files_exist` | 目标文件已存在且未传 `--force`；`error.files` 列出冲突路径，未写入任何内容 |
| `usage` | `bad_args` | 参数非法或缺少 `--mode` |
| `error` | `init_failed` | 无法推导项目名、模板占位符缺失或写盘失败 |

### `scripts/build_installer.py`

调用 `py-scaffold-kit` 重新拼装 `install_hugo.py` 单文件安装器、校验分支纯度，并同步到模板目录 `assets/templates/init_hugo_env/install_hugo.py`。

| 参数 | 说明 |
| --- | --- |
| `--scaffold-kit DIR` | `py-scaffold-kit` 根目录；默认读 `PY_SCAFFOLD_KIT`，否则用同级 `../py-scaffold-kit` |
| `--force` | 即使配方最新也强制重拼 |

成功输出：

```json
{"schema_version": 1, "ok": true, "updated": true, "path": "C:\\...\\assets\\installer-src\\install_hugo\\install_hugo.py", "relative": "assets/installer-src/install_hugo/install_hugo.py"}
```

`updated: false` 表示模板副本已经与生成物字节一致；尚未写入模板时不标记为更新。

错误：`scaffold_kit_missing`（找不到 `assemble.py` / `manifest.json`）、`block_errors`（`kind: "verify"`，`error.errors` 列出分支纯度错误）、`build_failed`（配方读取、拼装子进程或模板同步失败）、`bad_args`（用法错误）。

## 生成到项目 `.scripts/` 的脚本

以下脚本由 `init_project.py` 写入目标项目 `.scripts/`，在目标项目中作为独立 uv 项目运行；它们同样遵守上面的 JSON / 退出码契约。

### `wiki_build.py`

把 Tolaria vault 转换为静态站内容，默认渲染器为 `hugo`（Hugo + Hextra）。

```bash
uv run --project .scripts .scripts/wiki_build.py --strict [选项]
```

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--repo-root PATH` | 脚本上级目录 | 仓库根（`.web/` 所在处） |
| `--root PATH` | 自动探测 `<repo_root>/docs-vault/`，否则 `<repo_root>` | vault 根 |
| `--target NAME` | `hugo` | 渲染器目标，取值来自 `wiki_builders.BUILDERS` |
| `--site-dir PATH` | 目标默认站点目录（Hugo 为 `.web`） | 站点目录（相对 `--repo-root`） |
| `--out PATH` | `<site-dir>/<CONTENT_SUBDIR>` | 输出目录（相对路径按 `--repo-root` 解析） |
| `--sidebar-order STRATEGY` | `links` | 全站默认排序策略：`links`、`links-interleaved`、`weight`、`title`、`filename`、`date-desc`、`date-asc` |
| `--sidebar-group-order ORDER` | `auto` | 全站默认组序：`auto`、`dirs-first`、`pages-first` |
| `--strict` | 关闭 | 把未解析 wikilink、入口页缺链、非法 `weight` / `sidebar_order`、站点专用 frontmatter 等告警视为失败 |
| `--clean` / `--no-clean` | 默认开启 | 默认先删除旧的生成产物再重建：内容输出目录、附件输出目录，以及渲染器声明的构建输出目录（Hugo：`public`、`resources`；Blume：`dist`、`.blume`、`.blume-verify`）。不会删除站点配置、模板、主题、`bin/` 或 `node_modules/`。`--no-clean` 可跳过清理以保留旧产物（仅适合本地快速预览；旧页面/旧附件可能残留） |

成功输出：

```json
{"schema_version": 1, "ok": true, "target": "hugo", "built": 12, "out": "C:\\work\\.web\\content", "warnings": [], "strict": true, "clean": true}
```

默认转换即清空并重写内容输出与附件输出，并删除 Hugo 的 `public/`、`resources/` 或 Blume 的 `dist/`、`.blume/`、`.blume-verify/` 等旧构建产物；旧页面和旧附件不会残留。若需要保留旧构建产物做本地对比，传 `--no-clean`；此时旧页面、旧附件可能继续留在构建目录中。清理只删除生成物，不改动配置与源文件。

非 `--strict` 模式允许有 `warnings` 且返回 `0`；`--strict` 且有告警时 stderr 输出 `kind: "verify"`、`code: "strict_warnings"`，`error.warnings` 为告警列表，退出码 `1`。找不到任何笔记时输出 `code: "no_notes"`，退出码 `1`。`type: Meta` 的笔记会被跳过，不发布也不参与 `--strict` 子页校验。

### `build_diagrams.py`

增量编译 `diagrams/**/*.d2` 到 `attachments/diagrams/**/*.svg`，写入 `# max-width` 并做源 / 产物 / 附件引用一致性校验。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--repo-root PATH` | 脚本上级目录 | 仓库根（站点 `bin/` 所在处） |
| `--root PATH` | 自动探测 `docs-vault/`，否则 `<repo_root>` | vault 根 |
| `--site-dir PATH` | `.web` | 站点目录（相对 `--repo-root`），用于查找 `<site>/bin/d2(.exe)` |
| `--check` | 关闭 | 只校验，不编译 |

成功输出：

```json
{"schema_version": 1, "ok": true, "diagrams": 5, "check": false}
```

错误：`d2_missing`（存在 `.d2` 源码但站点 bin 与 `PATH` 都找不到 d2）、`d2_failed`（d2 返回非零，`error.exit_code` 保留原始退出码）、`consistency_errors`（`kind: "verify"`，`error.errors` 列出缺 `# max-width`、缺 SVG、SVG 过期、孤儿 SVG、断链引用、未被引用的图等）、`bad_args`。

### `deploy_hugo.py`

把站点构建产物目录打成 tar.gz，经单条 SSH 连接上传并在远端原子切换。

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--site-dir PATH` | `.web` | 站点目录 |
| `--out PATH` | `<site-dir>/public` | 待部署的构建产物目录；非 Hugo 渲染器（如 Blume 的 `.web-blume/dist`）必须显式传入 |
| `--config PATH` | 仓库根 `deploy.config.toml` | 部署配置 TOML |

配置文件字段：`ssh_user`、`host_env`（环境变量名，其值为服务器主机名或 IP）、`remote_base`、`remote_name`。成功输出：

```json
{"schema_version": 1, "ok": true, "deployed": true, "source": "C:\\work\\.web\\public", "target": "deploy@example.com", "remote": "sites/wiki"}
```

错误：`config_invalid`（配置缺失或字段非法）、`host_env_missing`（`host_env` 指向的环境变量为空）、`output_missing`（产物目录不存在或为空，应先运行站点构建）、`ssh_failed`（SSH 返回非零，`error.exit_code` 保留原始退出码）、`bad_args`。

### `sync_build.py`

把未忽略源码推送到 Linux 服务器并在远端构建（默认模式），或打成 **FreeFileSync 14 兼容的同步包**（默认 `tar.gz`）手动发送到另一台电脑。本地 `sync_build.py` + `sync_ffs.py` 运行在 `.scripts` uv 环境中并使用 `lxml` 生成 `.ffs_gui`/`.ffs_batch`；分发给目标机器的单文件 `sync_build.pyz` 由 `sync_bundle.py` 加内嵌 `pathspec` 与 `.scripts/assets/` 模板打包而成（自包含，目标端无需安装第三方包），可直接 `python sync_build.pyz` 运行（支持 `apply` / `apply-bundle` / `extract-resources`）。同步模式与 `b.py` 示例见 [freefilesync-modes.md](freefilesync-modes.md)，XML/过滤器细节与来源见 [freefilesync-compat.md](freefilesync-compat.md)。

```bash
# SSH 远端同步 + 构建（默认 --mode ssh）
uv run --project .scripts .scripts/sync_build.py [选项]

# 打包 FreeFileSync 兼容压缩包（默认 tar.gz；--mirror 为镜像模式，例子见 freefilesync-modes.md）
uv run --project .scripts .scripts/sync_build.py --mode archive [--mirror] [--include-protected] [--out PATH] [--format zip]

# 目标端不装 FreeFileSync 时等价应用压缩包
uv run --project .scripts .scripts/sync_build.py --mode apply --archive PKG.tar.gz --dest DIR [--mirror] [--cmd CMD]
```

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--repo-root PATH` | 脚本上级目录 | 仓库根 |
| `--mode ssh\|archive\|apply\|write-ffs\|extract-resources`（本地 `sync_build.py`） | `ssh` | `ssh`：推送源码并远端构建；`archive`：生成 FreeFileSync 兼容同步包；`apply`：把压缩包应用到本地目录（委托 `sync_bundle.run_apply`）；`write-ffs`：本地用 lxml 写 `.ffs_gui`/`.ffs_batch`/启动脚本；`extract-resources`：自解压内嵌 assets 模板。`sync_build.pyz` 仅支持 `apply`（默认）、`apply-bundle`、`extract-resources` |
| `--config PATH` | `<repo-root>/sync.config.toml` | 同步配置 TOML（`ssh_user`、`host_env`、`remote_base`、`remote_name`、`build_command`、`out`、`exclude`、`protect`、`sync_variant`、`compare`、`deletion_policy`、`versioning_folder`）；`out` 仅 `--mode archive` 使用，`archive` 模式下配置文件不存在也可运行 |
| `--ignore-file PATH` | `<repo-root>/.syncignore` | 额外排除规则文件，纯 `.gitignore` 语法 |
| `--protect-file PATH` | `<repo-root>/.syncprotect` | 防覆盖保护规则文件，纯 `.gitignore` 语法 |
| `--out PATH` | `archive`：`sync.config.toml` 的 `out`，回退 `<repo-root>/<project>-sync.tar.gz`；`write-ffs`/`extract-resources`：`.` | `archive` 输出路径（优先级 `--out` > `sync.config.toml` 的 `out` > 默认值；相对路径按 `--repo-root` 解析）；项目名依次取根 `pyproject.toml`、`app/pyproject.toml` 的 `project.name`，回退目录名 |
| `--format zip\|tar.gz` | 按 `--out` 后缀推断，否则 `tar.gz` | 压缩格式：默认 `tar.gz`（文件多且小更划算）；`.zip` 后缀推断为 `zip`，`.tar.gz` / `.tgz` / `.tar` 推断为 `tar.gz` |
| `--sync-variant update\|mirror\|two-way` / `--mirror` | `update` | FreeFileSync 同步方向：Update 只新增/覆盖不删；Mirror 删除目标端未忽略/未保护的多余文件（`--mirror` 是快捷方式）；Two-way 双向合并（用 `sync.ffs_db`） |
| `--compare content\|time-size\|size` | `content` | FreeFileSync 对比模式；源码同步默认按内容对比 |
| `--deletion-policy recycle-bin\|permanent\|versioning` | `archive`：`recycle-bin`；`ssh`：`permanent` | FreeFileSync 删除策略；`versioning` 需配合 `--versioning-folder` |
| `--include-protected` | 关闭 | `archive` 模式：把 `.syncprotect` 文件也放进 `files/`（手动首次部署用；FreeFileSync 配置里仍保持排除保护） |
| `--exclude PATTERN` / `--protect PATTERN` | 无 | 追加 gitignore 风格规则，可重复传入；与 `.syncignore`、`.syncprotect`、`sync.config.toml` 数组合并 |
| `--ssh-user` / `--host-env` / `--remote-base` / `--remote-name` / `--cmd` | 读 `sync.config.toml` | 覆盖 SSH 登录用户、主机环境变量名、`$HOME` 下远端目录（默认 `builds/<project>`）与远端/目标构建命令（默认 `uv run --project .scripts just build`） |
| `--no-build` / `--stage-only` | 关闭 | `ssh` 模式只同步不构建 / 只上传到 `<remote>.incoming` 并写 FreeFileSync 配置，不修改 `$dest` 也不构建 |
| `--archive PATH` / `--dest PATH` / `--bundle PATH` | 无 | `apply` 的压缩包与目标目录 / `apply-bundle` 的已解压目录与目标目录 |
| `--target PATH` / `--left` / `--right` / `--project` | 无 | `write-ffs`：烘焙字面量源/目标路径到 `.ffs_gui`/`.ffs_batch`（带 `--target` 时不生成启动器脚本） |
| `--no-git` | 关闭 | 不用 `git ls-files`，强制使用内置 `.gitignore` 文件遍历 |
| `--dry-run` | 关闭 | 只输出计划 JSON；不写压缩包、不发起 SSH 连接（也不要求主机环境变量已设置） |

**同步包结构与保护语义**：
- `archive` 压缩包包含：`files/`、`<project>.ffs_gui`、`<project>.ffs_batch`（FreeFileSync 14 `XmlFormat="23"`，`<Filter>` 使用 `<Item>` 子节点且 `<SizeMax Unit="None">0</SizeMax>`）、`apply-sync.cmd`、`apply-sync.sh`（设置 `SYNC_LEFT`/`SYNC_RIGHT` 后调起 FreeFileSync；Windows 默认打开 GUI 供人工预览合并）、`sync_build.pyz`（内嵌 `pathspec` 与 assets 模板的自包含单文件 zipapp，Python 3.11+ 直接 `python sync_build.pyz` 运行）、`.sync-payload.json`、`SYNC-README.md`。
- `.gitignore` / `.syncignore`（以及 `sync.config.toml` 的 `exclude` 与 `--exclude`）普通规则翻译为 FreeFileSync `<Exclude>`（无斜杠加 `*\` 前缀，如 `*.log` → `*\*.log`、`build/` → `*\build\`）；这些规则中的 `!` 反选均按官方手册的双文件夹对例外法生成第二条 `<Pair>`（第一条本地 `<Exclude>` 放普通排除，第二条本地 `<Include>` 放反选模式）；`.syncprotect` 与 `sync.ffs_db`/`sync.ffs_lock` 放全局 `<Exclude>`，所有 Pair 生效。`.syncprotect` / `protect` 只建议写正向保护规则：FreeFileSync 全局 `<Exclude>` 无法表达 `!` 撤保护，出现 `!` 反选时该规则会被忽略并写入 JSON `warnings`（`sync_build` 自身引擎仍按该规则取消保护）。
- `archive` 默认从 `files/` 省略 `.syncprotect` 文件（`skipped_protected` 列出），防止手动解压覆盖目标机配置；传 `--include-protected` 才包含。
- `ssh` / `apply` 使用同一引擎（`.sync-build-files` / `.sync-build-protect` 清单）：目标端已存在的受保护文件绝不覆盖，缺失时首次写入，本地删除受保护文件也不清理远端；默认删除上次受管但本次移除的文件；`--mirror` 再清理目标端未被 `.gitignore`/`.syncignore`/`.syncprotect` 覆盖且不在本次源码中的文件（完整示例见 [freefilesync-modes.md](freefilesync-modes.md)）。SSH 负载与压缩包同构，远端通过 `sync_build.pyz --mode apply-bundle` 执行同一逻辑，服务器无需 `.git`。
- 远端构建日志输出到 stderr，本地 stdout 只输出一行 JSON。

`archive` 成功输出（节选）：

```json
{"schema_version": 1, "ok": true, "mode": "archive", "dry_run": false, "using_git": true, "project": "demo", "sync_variant": "update", "compare": "content", "deletion_policy": "recycle-bin", "count": 242, "bytes": 1254800, "files": ["README.md", "..."], "excluded": ["local_notes.md"], "protected": ["app/sensitive_api_config.json"], "skipped_protected": ["app/sensitive_api_config.json"], "archive": "C:\\work\\demo-sync.tar.gz", "format": "tar.gz", "ffs": {"ffs_gui": "demo.ffs_gui", "ffs_batch": "demo.ffs_batch", "launcher_cmd": "apply-sync.cmd", "launcher_sh": "apply-sync.sh", "readme": "SYNC-README.md", "pyz": "sync_build.pyz"}, "warnings": []}
```

`apply` 成功输出：

```json
{"schema_version": 1, "ok": true, "mode": "apply", "dry_run": false, "dest": "D:\\work\\demo", "build": null, "files": 242, "written": 242, "deleted": ["b.py"], "skipped_protected": [], "mirror": true}
```

错误：`config_invalid`（配置缺失/非法、TOML 解析失败、不安全路径或指向仓库外的符号链接）、`host_env_missing`（`host_env` 指向的环境变量为空）、`python_too_old`（本地 `sync_build.py` 运行在 Python < 3.11，缺标准库 `tomllib`）、`no_files`（应用 `.gitignore` 与 `.syncignore` 后无可同步文件，拒绝执行以防误清远端）、`archive_failed`（压缩包写入失败）、`apply_failed`（解压/校验/落盘失败）、`write_ffs_failed`（生成 FreeFileSync 配置失败）、`extract_failed`（自解压资源失败）、`build_failed`（`--mode apply --cmd` 返回非零，`error.exit_code`）、`ssh_missing`（本机找不到 `ssh`）、`sync_failed`（本地读取/打包源流失败）、`ssh_failed`（SSH 连接或远端同步/构建返回非零，`error.exit_code` 保留原始退出码）、`bad_args`。

## 典型调用流程

```bash
# 1. 初始化新项目（机器读取 stdout JSON 判断 ok / files）
python <skill-dir>/scripts/init_project.py ./my-wiki --mode docs --title "我的文档"

# 2. 首次安装站点工具（单文件脚本，无需先同步 .scripts 环境）
uv run --no-project python ./my-wiki/.init_hugo_env/install_hugo.py ./my-wiki/.web

# 3. 同步 .scripts 环境并构建
uv run --project ./my-wiki/.scripts ./my-wiki/.scripts/build_diagrams.py --check
uv run --project ./my-wiki/.scripts ./my-wiki/.scripts/wiki_build.py --strict

# 4. 需要部署静态产物时配置 deploy.config.toml，然后：
uv run --project ./my-wiki/.scripts ./my-wiki/.scripts/deploy_hugo.py --site-dir .web

# 5. 需要让服务器自己构建源码（或打包 FreeFileSync 兼容压缩包发到另一台电脑）时：
uv run --project ./my-wiki/.scripts ./my-wiki/.scripts/sync_build.py --mode archive --dry-run
uv run --project ./my-wiki/.scripts ./my-wiki/.scripts/sync_build.py --mode archive [--mirror]
# 配置 sync.config.toml 并在服务器上装好工具链后：
uv run --project ./my-wiki/.scripts ./my-wiki/.scripts/sync_build.py --mode ssh [--mirror]
# 另一台 Windows 电脑可直接用自包含的 sync_build.pyz 落盘（也可用 FreeFileSync GUI）：
python ./sync_build.pyz --mode apply --archive ./my-wiki-sync.tar.gz --dest D:\work\my-wiki
```

agent 遇到失败时按 `error.kind` 与 `error.code` 分支处理：`conflict/files_exist` 读取 `error.files` 后决定是否 `--force`；`verify/*` 读取 `error.errors` / `error.warnings` 修正笔记、d2 源或配置；`error/d2_missing` 先运行 `install_hugo.py`；`error/output_missing` 先执行站点构建；`error/config_invalid` / `host_env_missing` 检查 `sync.config.toml` 或 `deploy.config.toml` 与环境变量；`usage/bad_args` 修正参数。

## 维护约束

- 修改 `scripts/` 下的 CLI 时同步更新本页、`SKILL.md`、`references/build-and-deploy.md` 与测试断言，保持三处一致；涉及 FreeFileSync 兼容格式时同步更新 `references/freefilesync-compat.md`。
- `assets/templates/scripts/` 下的脚本（含 `sync_build.py`、`sync_bundle.py`、`sync_ffs.py`）与 `assets/templates/scripts/assets/` 下的运行时资源模板（`.template`）会写入目标项目 `.scripts/`，改动后需运行本 skill 的 pytest（含在临时目录实际生成项目并跑 `wiki_build` / `build_diagrams` / `sync_build` 的测试）与 `ruff check`。
- 本 skill 不引用宿主项目路径；需要定位 `py-scaffold-kit` 时用 `--scaffold-kit` 或 `PY_SCAFFOLD_KIT`。
