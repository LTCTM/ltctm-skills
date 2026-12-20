# 增量构建与时间判断

`scripts/recipe_build.py` 提供基于**内容指纹哈希**（主判断）与**微秒级 mtime**（辅助判断/条件复制）的增量重拼工具。它属于构建期工具，不属于 `kit/` 运行时积木，也不会被拼进生成脚本；具体项目的配方发现、数据文件同步、chmod 等约定仍留在项目自己的构建脚本里。

## 判断规则

- `mtime_us(path)`：返回整数微秒的修改时间（`st_mtime_ns // 1000`）；文件不存在或无法 stat 时返回 `0`。截断到微秒，避免不同文件系统纳秒精度差异导致误判。
- `file_digest(path)`：用 BLAKE2b（128 位）分块计算单个文件的快速内容摘要。
- `is_stale(inputs, outputs)`：仅按微秒 mtime 的通用兜底判断：`outputs` 为空、任意输出不存在，或最早输出的 mtime 早于最新输入的 mtime（`min(outputs) < max(inputs)`）时返回 `True`；时间相等视为不过期。
- `copy_if_newer(source, target)`：仅当目标不存在或按微秒 mtime 比源旧时复制（保留 mtime），用于把 JSON 等旁路数据同步到产物目录。

### 配方的哈希判断（`recipe_is_stale`）

1. 任意输出不存在（或 `outputs` 为空）→ 需要重建。
2. 读取构建戳（stamp JSON）；戳缺失、损坏或版本不符 → 需要重建（保证正确性，首次使用会重建一次）。
3. 对比戳中记录与当前所有输入、输出的**路径集合、文件大小和内容摘要**：
   - 全部一致 → 不过期，即使 mtime 被 Git 检出、复制或时钟偏差改乱也跳过重建；
   - 只要输入内容变了（即使改了内容又保留原 mtime/大小）或输出被改动 → 需要重建；
   - 文件集合变化（新增/删除输入或输出）→ 需要重建。
4. 构建成功（`build_recipe`）后重新写入构建戳，记录每个文件的 `size`、`mtime_us` 与 `digest`；`mtime_us` 仅作诊断信息，不参与哈希相等判断。
5. `--force` 直接跳过多余判断强制重建，并刷新构建戳。

构建戳默认存放在系统临时目录的 `py-scaffold-kit-build/`，文件名为 `<配方目录名>-<配方绝对路径哈希>.json`。项目可用 `stamp_dir` / `--stamp-dir` 指定项目内部目录中的子目录（内部目录默认 `.cache/`，可以按项目约定改成任意路径，例如通过 `PROJECT_INTERNAL_DIR` 配置或由构建脚本自行定义，并写进 `.gitignore`）；本仓库的 `build_scaffolds.py` 默认使用 `.cache/scaffold-build/`。

配方通用输入由 `recipe_inputs()` 解析：

- 配方 `recipe.json` 本身；
- 积木根目录下的 `scripts/assemble.py`；
- 配方 `manifest` 指向的清单（默认 `manifest.json`，相对积木根目录）；
- 积木根目录下全部 `kit/*.pyfrag`；
- 配方 `skill_sources`（相对积木根目录，可省略 `.pyfrag` 后缀）；
- 配方 `sources`（相对配方目录，可省略 `.pyfrag` 后缀）；
- 配方 `sidecars`（相对配方目录的 Markdown 等独立文档/数据文件）；
- 调用方通过 `extra_inputs` 传入的项目专属输入，例如单工具 JSON、公共 JSON 或额外数据文件。

输出由 `recipe_outputs()` 按配方 `outputs` 解析（相对配方目录）。项目构建脚本负责决定哪些额外文件算输入，避免把项目数据约定硬编码进 skill。

## 接口与命令行

```python
from recipe_build import build_recipe, copy_if_newer, file_digest, is_stale, mtime_us, recipe_inputs, recipe_outputs, recipe_is_stale, recipe_stamp_path

extra = [tool_json, common_json]
build_recipe(recipe_path, extra_inputs=extra, force=False, stamp_dir=cache_dir)  # 需要重建时返回 True
```

也可直接执行：

```bash
python scripts/recipe_build.py --recipe path/to/recipe.json [--force] [--extra-input path ...] [--stamp-dir dir]
```

积木根目录固定按当前脚本位置解析（`scripts/` 的上一级）：skill 内为 skill 根目录，vendored 后为项目的 `.scripts/scaffold-kit/`，其下固定使用 `scripts/assemble.py`、`manifest.json` 与 `kit/*.pyfrag`，不提供目录覆盖参数。

## 固化到项目

`vendor.py` 会把 `recipe_build.py` 和 `assemble.py`、`check_blocks.py` 一起复制到目标项目的 `<target>/scripts/` 目录。项目构建脚本从本地副本导入或调用即可：

```python
# 项目构建脚本中，从 vendored 副本加载 recipe_build
from recipe_build import build_recipe, copy_if_newer
```

项目不要直接依赖 skill 目录路径；更新 skill 后重新执行 `vendor.py`，同步更新项目内的本地副本。

## 注意事项

- 内容摘要始终会重新计算，确保“内容改了但 mtime 没变”或“mtime 变了但内容没改”都不会误判。
- 构建戳缺失或损坏时按需要重建处理，不会带着旧产物继续运行。
- 多输出配方中任意输出缺失、内容变化或时间兜底判断落后都会重建，避免部分产物不同步。
- 额外输入如果可能不存在，由项目脚本先判断再传入；不存在的额外输入不要加入列表。若配方声明的输入缺失，哈希判断会把缺失视为需要重建，拼装器随后会报明确的 source not found 错误。
- 构建完成后的数据复制、权限设置和清理仍由项目构建脚本处理，`recipe_build.py` 不接管项目布局。
