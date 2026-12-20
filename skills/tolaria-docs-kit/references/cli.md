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

## 典型调用流程

```bash
# 1. 初始化新项目（机器读取 stdout JSON 判断 ok / files）
python <skill-dir>/scripts/init_project.py ./my-wiki --mode docs --title "我的文档"

# 2. 首次安装站点工具（单文件脚本，无需先同步 .scripts 环境）
uv run --no-project python ./my-wiki/.init_hugo_env/install_hugo.py ./my-wiki/.web

# 3. 同步 .scripts 环境并构建
uv run --project ./my-wiki/.scripts ./my-wiki/.scripts/build_diagrams.py --check
uv run --project ./my-wiki/.scripts ./my-wiki/.scripts/wiki_build.py --strict

# 4. 需要部署时配置 deploy.config.toml，然后：
uv run --project ./my-wiki/.scripts ./my-wiki/.scripts/deploy_hugo.py --site-dir .web
```

agent 遇到失败时按 `error.kind` 与 `error.code` 分支处理：`conflict/files_exist` 读取 `error.files` 后决定是否 `--force`；`verify/*` 读取 `error.errors` / `error.warnings` 修正笔记、d2 源或配置；`error/d2_missing` 先运行 `install_hugo.py`；`error/output_missing` 先执行站点构建；`usage/bad_args` 修正参数。

## 维护约束

- 修改 `scripts/` 下的 CLI 时同步更新本页、`SKILL.md`、`references/build-and-deploy.md` 与测试断言，保持三处一致。
- `assets/templates/scripts/` 下的脚本会写入目标项目，改动后需运行本 skill 的 pytest（含在临时目录实际生成项目并跑 `wiki_build` / `build_diagrams` 的测试）与 `ruff check`。
- 本 skill 不引用宿主项目路径；需要定位 `py-scaffold-kit` 时用 `--scaffold-kit` 或 `PY_SCAFFOLD_KIT`。
