---
name: py-scaffold-kit
description: 用受管积木块拼装自包含 Python 脚本：计算过程只处理符号 code、JSON 数据与数字，仅在输出末端把结果渲染成面向人类的中文提示。写安装器、下载器、引导脚本、CLI 工具或自动化脚本时使用：按业务选择积木、补充业务积木、写配方并生成单文件脚本，让平台、架构、下载器可用性等都在运行时判断，生成物 import 统一，并用注释区分通用积木与脚本自有功能。
---

# py-scaffold-kit

一套受管代码块积木库加拼装器。按具体业务选择需要的积木，写项目自己的业务积木，再用一份配方拼装成一个可读、自包含、import 统一管理的单文件 Python 脚本。

版本号以 `pyproject.toml` 的 `version` 为准。

内部结构、全部积木清单、拼装规则、增量构建与机器调用契约见 [references/README.md](references/README.md)、[references/blocks.md](references/blocks.md)、[references/assembly.md](references/assembly.md)、[references/incremental-build.md](references/incremental-build.md)、[references/cli.md](references/cli.md)（中文）。

## 什么时候用

- 目标是独立脚本或单文件工具，不依赖安装成包。
- 脚本必须在运行时判断操作系统、CPU 架构、下载器是否可用、安装到哪、版本是否满足，而不是写死生成脚本那台机器的环境。
- 计算逻辑希望可复用、可测试，人类可读文本集中在输出末端，便于单独替换或多语言。
- 多个脚本共享下载、校验、解包、GitHub 查询、版本缓存、配置修改、CLI 约定等基础能力。

## 一条流程，两段代码

生成脚本只有一条执行流，不是“机器走一条路径、人类走另一条路径”。同一份脚本按职责分为前后两段代码：

```python
# ===== MACHINE BRANCH =====
# 计算主体：探测、下载、判定、编排；只流转符号 code、JSON 数据与数字

# ===== HUMAN BRANCH =====
# 输出末端：把符号 code 渲染成中文提示，负责消息目录、控制台显示、CLI 帮助与交互
```

从输入到输出，数据沿同一条链路单向流动：

```text
CLI 参数 / JSON 数据（JSON、int、符号 code）
    → 机器段计算（全程只处理简单数据，不拼人类句子）
    → emit / Outcome / KitError（符号 code + JSON 细节）
    → 人类段在输出末端渲染成中文提示与帮助文本
    → 终端输出与 int 退出码
```

机器段（`machine`）规则：

- 从输入到结果只使用简单数据：符号 code（`str`）、JSON 可序列化细节（`dict` / `list` / `str` / `int` / `bool` / `None`）、布尔值、路径与数字退出码。
- 不写人类语言输出，不调用 `print()`；过程与结果用符号 code 表达，例如 `download.url_failed`、`verify.digest_mismatch`、`component.installed`。
- 返回结构化值（`Decision`、`Outcome`、布尔值、路径、数字退出码），或抛 `KitError(code, **details)` / `ManualStep(code, **details)`。
- 用 `emit(level, code, **data)` 和 `Reporter` 报告过程；怎样显示由输出末端决定。
- 用提供的积木在运行时探测平台、架构与可选工具，不把生成机器的环境写死。
- 只用 Python 标准库；积木里不 import 第三方库。

人类段（`human`）规则：

- 只在准备输出时把符号 code 与 JSON 细节转换成人类可读文本（如中文提示），不参与计算与判定。
- 所有人类可读文本、翻译、控制台渲染、`argparse` 帮助与交互提示都放在这里；大段文案放进项目 JSON 或 sidecar 文件，用 `ui.data` 读取。
- 通过 `ui.catalog`（`CATALOG`、`ERRORS`、`LEVEL_PREFIX`）和项目自己的消息块把符号 code 映射成文本。
- 用 `ui.progress` / `ui.console` / `ui.window` 显示，用 `entrypoint(main)` 把 `KitError`、`ManualStep`、`KeyboardInterrupt` 映射为数字退出码。
- 人类文本的语言与排版可随项目改变，但机器侧的符号 code 与 JSON 字段保持稳定。

skill 自身是 uv 项目，测试与辅助脚本可以用第三方依赖（由 `pyproject.toml` 管理）；只有 `kit/` 下的积木代码限制为标准库。

## 积木格式

积木放在 `kit/*.pyfrag`，每个文件至少包含两个受管块。`.pyfrag` 表示这是受管代码片段而不是可独立运行的 Python 模块：

```python
# >>> SCAFFOLD core.errors >>>
class KitError(Exception): ...


# <<< SCAFFOLD core.errors <<<
```

- 块 id 使用稳定的点分名（`net.download`、`install.model`、`ui.console`）。
- `manifest.json` 登记每个块的文件、分支（`machine` 或 `human`）、依赖 `requires` 与摘要。
- `scripts/assemble.py` 按配方抽块；块内顶层的 import 会被抽走，统一合并去重后放到生成文件头部。
- 项目业务块放在项目自己的目录里，用同样的块标记，并加入配方。

## 可用积木

机器段（计算主体）：

| 块 | 用途 |
| --- | --- |
| `core.errors` | `KitError` / `ManualStep`：符号 code 与 JSON 细节。 |
| `core.result` | `Status` 与 `Outcome` 返回值。 |
| `core.events` | `Event`、`Reporter`、`CollectingReporter`、进度协议与运行时钩子。 |
| `core.platform` | 运行时识别操作系统与架构（`Platform`、`Os`、`Arch`、`PLATFORM`、`IS_WINDOWS`）。 |
| `core.paths` | 本地 bin、应用数据、暂存目录、缓存文件与超时常量。 |
| `core.version` | 版本解析与规范化。 |
| `core.process` | 子进程执行、长命令输出折叠、可执行文件查找；机器输出模式下把子进程输出折叠为 `process.output` 事件。 |
| `core.retry` | `first_success`：按顺序尝试多个来源，全部失败时抛符号错误。 |
| `core.deferred` | `Deferred`：后台任务队列，`start` 立即返回，末尾 `drain` 统一等待，`abandon` 中途收掉。 |
| `net.http` | HTTP 文本/JSON 获取与候选地址回退。 |
| `net.verify` | SHA-256、文件大小与 GPG 校验。 |
| `net.archive` | 从 zip/tar 中取单个成员。 |
| `net.download` | 批量下载器：运行时选择 aria2 / aria2-next（缺失自动安装）并回退 urllib。 |
| `net.sevenzip` | 本地 `7za` 安装与系统 `7z` 兜底。 |
| `release.cache` | SQLite 版本缓存（WAL、busy_timeout）、结构化 key 与回退规格。 |
| `release.github` | GitHub 镜像、release API、资产选择与声明式 `GitHubAsset`。 |
| `install.model` | 安装形态、作用域、包形态、版本策略、副本来源策略、`Software.assess` → `Decision`。 |
| `install.updater` | 复制当前安装脚本并生成带命令名的自更新包装器（`uv-self-update` / `claude-update` / `opencode-upgrade` 等）。 |
| `install.env` | Windows 用户环境、shell 受管块、MSVC 检测、MSI。 |
| `config.files` | TOML/JSON 读取修改复核与 `ConfigFile`。 |
| `config.js_packages` | npm/bun 全局包查找、卸载与冲突处理。 |
| `config.git_windows` | 标准 Git 探测与 PortableGit 安装。 |

人类段（输出末端）：

| 块 | 用途 |
| --- | --- |
| `ui.catalog` | 符号 code → 人类文本目录与渲染函数。 |
| `ui.interaction` | 是/否与自由输入终端提示。 |
| `ui.progress` | 终端 spinner 与显示宽度截断。 |
| `ui.console` | 实现 `Reporter` 的控制台输出器。 |
| `ui.json` | `JsonReporter`：事件流逐行输出为 stdout NDJSON，终结对象（`error` / `manual` / `cancelled`）输出到 stderr；`use_json_output()` 切换运行时，`json_output_active()` 查询状态。 |
| `ui.window` | 输出末端入口 `entrypoint(main)`：安装控制台运行时、映射数字退出码；当前 Reporter 提供 `failure` / `manual` / `cancelled` 时把终结状态委托给它（机器输出模式）。 |
| `ui.data` | `load_data()` / `load_text()`：从 pyz 压缩包或脚本旁边读取 JSON 数据或 UTF-8 文本文件。 |
| `ui.cli` | `argparse` 辅助、公共开关与帮助尾部拼装。 |

## 工作流程

1. **按业务选积木。** 通常从 `core.errors`、`core.events`、`core.platform`、`core.process` 开始；需要下载就加 `net.download`，需要 GitHub release 就加 `release.github` / `release.cache`，需要安装判定就加 `install.model`，需要人机交互就加 `ui.*`。
2. **写业务积木。**
   - 机器业务块写项目常量、发布规格、业务判断与编排；全程只处理符号 code、JSON 数据与数字，只发符号事件、返回结构化值或退出码，不写人类文本、不调用 `print()`。
   - 人类业务块在输出末端用 `ui.data` 的 `load_data()` 读取 JSON 文案，配置 `CATALOG` / `ERRORS` / `LEVEL_PREFIX` / `Cli.LABELS` / `Cli.epilog`，构建参数解析，并写 `main()` 调用机器入口、把结果交给 `entrypoint` 输出。大段消息与帮助文本不要内联在 Python 块里。
3. **写配方 JSON。** 列出 `skill_sources`（相对 skill 根目录）、`manifest`（相对 skill 根目录，通常 `"manifest.json"`）、`sources`（相对配方目录的项目积木）、可选 `sidecars`（相对配方目录的 Markdown 等独立文本/数据文件）、有序 `blocks`、项目业务块的 `requires` 与分支、`header` 与 `outputs`。配方里的积木源路径可以省略 `.pyfrag` 后缀，拼装器会按 `.pyfrag` 解析；`manifest` 与 `outputs` 写完整文件名。配方里不要写项目到 skill 目录的相对路径。
4. **拼装。**
   ```bash
   uv run python scripts/assemble.py --recipe path/to/recipe.json
   ```
   拼装器统一收集并去重 import，去掉块标记，在每个块前输出 `# --- generic: <id> ---`（通用积木）或 `# --- script: <id> ---`（脚本自有块），输出普通单文件脚本。
5. **校验。**
   ```bash
   uv run python scripts/check_blocks.py path/to/generated.py
   ```
   校验 manifest 完整性、机器块与生成脚本机器分支不含中日韩文字与全角标点、不调用 `print()`。
6. **测试生成脚本** 的 `--help`、`--version`、只读模式与项目测试。要改行为就改积木与配方再重新生成，不手改生成物。

## 新增积木

1. 在 `kit/*.pyfrag` 中用 `# >>> SCAFFOLD <id> >>>` 与 `# <<< SCAFFOLD <id> <<<` 添加块；机器块只用标准库、只处理 JSON 与数字等简单数据、无人类文本。
2. 在 `manifest.json` 登记 `file`、`branch`、`requires` 与 `summary`。
3. 运行 skill 测试与 `scripts/check_blocks.py`；机器块必须保持无人类文本与无 `print()`。
4. 遵守控制流与循环规范：`with` / `try` / `for` / `if` 合计深度以 3 层为常态，少数确有必要可到 4 层并在函数上方写注释说明原因，超过 4 层必须拆分；生成集合优先推导式/生成器表达式，查找与判断用 `next` / `any` / `all`，两层展平或分组优先 `itertools`，只有副作用、提前退出或复杂状态机才保留显式 `for`；用海象运算符 `:=` 绑定中间值避免重复计算；排序只在需要稳定输出的末端做，不要到处排序或打乱配方/候选源等语义顺序。完整规则见 `references/README.md` 代码规范。

## 固化到项目

项目的构建不应该依赖 skill 是否安装。把运行所需的最小副本复制到项目内：

```bash
python scripts/vendor.py --target <project>/.scripts/scaffold-kit
```

复制内容是 `kit/*.pyfrag`、`manifest.json`、`scripts/assemble.py`、`scripts/check_blocks.py`、`scripts/recipe_build.py`。项目的 build 使用这份本地副本；配方里的 `skill_sources` / `manifest` 相对本地副本根目录，`sources` / `outputs` 相对配方目录。需要按内容指纹哈希（辅以微秒 mtime）增量重拼时，项目构建脚本从本地 `scripts/recipe_build.py` 导入 `build_recipe` / `is_stale` / `copy_if_newer`，或调用它的命令行；项目专属输入通过 `extra_inputs` / `--extra-input` 传入，构建戳可用 `stamp_dir` / `--stamp-dir` 放进项目缓存目录。更新 skill 后重新执行 vendor，不要手改项目内副本。

## 项目相关内容留在 skill 之外

skill 只认识积木、分支、配方与拼装器。具体业务名称、软件地址、版本兜底、人类文案、输出路径与项目目录布局都写在目标项目的业务块与配方里，不写进 skill 说明或 `kit/`。
