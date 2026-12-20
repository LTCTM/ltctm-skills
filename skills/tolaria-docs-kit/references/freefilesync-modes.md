# FreeFileSync 同步模式与示例

本 skill 的 `sync_build.py --sync-variant` / `--mirror` 对应 FreeFileSync 最常用的三种同步模式：**Update（默认）**、**Mirror（镜像）**、**Two-way（双向）**。三种模式都受过滤器约束：`.gitignore` / `.syncignore` 排除的文件不参与同步，`.syncprotect` 保护的文件不会被覆盖或删除（在 `.ffs_batch` 里进入全局 `<Exclude>`）。XML 与过滤器细节见 [freefilesync-compat.md](freefilesync-compat.md)。

## 贯穿全文的例子

假设**本地（左侧）**准备发送的 `files/` 里有：

```text
a.py                               # 内容已更新为 v2
c.py                               # 新增文件
.venv/...                          # 本地虚拟环境（.gitignore 排除）
app/sensitive_api_config.json      # 本地测试端点 {"endpoint": "http://localhost:8000"}（.syncprotect 保护）
```

**目标端（右侧，另一台 Windows 电脑或项目目录）**原有：

```text
a.py                               # 旧版 v1
b.py                               # 历史遗留文件，已经不需要
.venv/keep.txt                     # 目标端自己的虚拟环境
output/app.exe                     # 目标端构建产物（.gitignore 排除）
app/sensitive_api_config.json      # 目标端生产配置 {"endpoint": "https://prod.example.com"}
```

`.gitignore` 中写 `.venv/`、`output/`，`.syncprotect` 中写 `app/sensitive_api_config.json`。

## Update（更新，默认）

- 命令：`sync_build.py --mode archive`（或者 `--sync-variant update`）；FreeFileSync GUI 中对应 **Update**。
- 行为：只把左侧新增或修改的文件复制到右侧；**右侧多出来的文件保留不动**。
- 套用上面的例子：
  - `a.py`：v1 被覆盖为 v2。
  - `c.py`：新增到右侧。
  - `b.py`：右侧独有，**保留**（Update 不删除目标端文件）。
  - `.venv/`、`output/`：被 `.gitignore` 排除，完全不动。
  - `app/sensitive_api_config.json`：被 `.syncprotect` 保护，右侧仍是生产端点。
- 适用：只做增量分发，不希望同步动作删除目标端任何文件。
- 备注：`sync_build.py` 的 SSH / `apply` 引擎在 Update 模式下会额外按 `.sync-build-files` 清单清理「上次同步过、本次被删除或新增排除」的受管文件；`b.py` 这种从未受管、目标端本来就有的文件不会被清理。

## Mirror（镜像，`--mirror`）

- 命令：`sync_build.py --mode archive --mirror`（或 `--sync-variant mirror`）；FreeFileSync GUI 中对应 **Mirror**。
- 行为：在过滤器允许的范围内，让右侧成为左侧的精确副本——右侧独有的文件会被删除。
- 套用上面的例子：
  - `a.py`：更新为 v2。
  - `c.py`：新增到右侧。
  - `b.py`：右侧独有且未被忽略/保护，**被删除**。
  - `.venv/`、`output/`：仍被 `.gitignore` 排除，**不会删除**。
  - `app/sensitive_api_config.json`：仍被 `.syncprotect` 保护，**既不覆盖也不删除**。
- 删除策略：`--deletion-policy` 可选
  - `recycle-bin`（`--mode archive` 默认）：Windows 上移入回收站，误删可恢复。
  - `permanent`（`--mode ssh` 默认）：直接删除。
  - `versioning` + `--versioning-folder <目录>`：移入版本备份目录，保留时间戳历史。
- 适用：目标端需要清理已废弃的 `b.py` 等文件、保持与本地源码一致。执行前可先用 `--dry-run` 查看计划中的 `deleted` 列表。

## Two-way（双向）

- 命令：`sync_build.py --mode archive --sync-variant two-way`；FreeFileSync GUI 中对应 **Two way**。
- 行为：两侧都会生成 `sync.ffs_db` 记录上次同步状态，根据数据库对比双方的新增/修改/删除并**双向传播**；如果两侧都修改了同一个文件，FreeFileSync 会标记冲突，需要人工处理。
- 套用上面的例子：
  - 本地 `a.py` 更新会同步到右侧；同时如果右侧用户新建了 `notes.md` 或修改了某个非保护、非忽略文件，也会反向同步回左侧。
  - 若两侧同时改了 `README.md`，会出现冲突，不会静默覆盖。
  - 首次同步还没有 `sync.ffs_db`，FreeFileSync 只能按当前文件差异做基础合并。
- 适用：两台都在编辑的开发机之间互相同步。Linux 构建服务器一般用 Update 或 Mirror，不建议 Two-way，避免服务器上的临时文件反向进入本地。
- 注意：双向模式下两侧都要用同一套过滤器排除 `.venv/`、`output/` 等生成物，否则目标端这类目录可能被当作「右侧独有文件」尝试反向同步。

## 其它相关选项

- `--compare content|time-size|size`：默认 `content` 按文件内容比较（同长度同秒的修改也能识别，适合源码）；`time-size` 更快但依赖时间戳；`size` 只比大小。
- `--mirror` 是 `--sync-variant mirror` 的快捷方式。
- `--dry-run`：只输出计划 JSON（含 `files`、`excluded`、`protected`、`skipped_protected`；`--mode apply --dry-run` 还会列出 `deleted`），不写压缩包/不改目标目录。
- 在 FreeFileSync GUI 中打开 `.ffs_gui` 后，可以在同步设置下拉框里临时切换 Update / Mirror / Two-way / Custom，点 Synchronize 前能预览左右差异（包括将被删除的 `b.py`）。
