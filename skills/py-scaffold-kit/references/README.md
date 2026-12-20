# py-scaffold-kit 内部说明

本文档面向维护和使用这套脚手架系统的人，说明 skill 内部由哪些部分组成、脚手架系统本身怎样工作。更细的积木清单、拼装规则、增量构建与机器调用契约分别见 [blocks.md](blocks.md)、[assembly.md](assembly.md)、[incremental-build.md](incremental-build.md) 和 [cli.md](cli.md)。

## 这套系统解决什么问题

它把写独立 Python 脚本时反复需要的环境能力拆成受管积木块，由 agent 按具体业务选择积木、补充业务块、写一份配方，再拼装成一个自包含的单文件脚本。

生成物有两个硬性特点：

1. **计算与输出末端分段。** 脚本只有一条执行流，不是两条分立路径：机器段完成全部计算（判断、下载、安装、校验），全程只流转符号 code、JSON 数据与数字；人类段只在输出末端把这些 code 与细节渲染成中文等人类文本，负责消息目录、控制台显示、命令行帮助和交互提示。
2. **按业务生成，不把生成机器的环境写死。** 平台、架构、下载器是否存在等都在目标脚本运行时探测。

skill 本身是 uv 项目，可以带测试和辅助脚本；只有 `kit/` 下的积木代码限制为只用 Python 标准库，因为它会被直接拼进用户的独立单文件脚本。

## 目录结构

```text
py-scaffold-kit/
  SKILL.md                  # agent 使用入口
  manifest.json             # 积木注册表：所属文件、分支、依赖、摘要
  pyproject.toml / uv.lock  # skill 自己的测试与 lint 环境
  kit/                      # 通用积木池，每个 .pyfrag 文件含多个受管块
    machine_core.pyfrag         # 异常、结果、事件、平台、路径、版本、子进程
    machine_net.pyfrag          # HTTP、校验、归档、下载器、7-Zip
    machine_release.pyfrag      # 版本缓存、回退、GitHub release
    machine_install.pyfrag      # 安装形态与判定、环境写入、MSI
    machine_config.pyfrag       # TOML/JSON 配置、npm/bun 全局包、Git for Windows
    human_messages.pyfrag       # 符号 code 到人类文本的目录、交互提示
    human_console.pyfrag        # 终端 spinner、控制台 reporter
    human_entry.pyfrag          # 人机入口、CLI 参数辅助
  scripts/
    assemble.py             # 按配方抽块、统一管理 import、输出单文件（机器 JSON 接口）
    check_blocks.py         # 校验 manifest 与机器分支纯度（机器 JSON 接口）
    recipe_build.py         # 按内容哈希与微秒 mtime 增量重拼配方、构建戳与条件复制辅助
    vendor.py               # 把运行时子集复制到项目目录（机器 JSON 接口）
  tests/
    test_kit.py             # 积木纯度、清单、拼装与校验测试
  references/               # 本目录：中文系统说明
```

## 固化到项目

项目的 build 不能假设 skill 已安装。用 `scripts/vendor.py --target <project>/.scripts/scaffold-kit` 把 `kit/`、`manifest.json`、`scripts/assemble.py`、`scripts/check_blocks.py`、`scripts/recipe_build.py` 复制进项目。构建时使用这份本地副本；它和 skill 目录结构一致，所以配方里的 `skill_sources` / `manifest` 仍然相对“积木根目录”。更新 skill 后重新 vendor 即可。增量构建与时间判断规则见 [incremental-build.md](incremental-build.md)。

## 一个脚本是怎样拼出来的

```text
kit/*.pyfrag 通用积木 + 项目业务块
          │
          ▼  (由 recipe.json 指定选块、依赖、顺序、输出)
     assemble.py
          │  1. 读取 `# >>> SCAFFOLD <id> >>>` 块
          │  2. 检查依赖存在且顺序正确
          │  3. 用 AST 抽出每个块顶层的 import
          │  4. 合并、去重、排序后统一放到文件头
          │  5. 去掉块标记，按机器分支 / 人机分支输出，每块前标注通用/脚本
          ▼
   目标单文件脚本
          │
          ▼
   check_blocks.py
      校验 manifest 完整性、机器块无中文输出与 print()、
      生成脚本的机器分支同样纯净。
```

生成文件的结构固定为：

```python
#!/usr/bin/env python3
"""脚本说明。"""

from __future__ import annotations

# 统一收集并去重后的 import

# ===== MACHINE BRANCH =====
# --- generic: core.errors ---
# --- script: business.example.machine ---
# 所有机器逻辑：符号化事件、结构化返回值、KitError / ManualStep

# ===== HUMAN BRANCH =====
# --- generic: ui.catalog ---
# --- script: business.example.human ---
# 消息目录、控制台显示、CLI 帮助、交互提示、entrypoint(main)
```

## 机器段与输出末端的接口约定

机器段使用全局运行时事件通道把符号 code 与 JSON 细节交给输出末端：

- `emit(level, code, **data)`：发出一条符号化事件，例如 `emit("warn", "http.failed", url=..., error=...)`。级别由机器侧决定，具体文字由人机分支的消息目录渲染。
- `make_progress(code, **data)`：长操作进度把手，只有 `tick()` / `clear()`；终端 spinner 由人机分支提供。
- `KitError(code, **details)`：可预期失败，携带符号 code 与 JSON 可序列化细节；由人机入口映射为退出码 1。
- `ManualStep(code, **details)`：需要人工操作，不是错误；由人机入口打印后按退出码 0 结束。
- 测试或 agent 可把 `CollectingReporter` 设为活动 reporter，直接拿到事件序列，不经过任何人类文本。

人类段只在输出末端负责：

- `ui.catalog`：`CATALOG` / `ERRORS` / `LEVEL_PREFIX` 与 `configure_catalog(...)`，把 code 映射成人类文本。
- `ui.progress` / `ui.console`：终端 spinner、把事件渲染为带前缀的文本。
- `ui.window`：`entrypoint(main)`，统一设置运行时并映射退出码。
- `ui.cli`：`argparse` 公共开关、帮助尾部与程序名约定。
- 项目业务块中的人机块：配置具体消息目录、帮助文案、业务入口 `main()`。

## 积木与项目的边界

- `kit/` 只放通用能力，不绑定任何具体项目、软件、URL 或业务命名。
- 具体项目的业务常量、软件发布规格、业务判断与编排写成项目自己的机器块与人机块，放在项目自己的目录里。
- 配方文件只声明选哪些块、依赖关系、头部说明与输出路径。`skill_sources` 与 `manifest` 相对 skill 根目录书写，`sources` 与 `outputs` 相对配方文件书写，配方里不出现项目到 skill 目录的相对路径。`skill_sources` / `sources` 可省略 `.pyfrag` 后缀，解析时先查精确路径，再补 `.pyfrag`；`manifest` / `outputs` 保持完整文件名。项目业务块也要用同样的 `# >>> SCAFFOLD <id> >>>` 标记，并可在配方的 `requires` 里声明依赖与分支。
- 生成物不要手改：改积木或配方后重新拼装。
- **小项目可以自带 Markdown 等独立文档**：提示词、说明文档、模板等非 Python 文件放在项目自己的目录里，并在配方 `sidecars` 中列出相对路径；它们不是受管块，不参与拼装。项目构建脚本把这些 sidecar 文件复制到生成脚本旁边并打进 pyz，运行时用 `ui.data` 的 `load_text()` 读取文本、`load_data()` 读取 JSON。不要把大段 Markdown 提示词内联进 Python 块或 JSON 字符串。

## 代码规范

- 机器段只用 Python 标准库，只处理符号 code、JSON 数据与数字，不含人类语言文本，不调用 `print()`。
- 控制流嵌套以 3 层为常态：`with` / `try` / `for` / `if` 合计深度不超过 3；个别确有必要到 4 层时，在函数定义上方写注释说明原因；超过 4 层必须拆成小函数。
- 循环与条件（`for` / `if` 组合）写法，`kit/*.pyfrag`、`scripts/`、测试与生成脚本统一遵守：
  - 生成列表、集合、字典时优先用推导式或生成器表达式，不写 `result = []; for ...: if ...: result.append(...)`。
  - 查找首个匹配用 `next((... for ... if ...), default)`，存在性/全称判断用 `any(...)` / `all(...)`；不手写 `found` 标志或 `for ... if ...: break`。
  - 两层循环做展平、笛卡尔积、分桶/分组时优先用 `itertools.chain.from_iterable`、`product`、`groupby`（分组前先排序）等标准库工具；只读嵌套迭代可以按需保留，但避免 `for -> if -> for` 深层组合。
  - 只有需要副作用（写盘、打印、发事件、调用外部命令）、提前退出、异常处理或复杂状态机时才保留显式 `for`；循环内先写 `if ...: continue` 守卫，主体不要再套多层 `if`，超过两层分支拆成小函数。
  - 推导式或条件表达式里需要复用中间值时用海象运算符 `:=`（如 `if (match := RE.search(line)):`、`[item for ... if (value := f(...)) is not None]`），避免重复计算或多写一层循环；不要为了用而用。
  - `itertools` 等标准库导入放在块内顶层，由拼装器统一抽到生成文件头部；机器块仍然只允许标准库、无人类语言输出。
  - 排序只在需要稳定输出的末端做：CLI 报告、JSON 快照、生成文件里的 import 与错误/警告列表等；不要在中间步骤到处排序，也不要打乱语义顺序（配方块顺序、候选源/镜像优先级、交互选项顺序）。最终输出前一次性 `sorted(...)`；集合（set）无序，只有输出时才排序。
- 人类段在输出末端可以包含任意人类语言与界面代码，不参与计算与判定；需要多语言时在消息目录层解决。
- 生成物里 import 统一在文件头：块内顶层的 `import` / `from ... import` 会被抽走并合并；条件 import（例如 `if IS_WINDOWS: import winreg`）与函数内 import 保持原位。
