# 拼装规则与配方格式

## 受管块格式

积木源文件中的块用一对标记包住，标记行必须独占一行：

```python
# >>> SCAFFOLD example.block >>>
def example() -> int:
    return 1


# <<< SCAFFOLD example.block <<<
```

- 积木与项目业务块的源文件统一使用 `.pyfrag` 后缀，表示它是受管代码片段而不是可独立运行的模块；Pylance 不会把片段当成独立 Python 模块检查，项目 Ruff 只对 `.pyfrag` 做格式化、不做 lint 检查。
- 块 id 使用小写点分名（`net.download`、`ui.console`）。
- 同一个源文件可以放多个块，但 id 不能重复；同一文件至少放两个块。
- 块外的内容（文件说明、辅助注释）不会被拼装器收入生成物。
- 块内可以直接写顶层 `import` / `from ... import`；拼装器会把这些语句从块体抽走、去重并按“纯 import 在前、`from` 在后”排序后统一放到生成文件头部。
- 条件 import（例如 `if IS_WINDOWS: import winreg`）和函数内部 import 不会被抽走，保留在原位置。

## manifest.json

`manifest.json` 登记 skill 内通用积木：

```json
{
  "format": 1,
  "name": "py-scaffold-kit",
  "rules": {
    "block_markers": ["# >>> SCAFFOLD <id> >>>", "# <<< SCAFFOLD <id> <<<"],
    "machine_branch": "Computation only: no CJK characters and no print() calls; emit symbolic events and return JSON-friendly values or integer exit codes.",
    "human_branch": "Output boundary only: render symbolic codes and JSON details as human-readable text, console display, CLI help, and interactive prompts."
  },
  "blocks": {
    "core.errors": {
      "file": "kit/machine_core.pyfrag",
      "branch": "machine",
      "requires": [],
      "summary": "..."
    }
  }
}
```

- `branch`：`machine` 或 `human`。
- `requires`：该块依赖的其它块 id。
- `file`：相对 skill 根目录的积木文件路径。

## 配方 recipe.json

配方可以放在任何项目目录里（路径相对配方文件解析），结构如下：

```json
{
  "header": "#!/usr/bin/env python3\n\"\"\"example script.\"\"\"",
  "manifest": "manifest.json",
  "skill_sources": [
    "kit/machine_core",
    "kit/human_messages"
  ],
  "sources": [
    "machine",
    "human"
  ],
  "sidecars": [
    "prompt.md"
  ],
  "embed_data": [
    "messages.json"
  ],
  "requires": {
    "business.example.machine": ["core.errors", "core.events", "core.platform"],
    "business.example.human.branch": "human",
    "business.example.human": ["ui.catalog", "ui.console", "ui.window", "ui.cli", "business.example.machine"]
  },
  "blocks": [
    "core.errors",
    "core.events",
    "core.platform",
    "business.example.machine",
    "ui.catalog",
    "ui.progress",
    "ui.console",
    "ui.window",
    "ui.cli",
    "business.example.human"
  ],
  "outputs": ["../example.py"]
}
```

字段说明：

- `header`：放在 `from __future__ import annotations` 之前的文件头（shebang 与模块 docstring）。
- `manifest`：相对 skill 根目录（或项目内 vendored 积木根目录）的 manifest 路径，通常就是 `"manifest.json"`。配方里**不写**项目到 skill 目录的相对路径，skill 可以安装在任意位置。
- `skill_sources`：相对 skill 根目录（或项目内 vendored 积木根目录）的通用积木文件路径，如 `kit/machine_core`；可写精确路径或省略 `.pyfrag` 后缀。
- `sources`：相对配方文件所在目录的项目业务积木文件，如 `machine`；同样可省略 `.pyfrag` 后缀。项目业务块与通用积木一样用 `# >>> SCAFFOLD ... >>>` 标记。
- `sidecars`（可选）：相对配方目录的独立文件列表，用于小项目自带的 Markdown 提示词、说明文档、模板或其它非 Python 文本/数据文件；不是受管块，不参与 `assemble.py` 拼装。项目构建脚本负责把它们复制到生成物旁边并随 pyz 打包，运行时用 `ui.data` 的 `load_text()` / `load_data()` 从脚本同目录或 pyz 压缩包读取。
- `embed_data`（可选）：相对配方目录的 JSON 对象文件列表。拼装时以文件名（basename）为键写入生成物头部的 `_EMBEDDED_DATA` 常量；`ui.data` 的 `load_data(filename)` 优先返回内嵌对象，未命中时再读 pyz 压缩包或脚本同目录文件。适合只分发单个 `.py` 文件、不希望旁边再带 JSON sidecar 的脚本；源文案仍维护在 JSON 中，不要内联进 `.pyfrag`。
- `requires`：补充 manifest 之外的依赖；`<block>.branch` 指定项目块分支（`"human"` 才进人机分支，默认机器分支）。
- `blocks`：按拼装顺序列出选中的块 id；依赖缺失或顺序错误会直接报错。
- `outputs`：相对配方文件所在目录的生成路径列表，保留完整文件名（如 `.py`），可以一次写多份相同内容。

## 拼装器行为

`scripts/assemble.py --recipe <recipe.json>`：

1. 读取所有 `sources`，抽取块并检查 id 唯一。
2. 校验每个块的依赖都已选择，且依赖出现在它前面。
3. 对每个块用 AST 识别顶层 `import` / `from ... import`，从块体移除并按模块合并、去重：
   - `import a` / `import a as x` 形式排序后输出；
   - `from m import a, b` 按模块合并后输出。
4. 按分支分组：机器块全部在前，人机块全部在后，中间只有 `# ===== MACHINE BRANCH =====` 与 `# ===== HUMAN BRANCH =====` 两个分段标题；每个块前输出 `# --- generic: <block_id> ---`（来自 `skill_sources` 的通用积木）或 `# --- script: <block_id> ---`（来自 `sources` 的脚本自有块），不输出 SCAFFOLD 标记或来源文件注释。
5. 去掉块首尾空行，块间保留两行空行，确保生成物可直接交给 `ruff format --check`。
6. 写入全部 `outputs`。

也可以用单文件模式：

```bash
python scripts/assemble.py \
  --manifest manifest.json \
  --source kit/machine_core.pyfrag \
  --block core.errors \
  --block core.events \
  --output out.py
```

## 增量构建辅助

`scripts/recipe_build.py` 提供基于内容哈希（BLAKE2b 快速摘要）与微秒级 mtime 辅助判断配方是否过期、写入构建戳、条件复制旁路数据，以及调用拼装器的通用辅助；项目构建脚本可从 vendored 副本导入它，或通过命令行运行。项目专属输入（如数据 JSON）用 `extra_inputs` / `--extra-input` 传入，构建戳可用 `stamp_dir` / `--stamp-dir` 放到项目缓存目录。完整规则见 [incremental-build.md](incremental-build.md)。

## 校验器行为

`scripts/check_blocks.py [generated.py ...]` 检查：

- manifest 中每个块都能在对应文件找到，且没有重复 id；
- manifest 中所有 `machine` 分支块不含中日韩文字与全角标点、不调用 `print()`；
- manifest 里的依赖 id 存在；
- 每个传入的生成脚本同时含机器分支与人机分支标记，机器分支不含上述字符与 `print()`，人机分支非空。

机器分支的“无输出”指不直接打印人类文本；需要告知人机分支时通过 `emit(...)` 发事件，由人机分支的 `ui.catalog` 渲染。

大段消息目录、错误文案与 `Cli.epilog` 内容放进项目 JSON 数据文件，用 `ui.data` 的 `load_data()` 读取；独立提示词等文本文件用 `load_text()` 读取；生成脚本可以同时从脚本同目录或 pyz 压缩包内取到这些文件。Python 人机块只保留加载、合并与少量结构代码。

## 运行时数据流

```text
业务机器逻辑
   │  emit(level, code, **data) / make_progress(...) / 返回 Decision 等结构 / 抛 KitError
   ▼
活动 Reporter（由 entrypoint 注入，测试可注入 CollectingReporter）
   │  输出末端：ConsoleReporter 按 CATALOG / ERRORS 渲染
   ▼
终端
```

- `set_runtime(reporter, progress_factory)` 由人机 `entrypoint(main)` 调用；未设置时默认 `NullReporter` / `NullProgress`，便于测试不产生任何输出。
- 错误路径：人机 `entrypoint` 捕获 `ManualStep` → 0、`KitError` → 1、`KeyboardInterrupt` → 130；未知异常原样抛出带堆栈，属于 bug。
- 进度路径：`ui.progress` 在非 TTY 自动静默。

## 新增或修改积木的步骤

1. 在 `kit/*.pyfrag` 的目标文件里按标记格式添加/修改块；机器块只用标准库、无人类文本。
2. 在 `manifest.json` 登记或更新 `file` / `branch` / `requires` / `summary`。
3. 在项目配方中选入新块并调整顺序；项目业务块同样写进项目的积木文件并在 `requires` 声明依赖。
4. 运行 skill 测试：
   ```bash
   uv run pytest -q
   ```
5. 重新拼装项目生成物，并对生成脚本运行：
   ```bash
   python scripts/check_blocks.py path/to/generated.py
   ```
6. 运行生成脚本的 `--help`、`--version`、只读模式与项目测试。改完积木后不要手改生成物。

## 代码嵌套规范

`with` / `try` / `for` / `if` 合计深度以 3 层为常态；少数确有必要可以到 4 层，但要在函数定义上方写注释说明原因；超过 4 层必须拆成独立小函数。拼装不会改变嵌套深度，因此需要在积木源文件和项目业务块里保持这个约束。

循环与条件遵守 `docs/README.md` 的规则：集合生成优先推导式/生成器表达式，查找与判断用 `next` / `any` / `all`，两层展平、笛卡尔积或分组优先 `itertools`，只有副作用、提前退出、异常处理或复杂状态机才保留显式 `for`；循环内用 `continue` 守卫，推导式或条件中用海象运算符 `:=` 绑定中间值，避免重复计算。排序只在最终输出末端做（如生成文件 import 顺序、报告/快照/错误列表），配方块顺序和候选源优先级等语义顺序不得排序。
