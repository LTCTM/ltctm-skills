# 脚本机器接口与共享全局约定

本页说明 `scripts/` 下四个脚本的命令行契约、错误码、退出码，以及生成脚本会复用的机器级全局数据约定。脚本只面向机器 / agent 调用：不交互、不读终端输入、不输出彩色文本或表格；人类可读内容留在生成脚本的 human 分支与 `references/` 文档中。

## 总则

- **stdout**：一次调用输出一行 JSON 对象，字段包含 `schema_version`（当前为 `1`）与 `ok`。成功时 `ok: true`，并附带该命令的结果字段。
- **stderr**：出错时输出一行 JSON 错误对象，不输出中文散文或 traceback（未预期的 Python 异常除外）：

  ```json
  {"schema_version": 1, "ok": false, "error": {"kind": "error", "code": "unknown_blocks", "message": "unknown blocks: demo.missing", "blocks": ["demo.missing"]}}
  ```

  `kind` 是稳定分类：`usage`（命令行用法）、`verify`（校验未通过）、`error`（运行时失败）。`code` 是短英文错误码，见下方错误码表。
- **退出码**：`0` 成功；`1` 运行时或校验失败；`2` 命令行用法错误（由 `argparse` 或参数组合校验触发，`argparse` 失败同样输出 JSON 错误到 stderr）；`130` 被中断。
- **`--help`**：使用标准 `argparse` 帮助文本，列出参数、枚举值与默认值；帮助是唯一不走 JSON 的 stdout 输出。
- **控制流**：脚本函数只使用 JSON 友好值（`dict` / `list` / `str` / `int` / `bool` / `null`）与短英文 code，不拼人类语言句子。`assemble.py` 的可预期错误抛 `ScaffoldError(code, message, **details)`；命令行入口捕获后映射为 stderr JSON 与退出码 `1`。

## 脚本一览

| 脚本 | 用途 | 是否随 `vendor.py` 复制到项目 |
| --- | --- | --- |
| `scripts/assemble.py` | 按配方或单文件参数抽块、统一管理 import、生成脚本 | 是 |
| `scripts/check_blocks.py` | 校验 manifest、机器块纯洁度与生成脚本分支 | 是 |
| `scripts/recipe_build.py` | 按内容哈希与微秒 mtime 增量重拼配方、维护构建戳 | 是 |
| `scripts/vendor.py` | 把运行时子集复制进项目目录 | 否 |

### `assemble.py`

两种调用方式，二者互斥：

```bash
# 配方模式：按 recipe.json 生成全部 outputs
uv run python scripts/assemble.py --recipe path/to/recipe.json

# 单文件模式：直接指定积木源、块顺序与输出文件
uv run python scripts/assemble.py --source kit/machine_core --block core.errors --block core.events --output out.py
```

| 参数 | 说明 |
| --- | --- |
| `--recipe PATH` | JSON 配方路径；`skill_sources` / `manifest` 相对 skill 根，`sources` / `sidecars` / `embed_data` / `outputs` 相对配方目录 |
| `--source PATH` | 单文件模式可重复传入的积木源文件；省略后缀时自动补 `.pyfrag` |
| `--block ID` | 单文件模式按拼装顺序排列的块 id，可重复 |
| `--manifest PATH` | 单文件模式可选 manifest，用于分支与依赖检查 |
| `--header TEXT` | 放在文件头、`from __future__ import annotations` 之前的说明文本 |
| `--output PATH` | 单文件模式输出路径 |

成功输出：

```json
{"schema_version": 1, "ok": true, "outputs": ["C:\\work\\out.py"]}
```

配方模式会同时写入配方声明的一个或多个 `outputs`；配方中的 `embed_data` 会把 JSON 对象内嵌为 `_EMBEDDED_DATA` 常量，生成的单文件不依赖 sidecar JSON。

### `check_blocks.py`

```bash
uv run python scripts/check_blocks.py [--manifest PATH] [generated.py ...]
```

检查 manifest 中每个块的文件存在、块存在且唯一、机器块不含 CJK 字符且不调用 `print()`；传入生成脚本时还会检查机器分支 / 人类分支标记、机器分支纯洁度与人类分支非空。

成功输出：

```json
{"schema_version": 1, "ok": true, "manifest": ".../manifest.json", "blocks": 29, "scripts": 2}
```

校验失败时 stderr 输出 `kind: "verify"`、`code: "block_errors"`，`error.errors` 是错误字符串列表，退出码 `1`。

### `recipe_build.py`

```bash
uv run python scripts/recipe_build.py --recipe path/to/recipe.json [--extra-input PATH ...] [--stamp-dir DIR] [--force]
```

| 参数 | 说明 |
| --- | --- |
| `--recipe PATH` | 必填，配方路径 |
| `--extra-input PATH` | 项目专属额外输入文件，可重复；参与内容指纹与构建戳 |
| `--stamp-dir DIR` | 构建戳目录，默认系统临时目录下的 `py-scaffold-kit-build/`；项目构建建议放进项目内部目录（如 `<internal>/scaffold-build/`） |
| `--force` | 忽略构建戳强制重拼 |

成功输出（`built: false` 表示输入未变、本次跳过）：

```json
{"schema_version": 1, "ok": true, "built": true, "recipe": "C:\\work\\recipe.json"}
```

内部通过子进程调用 `assemble.py --recipe`；成功时捕获其 JSON 输出，失败时抛出带 stderr 文本的 `RuntimeError`，命令行入口输出 `code: "build_failed"` 并退出 `1`。

可导入函数（供项目构建脚本直接调用，避免重复实现增量判断）：

- `build_recipe(recipe_path, *, extra_inputs=(), force=False, stamp_dir=None) -> bool`
- `recipe_is_stale(recipe_path, *, extra_inputs=(), stamp_dir=None) -> bool`
- `recipe_inputs(recipe_path, *, extra_inputs=()) -> list[Path]`
- `recipe_outputs(recipe_path) -> list[Path]`
- `recipe_stamp_path(recipe_path, stamp_dir=None) -> Path`
- `is_stale(inputs, outputs) -> bool`、`copy_if_newer(source, target) -> bool`
- `mtime_us(path) -> int`、`file_digest(path) -> str`

### `vendor.py`

```bash
uv run python scripts/vendor.py --target <project>/.scripts/scaffold-kit
```

复制 `kit/*.pyfrag`、`manifest.json`、`scripts/assemble.py`、`scripts/check_blocks.py`、`scripts/recipe_build.py` 和一份说明 `README.md` 到目标目录；返回复制文件列表。

```json
{"schema_version": 1, "ok": true, "target": "C:\\work\\.scripts\\scaffold-kit", "files": ["README.md", "kit/human_console.pyfrag", "scripts/assemble.py"]}
```

## 错误码表

| `code` | 所属脚本 | 含义 |
| --- | --- | --- |
| `bad_args` | 全部 | 命令行用法错误，退出码 `2` |
| `nested_block` | `assemble.py` | 块标记嵌套 |
| `mismatched_block` | `assemble.py` | 块结束标记与开始标记不匹配 |
| `duplicate_block` | `assemble.py` | 同一文件或不同源文件中块 id 重复 |
| `unterminated_block` | `assemble.py` | 块缺少结束标记 |
| `source_not_found` | `assemble.py` | 配方或命令行声明的积木源不存在 |
| `embed_data_invalid` | `assemble.py` | `embed_data` 指向的文件无法读取或不是合法 JSON |
| `embed_data_not_object` | `assemble.py` | `embed_data` 的 JSON 根节点不是对象 |
| `unknown_blocks` | `assemble.py` | 配方选用了不存在的块 id |
| `missing_requires` | `assemble.py` | 块依赖的块未被选中 |
| `dependency_order` | `assemble.py` | 依赖块必须排在引用它的块之前 |
| `no_machine_blocks` | `assemble.py` | 配方没有任何机器分支块 |
| `io_error` | `assemble.py` | 读写文件等 I/O 或 JSON 解析错误 |
| `check_failed` | `check_blocks.py` | 读取 manifest / 脚本时出错 |
| `block_errors` | `check_blocks.py` | 纯洁度或 manifest 校验未通过（`kind: "verify"`） |
| `build_failed` | `recipe_build.py` | 子进程拼装失败或配方读取失败 |
| `vendor_failed` | `vendor.py` | 复制运行时子集失败 |

## 共享全局数据

多个 skill 与生成脚本共享同一份机器级工具和缓存，不在各 skill 内另建私有目录。这些约定由 `kit/machine_core.pyfrag` 的 `core.paths` 块定义为唯一事实来源：

| 数据 | 位置 / 环境变量 | 说明 |
| --- | --- | --- |
| 共享可执行文件目录 | `LOCAL_BIN`：`~/.local/bin`（Windows 为 `%USERPROFILE%\.local\bin`） | `net.download` 在这里查找 / 自动引导安装 `aria2-next`、`aria2c`；其他脚本复用同一份下载器，不各自重复安装 |
| 应用数据根 | `APP_DATA`：Windows `%APPDATA%`，Linux/macOS `~/.local/share` | 机器级持久数据根目录 |
| `LTCTM` 共享数据目录 | `LTCTM_HOME = APP_DATA / "LTCTM-softwares"` | 版本缓存等跨项目共享数据 |
| 版本缓存 SQLite | `VERSION_CACHE_FILE = LTCTM_HOME / "version-cache.sqlite"` | `release.cache` 的 WAL SQLite 缓存；所有需要版本查询 / 回退的脚本共用 |
| 下载暂存目录 | `STAGING_DIR = LTCTM_HOME / "temp"` | 下载先落到暂存目录，校验通过后原子提交，避免半截文件污染目标位置 |
| 安装版记号文件 | 安装目标旁的 `.ltctm-<name>.version` | 记录某个受管软件 / 工具的已安装版本；Updatable 与自更新用它判断 |
| GitHub 镜像 / 代理 | `GITHUB_MIRROR`、`CLASH_PROXY` 等环境变量 | 各 skill 访问 GitHub 时复用同一套变量与回退顺序 |
| 项目内部目录 | `PROJECT_INTERNAL_DIR`，默认 `<project>/.cache`（相对路径按项目根解析） | 只放**当前项目**可丢弃的数据：构建戳 `scaffold-build/`、本地脚手架源、取证缓存 `evidence/` 等；不要放机器级共享数据 |

区分原则：

- **机器级**（`~/.local/bin`、`LTCTM-softwares`、`version-cache.sqlite`、`STAGING_DIR`）跨项目复用，升级一次所有项目受益；由 `core.paths` 解析，不依赖宿主仓库目录。
- **项目级**（`PROJECT_INTERNAL_DIR`）随项目仓库迁移或丢弃，通过环境变量配置，不在代码里嗅探 `.cache` / `cache` 等目录名。
- 生成脚本的 `human` 分支负责把 code 与 details 渲染成中文提示；`machine` 分支与 `scripts/` 本身始终只流转 JSON 与短英文 code。

## 典型流程与 JSON 交互

```bash
# 1. 拼装配方（增量）
uv run python scripts/recipe_build.py --recipe recipes/install_demo/recipe.json --stamp-dir .cache/scaffold-build

# 2. 校验生成物
uv run python scripts/check_blocks.py dist/install_demo.py

# 3. 把运行时子集固化到项目
uv run python scripts/vendor.py --target .scripts/scaffold-kit
```

agent 读取 stdout 时按 `schema_version` 与 `ok` 判断结果；失败时读取 stderr 的 `error.code` 决定是修正参数（`bad_args` / `unknown_blocks` / `dependency_order` / `missing_requires`）、补齐文件（`source_not_found` / `embed_data_invalid`），还是修复块内容（`block_errors`）。不要把 stdout / stderr 当作只有人类能读的日志来解析。
