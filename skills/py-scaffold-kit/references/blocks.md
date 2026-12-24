# 积木清单与职责

`manifest.json` 是积木注册表；每个块位于 `kit/*.pyfrag` 中，以 `# >>> SCAFFOLD <id> >>>` 与 `# <<< SCAFFOLD <id> <<<` 包住。每个积木文件至少包含两个受管块。

机器分支与人机交互分支是同一条执行流的前后两段代码，不是两条分立路径：机器分支完成全部计算，只流转符号 code、JSON 数据与数字；人机交互分支只在输出末端把符号 code 与细节渲染成人类文本。

## 机器分支积木

### machine_core.pyfrag

| 块 | 依赖 | 内容 |
| --- | --- | --- |
| `core.errors` | 无 | `KitError` / `ManualStep`：符号 code + JSON 细节，`__str__` 输出机器可读的 `code {json}`。 |
| `core.result` | 无 | `Status` 与 `Outcome`：机器入口返回值的轻量结构。 |
| `core.events` | 无 | `Event`、`Reporter`、`NullReporter`、`CollectingReporter`、`Progress`、`NullProgress`、`set_runtime`、`emit`、`make_progress`。 |
| `core.platform` | `core.errors` | 运行时探测 `Os` / `Arch` / `Platform`，导出 `PLATFORM`、`IS_WINDOWS`、`IS_MACOS`；不支持架构时抛 `platform.unsupported_arch`。 |
| `core.paths` | `core.platform` | `LOCAL_BIN`、`APP_DATA`、`LTCTM_HOME`、`STAGING_DIR`、`VERSION_CACHE_FILE`、超时常量。 |
| `core.version` | `core.errors` | `parse_version`、`normalize_version`；错误 code 为 `version.empty` / `version.invalid`。 |
| `core.process` | `core.errors`、`core.events`、`core.paths` | `run_long_command`（输出折叠、进度、超时/失败错误）、`Process.run` / `version_text` / `run_lenient` / `locate`。`Process.run` 支持 `stdin_text`；当前 Reporter 声明 `owns_stdout`（如 `JsonReporter`）时，非 `capture` 的子进程输出会被折叠并作为 `process.output` 事件发出（尾部 4000 字符），不污染 stdout 事件流。 |
| `core.retry` | `core.errors`、`core.events` | `first_success(attempts)`：依次尝试 `(label, action)`，成功返回标签，失败发 `retry.failed` 并最终抛 `retry.all_failed`。 |
| `core.deferred` | `core.errors`、`core.events`、`core.paths`、`core.process` | `Deferred`：后台任务队列，`start(name, argv, timeout)` / `drain()` / `abandon()`，事件为 `deferred.*`。 |

### machine_net.pyfrag

| 块 | 依赖 | 内容 |
| --- | --- | --- |
| `net.http` | `core.errors`、`core.events`、`core.paths` | `http_get_text` / `http_get_json`，按候选地址顺序尝试，失败发 `http.failed` 或返回 `None`。 |
| `net.verify` | `core.errors`、`core.events`、`core.process`、`core.paths` | `sha256_file`、`verify_digest`、`verify_size`、`Gpg` 验签类。 |
| `net.archive` | `core.errors` | `extract_member`：从 zip / tar 中按文件名取单个成员，失败抛 `archive.*`。 |
| `net.download` | `core.*`、`net.http`、`net.verify`、`net.archive`、`release.cache`、`release.github` | `Aria2Tool`、`ARIA2_NEXT` / `ARIA2C`、`Download`、`Downloader.fetch` / `fetch_all`；运行时探测 aria2-next / aria2c，缺失时按平台自动安装，失败回退 urllib 单流，下载先落暂存区再提交。 |
| `net.sevenzip` | `core.*`、`net.download`、`release.github` | `SevenZip`：项目自己的 `7za` 三件套与系统 `7z` 两个概念；提供 `extract` / `ensure_local` / `extract_7z`。 |

### machine_release.pyfrag

| 块 | 依赖 | 内容 |
| --- | --- | --- |
| `release.cache` | `core.errors`、`core.events`、`core.paths` | `VersionKey`、`Fallback`、`VersionCache`：SQLite 版本缓存（WAL、busy_timeout）、TTL、过期沿用与回退事件。 |
| `release.github` | `core.errors`、`core.events`、`core.paths`、`net.http`、`release.cache` | `MirrorMode`、`GitHubMirror`、`GitHub`（镜像优先、API 列表兜底、token、资产选择）、声明式 `GitHubAsset`。 |

### machine_install.pyfrag

| 块 | 依赖 | 内容 |
| --- | --- | --- |
| `install.model` | `core.errors`、`core.platform`、`core.process`、`core.version` | `InstallForm`、`InstallScope`、`PackageForm`、`VersionPolicy`、`InstallAction`、`ForeignPolicy`、`Decision`、`Software`（完整性、版本探测、版本记号、副本来源判定）。 |
| `install.updater` | `core.errors`、`core.events`、`core.platform` | `SelfUpdate`、`SelfUpdater.install`：把当前脚本复制到目标目录并生成带命令名的跨平台启动包装器（`.cmd` / shell），不负责业务侧判定。 |
| `install.env` | `core.errors`、`core.events`、`core.platform`、`core.process`、`core.paths` | Windows 用户级 PATH / 环境变量、shell 受管块、`has_msvc`、`install_msi`；无中文输出，事件为 `env.*` / `shell.*` / `msvc.*` / `install.*`。 |

### machine_config.pyfrag

| 块 | 依赖 | 内容 |
| --- | --- | --- |
| `config.files` | `core.errors`、`core.events` | TOML 顶层字符串读写、JSON 对象读写、`update_json_config`、`ConfigChange`、`ConfigFile`（读现状 → 判断 → 写 → 复核）。 |
| `config.js_packages` | `core.errors`、`core.events`、`core.process` | `JsPackages`：npm / bun 全局根目录、已装检测、卸载、冲突处理（确认与拒绝通过回调注入，不耦合交互）。 |
| `config.git_windows` | `core.*`、`net.download`、`net.sevenzip`、`release.cache`、`release.github`、`install.model`、`install.env` | `GitForWindows`：标准 Git 优先，缺失时安装 PortableGit 并写指定环境变量。 |

## 人机交互分支积木

### human_messages.pyfrag

| 块 | 依赖 | 内容 |
| --- | --- | --- |
| `ui.data` | 无 | `load_data(filename)` / `load_text(filename)`：优先从当前 pyz 压缩包读取，其次读脚本同目录的 JSON 数据文件或 UTF-8 文本文件。 |
| `ui.catalog` | 无 | `CATALOG`、`ERRORS`、`LEVEL_PREFIX`、`configure_catalog`、`render_code`、`render_event`、`render_failure`；支持 `component:` / `reason:` / `action:` / `mode:` / `stage:` 子映射与 `argv_text` / `urls_text`。默认文本为英文，项目块可覆盖成目标语言。 |
| `ui.interaction` | 无 | `confirm_yes`、`choose`：终端交互提示，EOF 有确定行为。 |

### human_console.pyfrag

| 块 | 依赖 | 内容 |
| --- | --- | --- |
| `ui.progress` | `ui.catalog` | `Spinner`（TTY 才绘制）、显示宽度截断、`_console_progress`。 |
| `ui.console` | `ui.catalog`、`ui.progress` | `ConsoleReporter`：把事件渲染成带级别前缀的文本，提供 `progress` 工厂。 |
| `ui.json` | `core.events` | `JsonReporter`（`owns_stdout = True`）：事件逐行输出为 stdout NDJSON（`{"type":"event","level","code","data"}`）；`failure` / `manual` / `cancelled` 终结对象输出到 stderr；`use_json_output()` 切换运行时，`json_output_active()` 查询状态。供 `--json` 机器输出模式使用。 |

### human_entry.pyfrag

| 块 | 依赖 | 内容 |
| --- | --- | --- |
| `ui.window` | `core.events`、`ui.catalog`、`ui.progress`、`ui.console` | `entrypoint(main)`：安装控制台运行时，把 `KitError` → 1、`ManualStep` → 0、`KeyboardInterrupt` → 130；当前 Reporter 提供同名方法时把 `failure` / `manual` / `cancelled` 终结状态委托给它（如 `JsonReporter` 输出 JSON 终结对象）。 |
| `ui.cli` | `core.errors`、`core.version` | `Cli`：`program_name`（含 `ltctm-install` 预留前缀）、`parser`、`add_common`（`--json`，`--check` / `--dry-run` 互斥，`--own` / `--yes` / `--force`）、`add_form_argument`、`tool_versions`、`epilog`；标签可通过 `Cli.LABELS` 覆盖。 |

## 依赖与拼装顺序

`assemble.py` 用 `manifest.json` 的 `requires` 校验：被选块必须包含全部依赖，且依赖在块列表里排在前面。`manifest.json` 只登记通用积木；项目业务块在配方的 `requires` 里补充依赖，`<block>.branch` 为 `"human"` 时归入人机分支，否则默认是机器分支。

## 块内代码约定

- 机器块顶层只用标准库 import；拼装器会把这些 import 抽走并统一合并。
- 条件 import 与函数内 import 不会被抽走，保留在块体原位。
- 块内不要依赖文件外的顶层变量；块与块之间只通过导出名字协作。
- 不在机器块里写中文、不调用 `print()`；只发事件、返值或抛符号错误。
