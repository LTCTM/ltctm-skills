# 命令参考与机器接口

本页列出 `evidence_cache` 的全部命令、参数、视图、JSON 输出与错误码。所有命令均为机器调用设计：默认不交互、不读 stdin（除 `import -`）、不提供人类表格输出（已不再有 `--table` / `-t`）。人类可读说明只存在于 `references/` 文档中。

## 调用方式

```bash
# 在 skill 目录内
uv run python -m evidence_cache <command> [flags]

# 从宿主项目调用
uv run --project <skill-dir> python -m evidence_cache <command> [flags]

# 或使用安装后的入口脚本（pyproject 的 [project.scripts]）
uv run --project <skill-dir> evidence-cache <command> [flags]
```

全局参数 `--db PATH` 可写在子命令前或后：

- 不写时依次取 `EVIDENCE_CACHE_DB` 环境变量、`<内部目录>/evidence/evidence.sqlite`。
- `<内部目录>` 默认 `<project>/.cache`，可用 `PROJECT_INTERNAL_DIR` 改为任意相对 / 绝对路径；相对路径按项目根解析。
- 项目根取当前目录所在 Git 仓库的顶层目录（`git rev-parse --show-toplevel`），不在仓库内时取当前目录。

## 输出与退出码

- **成功**：stdout 一行 JSON 对象，带 `"schema_version": 1` 与 `"ok": true`；命令结果字段见各命令。唯一非 JSON stdout 例外是 `export --url`（输出 Markdown 文档文本，UTF-8）。
- **日志**：stderr 每行一个 JSON 对象：`{"schema_version": 1, "level": "info|warning|error", "message": "..."}`。
- **错误**：stderr 一行 JSON：`{"schema_version": 1, "ok": false, "error": {"kind": "...", "code": "...", "message": "..."}}`。
- **退出码**：`0` 成功；`1` 运行时 / 网络 / 找不到 / 记录校验失败；`2` 命令行用法错误或参数组合不合法；`130` 被中断。

### 错误码表

| `kind` | `code` | 含义 |
| --- | --- | --- |
| `usage` | `bad_args` | `argparse` 解析失败：缺必填参数、未知子命令、枚举值不在范围、互斥参数冲突 |
| `usage` | `invalid_args` | 处理器内参数校验失败：例如 `--limit < 1`、`--selector` 格式错误、`page` 视图缺 `--url` / `--id`、`delete` 缺 `--yes` 等 |
| `not_found` | `not_found` | 指定 URL / id 的记录不存在，导入路径不存在或目录里没有 `.md` |
| `error` | `invalid_record` | 单条 Markdown 记录校验失败（通常在 `import` 的 `results[].error` 中出现，并带 `code`） |
| `error` | `network_error` | 外部请求失败（超时、DNS、非 200、API 限流等） |
| `error` | `sqlite_error` | SQLite 报错 |
| `error` | `runtime_error` | 其他可预期运行时错误 |
| `browser_install_required` | `browser_install_required` | GitHub 浏览器兜底需要调用方明确批准（见 `hosts-and-fetch.md`） |

## 命令总览

| 命令 | 用途 |
| --- | --- |
| `init` | 建表与索引（幂等） |
| `import` | 导入 Markdown（单文件、目录或 stdin） |
| `export` | 导出为 Markdown（单条到 stdout 或批量到目录） |
| `query` | 统一查询入口：`--view` 选择 `page` / `pages` / `summary` / `stats` / `hosts` |
| `delete` | 删除记录（必须 `--yes`） |
| `attempt` | 记录 host 抓取尝试与抽取规则 |
| `fetch` | 从 GitHub / npm / PyPI 现取事实，可 `--store` 落库 |

## `init`

创建 SQLite 表与索引；已有结构一致时不做修改，结构不匹配时在锁保护下删除并按当前结构重建（缓存视为可丢弃）。

```bash
uv run --project <skill-dir> python -m evidence_cache init [--db PATH]
```

输出：

```json
{"schema_version": 1, "ok": true, "db": "C:\\work\\.cache\\evidence\\evidence.sqlite", "pages": 0}
```

## `import`

```bash
python -m evidence_cache import PATH [--archive] [--archive-dir DIR]
```

| 参数 | 说明 |
| --- | --- |
| `PATH` | `.md` 文件、目录或 `-`（stdin）。目录只扫描直属 `*.md` |
| `--archive` | 目录模式下，把导入成功的文件移到归档目录（默认 `<db 所在目录>/imported/`） |
| `--archive-dir DIR` | 覆盖归档目录 |

输出：

```json
{
  "schema_version": 1,
  "ok": true,
  "inserted": 1,
  "updated": 0,
  "failed": 0,
  "skipped": 0,
  "archived": 1,
  "results": [
    {"source": "aria2.md", "result": "inserted", "host": "aria2.github.io"}
  ]
}
```

- `results[]` 的 `result` 取 `inserted`、`updated`、`skipped`、`failed`；`skipped` 带 `reason: "no frontmatter"`（仅目录模式）；`failed` 带 `error` 与 `code`。
- 有任意文件 `failed` 时 `ok: false` 且退出码 `1`；成功文件仍会写入数据库（除非是单文件失败）。
- 导入成功会调用 `touch_host(host, ok=true)`，把该 host 记为一次成功。

## `export`

```bash
# 单条：输出 Markdown 到 stdout
python -m evidence_cache export --url https://example.com/docs/install

# 批量：每条记录一个 .md 写入目录
python -m evidence_cache export --output DIR [--subject "Example"]
```

| 参数 | 说明 |
| --- | --- |
| `--url URL` | 导出单条记录到 stdout（Markdown，UTF-8）；与 `--output` 互斥 |
| `--subject TEXT` | 仅导出 subject 子串匹配的记录 |
| `--output DIR` | 批量导出的目标目录；未给 `--url` 时必填 |

批量输出：

```json
{"schema_version": 1, "ok": true, "exported": 12, "directory": "/tmp/evidence"}
```

只传参数既没有 `--url` 也没有 `--output` 时报 `usage/invalid_args`。

## `query`

统一查询入口，必须显式指定 `--view`。不同视图支持的过滤参数如下：

| 参数 | `page` | `pages` | `summary` | `stats` | `hosts` |
| --- | --- | --- | --- | --- | --- |
| `--url` | 必填二选一 | 可选（精确匹配） | — | — | — |
| `--id` | 必填二选一 | 可选（精确匹配） | — | — | — |
| `--subject` | — | 子串匹配 | 子串匹配 | — | — |
| `--host` | — | 精确匹配 | — | — | 精确匹配 |
| `--source-kind` | — | 枚举过滤 | — | — | — |
| `--page-kind` | — | 枚举过滤 | — | — | — |
| `--search` | — | 标题 / 摘要 / 正文 / fact key、value 子串 | — | — | — |
| `--stale-days N` | — | 只返回 `fetched_at` 早于 N 天前的记录 | — | — | — |
| `--limit N` | — | 默认 50 | — | — | 默认 50 |
| `--failing` | — | — | — | — | 只返回 `fail_streak > 0` |
| `--blocked` | — | — | — | — | 只返回达到阈值的 host |
| `--threshold N` | — | — | — | — | 连续失败阈值，默认 3 |
| `--days N` | — | — | — | — | `blocked` 的失败时间窗，默认 7 天 |

`--limit`、`--threshold` 必须 `>= 1`，`--stale-days` 与 `--days` 必须 `>= 0`，否则返回 `usage/invalid_args`。

### `--view page`

按 `--url` 或 `--id` 精确读取一条记录（二选一，不能同时给或都不给），返回包含正文 `content` 的完整记录。

```json
{
  "schema_version": 1,
  "ok": true,
  "view": "page",
  "page": {
    "id": 1,
    "subject": "aria2c",
    "host": "aria2.github.io",
    "url": "https://aria2.github.io/",
    "page_kind": "homepage",
    "source_kind": "official",
    "title": "aria2",
    "summary": "官方站。",
    "content": "正文一段。",
    "published_at": null,
    "fetched_at": "2026-11-18T15:00:00",
    "http_status": null,
    "etag": null,
    "last_modified": null,
    "lang": null,
    "size_bytes": 12,
    "fetched_by": null,
    "notes": null,
    "content_hash": "...",
    "facts": [{"key": "stars", "value": "43545", "date": "2026-11-18"}]
  }
}
```

找不到记录时返回 `not_found/not_found`，退出码 `1`。

### `--view pages`

列表、搜索、过期记录三合一。返回的记录**不含 `content`**（节省上下文），需要正文用 `page` 视图。

```json
{"schema_version": 1, "ok": true, "view": "pages", "count": 1, "pages": [{"id": 1, "subject": "aria2c", "...": "..."}]}
```

- 默认按 `fetched_at DESC, subject` 排序；带 `--stale-days` 时按 `fetched_at ASC, subject` 排序，并额外返回 `stale_days` 与 `cutoff`（ISO 时间）：

  ```json
  {"schema_version": 1, "ok": true, "view": "pages", "count": 2, "stale_days": 7, "cutoff": "2026-12-13T00:00:00", "pages": []}
  ```

- 多个过滤条件同时给出时按 AND 组合；`--url` 会先按记录规范化规则去掉 fragment 等再精确匹配。

### `--view summary`

按 `subject` 汇总页面数、官方 / 第三方来源数、host 数与最早 / 最新抓取时间，默认按最新抓取时间倒序；`--subject` 子串过滤。

```json
{
  "schema_version": 1,
  "ok": true,
  "view": "summary",
  "count": 1,
  "subjects": [
    {"subject": "aria2c", "pages": 1, "official": 1, "third_party": 0, "hosts": 1, "oldest": "2026-11-18T15:00:00", "newest": "2026-11-18T15:00:00"}
  ]
}
```

### `--view stats`

库级统计：记录总数、按 `source_kind` 与 `page_kind` 的分布（字典）、最早 / 最新抓取时间与实际数据库路径。

```json
{
  "schema_version": 1,
  "ok": true,
  "view": "stats",
  "db": "C:\\work\\.cache\\evidence\\evidence.sqlite",
  "total": 1,
  "by_source": {"official": 1},
  "by_page_kind": {"homepage": 1},
  "oldest": "2026-11-18T15:00:00",
  "newest": "2026-11-18T15:00:00"
}
```

### `--view hosts`

返回 host 健康状态列表（`host_state` 结构：`host`、`oks`、`fails`、`fail_streak`、`last_ok_at`、`last_fail_at`、`last_error`、`policy`、`selectors`、`blocked`），按 `fail_streak DESC, updated_at DESC` 排序，可用 `--host` / `--failing` / `--blocked` / `--threshold` / `--days` / `--limit` 过滤。`blocked` 为 `true` 表示 `fail_streak >= threshold` 且最近一次失败在 `days` 天窗口内。

```json
{"schema_version": 1, "ok": true, "view": "hosts", "count": 1, "threshold": 3, "days": 7, "hosts": [{"host": "aria2.github.io", "oks": 1, "fails": 0, "fail_streak": 0, "last_ok_at": "2026-11-18T15:00:00", "last_fail_at": null, "last_error": null, "policy": null, "selectors": [], "blocked": false}]}
```

## `delete`

```bash
python -m evidence_cache delete --url URL --yes
python -m evidence_cache delete --subject "Exact Subject" --yes
```

- 必须给 `--url` 或 `--subject` 之一（`needs` 校验，缺失时 `bad_args`）；`--subject` 是**精确匹配**，不是子串。
- 必须带 `--yes`，否则返回 `usage/invalid_args`（错误消息包含将删除的记录数）。
- 删除页面会通过外键级联删除其 `facts`；返回 `{"schema_version": 1, "ok": true, "deleted": N}`。
- 找不到匹配记录返回 `not_found/not_found`，退出码 `1`。

## `attempt`

```bash
python -m evidence_cache attempt --host example.com --fail --error timeout
python -m evidence_cache attempt --url https://example.com/page
python -m evidence_cache attempt --host github.com --no-count --policy "api" --selector stars=json: .stargazers_count
```

| 参数 | 说明 |
| --- | --- |
| `--url` / `--host` | 至少给一个；给 `--url` 时从 URL 推导 host（去 `www.`），也可单独用 `--host` |
| `--fail` | 标记失败；省略表示成功 |
| `--error` | 失败原因短文本（`timeout`、`403`、`dns`、`login-wall` 等） |
| `--policy` | 下次抓取该 host 的方式，自由短文本，例如 `api`、`browser`、`mirror` |
| `--selector TAG=TYPE: EXPR` | 保存抽取规则，可重复；`TYPE` 取 `json`、`css`、`xpath`、`regex`；同一 host 同 tag 覆盖、其他 tag 保留 |
| `--no-count` | 只更新 `--policy` / `--selector`，不计数；此时必须至少提供其中之一 |
| `--threshold` / `--days` | 用于计算响应里的 `blocked`，默认 3 / 7 |

输出包含 `host`、`result`（`ok` / `failed` / `meta`）以及 `host_state` 的全部字段：

```json
{"schema_version": 1, "ok": true, "host": "github.com", "result": "meta", "oks": 0, "fails": 0, "fail_streak": 0, "last_ok_at": null, "last_fail_at": null, "last_error": null, "policy": "api", "selectors": [{"tag": "stars", "type": "json", "value": ".stargazers_count"}], "blocked": false}
```

## `fetch`

```bash
python -m evidence_cache fetch --source github --target owner/name [--store] [--subject NAME] [--install-browser]
python -m evidence_cache fetch --source npm --target react [--store] [--subject NAME]
python -m evidence_cache fetch --source pypi --target requests [--store] [--subject NAME]
```

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--source` | 是 | `github`、`npm` 或 `pypi` |
| `--target` | 是 | github 为 `owner/name`；npm / pypi 为包名（npm 支持 `@scope/name`） |
| `--subject` | 否 | 落库时的 subject，默认仓库名 / 包名 |
| `--store` | 否 | 同时写入或更新一条 `pages` 记录（GitHub 为 `page_kind: repo`，包仓库为 `page_kind: store`），并写入 facts |
| `--install-browser` | 否 | 仅 `github` 可用：批准在 API / 镜像 / 代理都失败时安装并使用 Playwright Chromium；其他 source 传它会返回 `usage/invalid_args` |

`fetch` 每次都现取，不读版本缓存（取证记录需要真实抓取时间）。成功输出的公共字段有 `source`、`checked_at` 与 `ok: true`，其余字段与回退链细节见 [hosts-and-fetch.md](hosts-and-fetch.md)。`--store` 时额外返回 `subject` 与 `stored`（`inserted` 或 `updated`）。

## 典型工作流

```bash
# 1. 先查有没有足够新的证据
python -m evidence_cache query --view pages --subject "Example" --limit 20

# 2. 查站点是否连续失败，避免无谓重试
python -m evidence_cache query --view hosts --blocked

# 3. 现取并落库（GitHub 需要 token 时设置 GITHUB_API_TOKEN）
python -m evidence_cache fetch --source github --target owner/name --store --subject "Example"

# 4. 导入人工 / 其他 agent 写在 inbox 的 Markdown 记录
python -m evidence_cache import .cache/evidence/inbox/ --archive

# 5. 复查旧记录与统计
python -m evidence_cache query --view pages --stale-days 7
python -m evidence_cache query --view summary
python -m evidence_cache query --view stats

# 6. 删除前先导出备份
python -m evidence_cache export --output /tmp/evidence-backup --subject "Example"
python -m evidence_cache delete --subject "Example" --yes
```

## 维护说明

- 修改命令、参数或输出字段时，同步更新本页、`SKILL.md`、相关 `references/` 与 `tests/` 断言。
- 不再恢复人类表格输出（`--table` / `-t`）；需要人类可读视图时由调用方读取 JSON 自行渲染。
- 命令实现位于 `evidence_cache/commands.py`，参数定义在 `evidence_cache/cli.py`；错误类型与退出码映射在 `evidence_cache/store.py`。
