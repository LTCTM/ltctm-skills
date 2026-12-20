# 存储、路径与时间规则

本页说明 `evidence_cache` 如何决定数据库位置、如何处理时间、SQLite 表结构与并发 / 重建策略，以及缓存的生命周期。命令参数与错误码见 [commands.md](commands.md)，记录字段见 [record-format.md](record-format.md)。

## 路径解析

按以下优先级确定数据库文件：

1. 命令行 `--db PATH`（可写在子命令前或后）；
2. 环境变量 `EVIDENCE_CACHE_DB`（直接指定 SQLite 文件路径）；
3. 默认 `<证据目录>/evidence.sqlite`，其中证据目录 = `<项目内部目录>/evidence/`。

项目内部目录的解析：

- 环境变量 `PROJECT_INTERNAL_DIR` 未设置时：`<project_root>/.cache`；
- 设置了相对路径（如 `cache`、`var/state`）：相对于 `<project_root>` 解析；
- 设置了绝对路径：原样使用；
- **不会**通过目录名嗅探 `cache/`、`.state/` 等，只看显式配置。工具的默认值只是 `.cache`，项目改名时同步调整 `PROJECT_INTERNAL_DIR` 或配置即可。

项目根的解析（`_project_root`）：

1. 若系统有 `git` 且当前目录在仓库内，取 `git rev-parse --show-toplevel` 的输出；
2. 否则取当前工作目录。

证据目录（`<内部目录>/evidence/`）里的约定内容：

| 路径 | 用途 |
| --- | --- |
| `evidence.sqlite` | 主数据库 |
| `evidence.sqlite-wal` / `-shm` | SQLite WAL 模式伴随文件 |
| `evidence.sqlite.lock` | 结构重建时使用的串行锁数据库 |
| `inbox/` | 约定目录：等待导入的 Markdown 记录；工具不强制创建，由使用流程写入 |
| `imported/` | `import --archive` 的默认归档目录（`<db 所在目录>/imported/`） |

`import --archive` 的归档目录始终是「数据库文件所在目录 / `imported`」，不是 `inbox/imported`，也不是固定的 `.cache/evidence/imported`——若用 `--db` 或 `EVIDENCE_CACHE_DB` 改了数据库位置，归档位置跟着数据库走；`--archive-dir` 可再覆盖。

## 时间与时区

`fetched_at`、fact 日期、host 时间戳都以「某个固定时区里的无偏移钟面时间」保存，不带 `+08:00` 后缀，例如 `2026-11-18T15:00:00` 或只到日的 `2023-11-15`。

时区解析顺序（进程启动时确定）：

1. `EVIDENCE_CACHE_TZ`：IANA 时区名，如 `Asia/Shanghai`、`Europe/Berlin`；
2. `EVIDENCE_CACHE_TZ_OFFSET`：固定小时偏移，如 `8` 或 `5.5`；
3. 系统本地时区（进程启动时的本地偏移）；
4. 以上都不可用时退回 UTC。

`tzdata` 是项目依赖，所以 Windows 上也能解析 IANA 名称。若关心夏令时切换，请显式设置 IANA 时区；只靠系统本地偏移时，进程启动后不会自动跟随 DST 变化。

各类时间的处理：

- **输入解析**（`parse_moment`）：接受 ISO 8601、`YYYY-MM-DD HH:MM:SS`、只有日期（视为该日 00:00），末尾 `Z` / `z` 视为 UTC；无偏移的文本按选定时区解释，然后转换到选定时区并去掉微秒。
- **`iso(value)`**：输出无偏移 ISO 文本（`YYYY-MM-DDTHH:MM:SS`）；只有日期保持 `YYYY-MM-DD`；无法解析的字符串原样返回。
- **`fetched_at`**：记录未提供时取导入时刻；再次导入同一 URL 时总会刷新为本次时间。
- **`published_at`**：页面自身日期。允许 `YYYY-MM` 等无法精确解析的文本并原样保存；能解析为日期的存日期 / 时间。
- **fact `date`**：只读到日子就存 `YYYY-MM-DD`，读到时刻就存 `YYYY-MM-DDTHH:MM:SS`；不要给只有日期的值补时间。
- **`stale-days`**：以 `now() - days` 作为截止时刻，比较 `fetched_at < cutoff`。

## SQLite 表结构

数据库共有四张表，全部由 `store.py` 的 `SCHEMA` 定义，并用 `CREATE TABLE / INDEX IF NOT EXISTS` 创建：

| 表 | 主键 | 存什么 |
| --- | --- | --- |
| `pages` | `id`（`url` 唯一） | 一条页面证据：`subject`、`host`、`url`、`page_kind`、`source_kind`、`title`、`summary`、`content`、`content_hash`、`published_at`、`fetched_at`、`http_status`、`etag`、`last_modified`、`lang`、`size_bytes`、`fetched_by`、`notes` |
| `facts` | `(page_id, key)` | 一条观察：`key`、`value`、`date`；随所属 page 级联删除 |
| `hosts` | `host` | 可达性状态：`oks`、`fails`、`fail_streak`、`last_ok_at`、`last_fail_at`、`last_error`、`policy`、`updated_at` |
| `selectors` | `(host, tag)` | 抽取规则：`type`、`value`；随所属 host 级联删除 |

索引：`pages_subject`、`pages_host`、`pages_fetched_at`、`pages_subject_source`、`facts_key`、`facts_date`、`hosts_last_fail`。

### 合并语义（`upsert_page`）

- 身份键是规范化后的 `url`：存在则 `UPDATE`，否则 `INSERT`，返回 `updated` 或 `inserted`。
- 更新时只写入本次提供的非 `null` 字段，Markdown 缺省字段不会抹掉已有值；但 `fetched_at` 每次都会前移。
- `facts` 传入 `None`（Markdown 里省略 `facts`）保留旧 facts；传入列表（包括空列表）时整页替换：先删该页全部 facts，再插入新列表。
- 删除页面依赖外键 `ON DELETE CASCADE` 级联删除 facts；连接开启 `PRAGMA foreign_keys = ON`。

### 连接与并发

- 连接使用 SQLite WAL 模式，`busy_timeout = 30000`（30 秒），允许并发读与单写。
- 每次打开都会比较实际表、显式索引与视图的完整 SQL 签名和当前代码期望的结构。
- 若结构不一致（包括旧版本遗留表），在 `<db>.lock` 这个独立 SQLite 锁库上执行 `BEGIN IMMEDIATE` 串行化，拿到锁后再次确认，然后关闭连接、删除 `evidence.sqlite` 及 `-wal` / `-shm`，按当前结构重建。缓存视为可丢弃，**不会**做字段迁移或手工补表。
- 多进程同时启动时，锁数据库避免互相删除对方刚重建的缓存；重建期间的窗口由锁串行化。

## 数据生命周期与安全

- **没有自动保留期、后台清理或压缩**。缓存会持续增长；需要控制时用 `--stale-days` 找出旧记录、`delete` 删除，删除前用 `export` 备份需要保留的内容。
- **缓存可丢弃**：结构变化会自动重建数据库，重建后旧记录需要重新导入或抓取；Markdown 导出文件才是可迁移的文本备份。
- **不要把缓存当来源**：写进正式文档的结论引用原始 URL 与观察日期；缓存只是查找索引和去重依据。
- **不要缓存敏感内容**：密钥、带 token 的 URL、登录后页面、私有面板、个人数据都不应写进 Markdown 记录或通过 `fetch` 抓取。
- 默认忽略列表建议在宿主项目的 `.gitignore` 中加入项目内部目录（如 `/.cache/` 或自定义 `PROJECT_INTERNAL_DIR`），避免把 SQLite 和 inbox 临时文件提交进 Git。
