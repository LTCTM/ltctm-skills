# FreeFileSync 兼容细节与证据摘要

观察日期：**2026-12-20**。本页只记录 `sync_build.py` / `sync_ffs.py` 依赖的 FreeFileSync 14.x 代码级细节、实测结论和原始来源 URL；面向维护脚本的 agent/开发者，不追求人类阅读体验。Update / Mirror / Two-way 三种同步模式的说明与 `a.py` / `b.py` 示例见 [freefilesync-modes.md](freefilesync-modes.md)。

## 实现位置

- `sync_ffs.py`：本地 uv 环境运行，使用 `lxml.etree` 构造 `.ffs_gui` / `.ffs_batch`（`XmlFormat="23"`），并写启动脚本与 `SYNC-README.md`。
- `sync_bundle.py`：使用 `pathspec.GitIgnoreSpec` 做 gitignore 匹配，其余为标准库；打包 `sync_build.pyz` 时连同 `pathspec` 一起内嵌，目标 Linux/Windows 机器直接 `python sync_build.pyz --mode apply|apply-bundle|extract-resources` 运行，无需安装第三方包。
- `sync_build.py`：本地编排（`--mode ssh|archive|apply|write-ffs|extract-resources`），打包 archive 或经 SSH 推送同一份负载；`--mode ssh` 在服务器端用 `python3`/`python` 执行 `sync_build.pyz --mode apply-bundle`，再跑 `build_command`（服务器不需要 GUI/FreeFileSync，也不需要 `.git`）。
- 运行时资源模板在 `assets/templates/scripts/assets/*.template`，由 `init_project.py` 原样复制到项目 `.scripts/assets/`，并内嵌进 `sync_build.pyz` 的 `assets/`；`.scripts` uv 环境依赖 `pyyaml`、`lxml`、`pathspec`。

## 来源 URL（均为 2026-12-20 观察）

- `official` 手册：
  - `https://freefilesync.org/manual.php?topic=exclude-files` — 过滤器必须匹配至少一个 Include 且不匹配任何 Exclude；项为相对路径；多项用 `|` 或换行分隔；`*` 匹配零或多字符、`?` 匹配单字符、`?*` 匹配一或多字符；匹配大小写不敏感；`:` 仅文件、尾随 `/` 或 `\` 仅目录（匹配目录隐含匹配其全部内容）；前导分隔符锚定根目录；复杂例外用两个同左右目录但不同本地过滤器的 folder pair。
  - `https://freefilesync.org/manual.php?topic=synchronization-settings` — 变体：Two way / Mirror / Update / Custom；Two way 首次同步后生成 `sync.ffs_db` 用于对比上次同步状态；Mirror 让右目录成为左目录精确副本（会删右独有文件）；Update 只新增不删除；Custom 可按对比类别或数据库变更配置。
  - `https://freefilesync.org/manual.php?topic=macros` — 路径可用 `%Macro%` 宏，环境变量也可作宏（如 `%SYNC_LEFT%`）；直接调用 FreeFileSync.exe 时临时环境变量有效。
- `third_party` 文档镜像（FreeFileSync 官方手册的第三方静态镜像，canonical 页面 `https://freefilesync.org/manual.php?topic=command-line`）：
  - `https://documentation.help/FreeFileSync/Command%20Line.html` — `FreeFileSync "job.ffs_batch"` 批处理；返回码 `0/1/2/3`；`.ffs_gui` 直接进 GUI 并开始对比。
- `third_party` 源码镜像（https://github.com/hkneptune/FreeFileSync ，FreeFileSync 官方 GPL 源码镜像，最新提交 Version 14.13 / 2026-10-16）：
  - `https://raw.githubusercontent.com/hkneptune/FreeFileSync/master/FreeFileSync/Source/config.cpp`
  - `https://raw.githubusercontent.com/hkneptune/FreeFileSync/master/FreeFileSync/Source/base/path_filter.cpp`
  - `https://raw.githubusercontent.com/hkneptune/FreeFileSync/master/FreeFileSync/Source/base/structures.cpp`
  - `https://raw.githubusercontent.com/hkneptune/FreeFileSync/master/FreeFileSync/Source/application.cpp`
  - `https://raw.githubusercontent.com/hkneptune/FreeFileSync/master/zenXml/zenxml/cvrt_struc.h`
  - `https://raw.githubusercontent.com/hkneptune/FreeFileSync/master/FreeFileSync/Source/base_tools.cpp`
  - `https://raw.githubusercontent.com/hkneptune/FreeFileSync/master/FreeFileSync/Source/ui/batch_status_handler.cpp`
- 本机 FreeFileSync 14.13：`C:\Program Files\FreeFileSync\FreeFileSync.exe`（文件版本 14.13）；`%APPDATA%\FreeFileSync\LastRun.ffs_gui` 是 14.13 自己保存的 `XmlFormat="23"` 配置样本。

## XML 结构（`XmlFormat="23"`）

根元素：`<FreeFileSync XmlType="GUI|BATCH|GLOBAL" XmlFormat="23">`；批处理用 `XmlType="BATCH"`。以下元素缺一不可（缺 `<GridViewType>` 或 `<Filter>` 子节点会触发 incomplete 警告，批处理遇警告直接失败，实测返回码 4）：

```xml
<?xml version="1.0" encoding="utf-8"?>
<FreeFileSync XmlType="BATCH" XmlFormat="23">
    <Notes>...</Notes>
    <Compare>
        <Variant>Content</Variant> <!-- TimeAndSize | Content | Size；源码同步默认 Content -->
        <Symlinks>Exclude</Symlinks>
        <IgnoreTimeShift/>
    </Compare>
    <Synchronize>
        <!-- Update: LeftOnly=right LeftNewer=right RightNewer=none RightOnly=none -->
        <!-- Mirror: 四项均为 right；Two-way 使用 <Changes><Left Create/Update/Delete="right"/><Right ...="left"/></Changes> -->
        <Differences LeftOnly="right" LeftNewer="right" RightNewer="right" RightOnly="right"/>
        <DeletionPolicy>RecycleBin</DeletionPolicy> <!-- RecycleBin | Permanent | Versioning -->
        <VersioningFolder Style="Replace"/>
    </Synchronize>
    <Filter>
        <Include><Item>*</Item></Include>
        <Exclude>
            <Item>sync.ffs_db</Item>
            <Item>*\*.txt</Item>
            <Item>\app\sensitive_api_config.json</Item>
        </Exclude>
        <SizeMin Unit="None">0</SizeMin>
        <SizeMax Unit="None">0</SizeMax>
        <TimeSpan Type="None">0</TimeSpan>
    </Filter>
    <FolderPairs>
        <Pair>
            <Left>%SYNC_LEFT%</Left>
            <Right>%SYNC_RIGHT%</Right>
        </Pair>
    </FolderPairs>
    <Errors Ignore="false" Retry="0" Delay="5"/>
    <PostSyncCommand Condition="Completion">uv run --project .scripts just build</PostSyncCommand>
    <LogFolder/>
    <EmailNotification Condition="Always"/>
    <GridViewType>Action</GridViewType>
    <Batch>
        <ProgressDialog Minimized="true" AutoClose="true"/>
        <ErrorDialog>Cancel</ErrorDialog>
        <PostSyncAction>None</PostSyncAction>
    </Batch>
</FreeFileSync>
```

代码级注意点：

- `<Filter>` 的 `<Include>` / `<Exclude>` 是 STL 容器序列化结果，子节点标签固定为 `<Item>`，不是纯文本；写成 `<Include>*</Include>` 会被读成空列表（include 为空 → 所有文件都不匹配）。
- `<SizeMin>` / `<SizeMax>` 必须用 `Unit="None"` 且值 `0` 表示不限制；`Unit="Byte"` 时 `SizeMax=0` 会被解析为「最大 0 字节」，过滤掉所有文件（本机实测 `processedItems: 0`）。
- `<Batch>` 无界面运行条件：`ProgressDialog AutoClose="true"` 且 `ErrorDialog` 不为 `Show`（用 `Cancel`）；否则 `allowUserInteraction` 为真会弹窗阻塞。批处理模式 stdout 输出单行 JSON 统计（`syncResult`、`totalItems`、`processedItems`、`errors`、`warnings` 等）。
- `PostSyncCommand Condition` 取 `Completion`、`Success`、`Errors`；`VersioningFolder Style` 取 `Replace`、`TimeStamp-Folder`、`TimeStamp-File`；`Errors` 属性 `Ignore=false Retry=0 Delay=5`。
- FreeFileSync 14 命令行目录覆盖参数是 `-DirPair <left> <right>`（可重复，仅允许用于单个配置文件）；若配置含目录对级设置（如例外 `<Pair><Filter>`）则 `-DirPair` 直接报错，因此模板统一用 `%SYNC_LEFT%` / `%SYNC_RIGHT%` 宏 + 启动脚本设置环境变量（`expandMacros()` 展开环境变量）。

## .gitignore / .syncignore → FreeFileSync 过滤器翻译（`sync_ffs.py`）

- 大小写不敏感；分隔符统一 `\`；`*` 可跨越路径分隔符，`?` 不跨分隔符。
- 无 `/` 的模式加 `*\` 前缀（任意深度含根目录，源自 `path_filter.cpp` 对 `*\abc` 的解析：同时加入 `*\abc` 与根 `abc` 两个掩码）：
  - `*.log` → `*\*.log`
  - `build/` → `*\build\`
  - `node_modules` → `*\node_modules`
- 前导 `/` 或中间含 `/` 的模式以 `\` 锚定根目录：`/dist/` → `\dist\`；`docs/*.tmp` → `\docs\*.tmp`。
- `**/` 前缀视作非锚定；`/**/` → `\*\`；末尾 `/**` 转成目录规则（尾随 `\`）；嵌套 `.gitignore` 的模式加 `\<base>\` 前缀并锚定。
- 规则中含 `|` 或 `;`（FreeFileSync 过滤器分隔符）时无法表达，跳过并记录到 JSON `warnings`。
- `.syncprotect` / `protect` 的 `!` 反选无法用全局 `<Exclude>` 表达：该反选被忽略并记录到 JSON `warnings`，保护配置只应使用正向路径规则。
- `.gitignore`、`.syncignore`、`sync.config.toml` 的 `exclude` 与 `--exclude` 走同一套翻译和 `!` 反选处理（`.syncignore` 等额外规则按仓库根前缀处理），不会把正规则丢进全局硬排除。
- `!` 反选（如 `!*_claims.txt`、`!/.web/layouts/**/*.html`、`!/.web/assets/icons/**`、`.syncignore` 的 `*` + `!app/keep.py`）：FreeFileSync `<Exclude>` 恒优先于 `<Include>`，所以按官方双 folder pair 例外法生成两条 `<Pair>`：
  - 全局 `<Filter><Exclude>` 只放硬排除：`.syncprotect` 翻译项、`sync.ffs_db`、`sync.ffs_lock`、`.sync-build-files`、`.sync-build-protect`、`.<project>.sync`（`base_tools.cpp` 的 `mergeFilterConfig` 会把全局 Exclude 合并进每个 pair）。
  - Pair 1 本地 `<Filter>`：`<Include>*</Include>`，`<Exclude>` 放所有普通正规则翻译项（来自 `.gitignore` 与额外排除规则）。
  - Pair 2 本地 `<Filter>`：`<Include>` 放 `!` 反选翻译项，`<Exclude/>` 空；本地 Include 优先于全局 Include（本地为 `*` 时继承全局），Pair 2 只同步反选回来的文件，与 Pair 1 无重叠。
- `.syncprotect` 放全局 `<Exclude>`，因此即使被 `.gitignore` / `.syncignore` 的 `!` 反选也永不覆盖、永不删除；但其自身不支持 `!` 撤保护（无法表达，忽略并告警）。

## 本机 FreeFileSync 14.13 实测记录（2026-12-20）

- 基准 Mirror 用例（`Content` 对比 + 自定义过滤）：左含 `a.py`/`c.py`/`.venv/x.txt`/`app/sensitive_api_config.json`，右含旧 `a.py`/`b.py`/`.venv/keep.txt`/`app/sensitive_api_config.json`（`{"env":"prod"}`）。运行 `FreeFileSync.exe job.ffs_batch -DirPair <left> <right>`：返回码 0，`totalItems: 3`；结果 `a.py` 更新、`b.py` 删除、`c.py` 新增、受保护配置仍为 `{"env":"prod"}`、右 `.venv/keep.txt` 保留且左 `.venv` 未被复制。
- 带 `!` 反选规则的双 `<Pair>` 用例（`*.txt` + `!*_claims.txt`/`!*_desc.txt`、`*.html` + `!/.web/layouts/**/*.html`、`*.svg` + `!/.web/assets/icons/**`，全局排除 `\app\sensitive_api_config.json`）：FreeFileSync 14.13 Mirror 返回码 0，`processedItems: 9`，0 error / 0 warning；`b.py` 删除、`.venv/` 与 `output/` 保留、受保护配置保留、反选文件全部更新。
- 陷阱实测：`<SizeMax Unit="Byte">0</SizeMax>` 导致 `processedItems: 0`；`Unit="None"` 正常。
- 测试位置：`tests/test_sync_build.py::test_real_freefilesync_mirror_and_update`（只在默认 Windows 路径存在 FreeFileSync 时运行）与 `test_build_ffs_xml_variants_and_two_pair_exceptions`（校验 lxml 生成的 XML 结构）。
