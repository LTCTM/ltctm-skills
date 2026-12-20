---
name: web-evidence-cache
description: Collect, cache, and reuse web evidence with a local SQLite index and Markdown inbox. Use whenever an agent needs to gather or verify facts from web pages or package registries, remember what was fetched and when, avoid re-fetching the same source, or produce dated citations. Also use when the user mentions evidence caches, source tracking, fact extraction, research notes, or reproducible references.
---

# Web evidence cache

本地网页证据索引：把「什么时候、从哪个 URL、读到了哪些事实」记进 SQLite，并用 Markdown 记录批量导入导出。缓存不是事实来源——写进文档的结论仍必须引用原始 URL 与观察日期，不能把缓存本身当作来源。

当前版本：`0.1.0`（以 `pyproject.toml` 的 `version` 为准；包代码通过 `importlib.metadata` 读取）。

## 安装与调用

本 skill 是独立 uv 项目（Python 3.11+；依赖 PyYAML、httpx2、tzdata）。在 skill 目录运行，或从宿主项目用 `--project` 指过来：

```bash
uv run --project <skill-dir> python -m evidence_cache init
uv run --project <skill-dir> python -m evidence_cache --help
uv run --project <skill-dir> python -m evidence_cache query --help
uv run --project <skill-dir> pytest
uv run --project <skill-dir> ruff check evidence_cache tests
```

所有命令都是**机器调用接口**：不交互、不读 stdin（除 `import -`）、不输出表格或中文提示。默认 stdout 一行 JSON，错误 stderr 一行 JSON。

## 文档索引

- [references/commands.md](references/commands.md)：全部命令与参数、视图、JSON 输出、错误码、退出码、配置优先级与常见工作流。
- [references/record-format.md](references/record-format.md)：Markdown 记录字段、`facts` 规则、来源分类、导入导出与示例。
- [references/hosts-and-fetch.md](references/hosts-and-fetch.md)：host 健康记录、`attempt` 与抽取规则、`fetch` 的 GitHub / npm / PyPI 抓取与回退链、浏览器批准流程。
- [references/storage-and-time.md](references/storage-and-time.md)：数据目录解析、时间与时区、SQLite 表结构、并发与重建、数据生命周期。

## 数据放在哪里

默认写到调用项目的内部目录：`<project>/.cache/evidence/evidence.sqlite`。内部目录可以用 `PROJECT_INTERNAL_DIR` 改成任意相对 / 绝对路径（例如 `cache/` 或 `var/state/`），证据目录固定为 `<内部目录>/evidence/`；`EVIDENCE_CACHE_DB` 或 `--db` 可直接覆盖 SQLite 文件。项目根取当前目录所在 Git 仓库的顶层目录（`git rev-parse --show-toplevel`），不在仓库内时取当前目录。它**不会**使用 skill 自己的内部目录。

证据目录下约定：`evidence.sqlite`（及 `-wal` / `-shm` / `.lock` 伴随文件）、`inbox/`（等待导入的 Markdown 记录）、`imported/`（`import --archive` 的归档目录，与 `inbox/` 同级）。

缓存使用调用机器的本地时区，也可用 `EVIDENCE_CACHE_TZ`（IANA 时区名）或 `EVIDENCE_CACHE_TZ_OFFSET`（小时偏移）固定；`fetched_at` 与事实日期以该时区的无偏移时刻文本保存。

## 命令速览

共 7 个命令，按操作聚类：

| 命令 | 作用 |
| --- | --- |
| `init` | 建表与索引（幂等） |
| `import PATH` | 导入单个 `.md`、目录或 stdin（`-`）；`--archive` 导入后归档 |
| `export` | 把库里的记录导出为同样的 Markdown；`--url` 输出单条到 stdout，`--output DIR` 批量导出 |
| `query --view page\|pages\|summary\|stats\|hosts` | 读取单页、过滤列表 / 搜索 / 过期记录、subject 汇总、库统计、host 健康 |
| `delete` | 按 `--url` 或 `--subject` 删除，必须带 `--yes` |
| `attempt` | 记录一次 host 抓取成功 / 失败，可同时保存抓取策略与 `--selector` 抽取规则 |
| `fetch --source github\|npm\|pypi --target ...` | 现取仓库 / 包仓库事实；`--store` 写回缓存 |

常见调用（`EVIDENCE` 代指 `uv run --project <skill-dir> python -m evidence_cache`）：

```bash
# 导入并归档 inbox
uv run --project <skill-dir> python -m evidence_cache import .cache/evidence/inbox/ --archive

# 查已有证据：单页、列表 / 搜索、过期记录、汇总、统计、host 健康
uv run --project <skill-dir> python -m evidence_cache query --view page --url "https://example.com/docs/install"
uv run --project <skill-dir> python -m evidence_cache query --view pages --subject "Example Project"
uv run --project <skill-dir> python -m evidence_cache query --view pages --search "license"
uv run --project <skill-dir> python -m evidence_cache query --view pages --stale-days 7
uv run --project <skill-dir> python -m evidence_cache query --view summary
uv run --project <skill-dir> python -m evidence_cache query --view stats
uv run --project <skill-dir> python -m evidence_cache query --view hosts --blocked

# 现取事实并可选落库
uv run --project <skill-dir> python -m evidence_cache fetch --source github --target owner/name --store
uv run --project <skill-dir> python -m evidence_cache fetch --source npm --target react
uv run --project <skill-dir> python -m evidence_cache fetch --source pypi --target requests

# 导出与删除
uv run --project <skill-dir> python -m evidence_cache export --output /tmp/evidence --subject "Example Project"
uv run --project <skill-dir> python -m evidence_cache delete --url "https://example.com/" --yes
```

## 推荐工作流

1. **先查再抓**：运行 `query --view pages --subject <name>` 或 `--search <term>`，已有且足够新的记录直接复用。
2. **先看 host 健康**：对近期失败过的站点，先 `query --view hosts --host <host>` 或 `--blocked`，再决定是否重试。
3. **抓取并记录**：每个页面写一份 Markdown 记录，每条事实都要有 key、value 与观察日期。
4. **导入**：`import <evidence-dir>/inbox/`（默认 `.cache/evidence/inbox/`）；`--archive` 把导入成功的文件移到 `<evidence-dir>/imported/`。导入成功同时把该 host 记为一次成功。
5. **引用原始 URL 与观察日期**，绝不引用缓存本身。
6. **复查过期证据**：`query --view pages --stale-days N` 找出需要重新核对的记录。

## 机器接口摘要

- 成功输出：stdout 一行 JSON，包含 `schema_version`（当前为 `1`）与 `ok: true`。唯一例外是 `export --url <url>`，stdout 输出 UTF-8 Markdown 文档。
- 日志：stderr 每行一个 JSON，`{"schema_version": 1, "level": "info|warning|error", "message": "..."}`。
- 错误：stderr 一行 JSON，`{"schema_version": 1, "ok": false, "error": {"kind": "...", "code": "...", "message": "..."}}`。`kind` 取 `usage`、`not_found`、`error`、`browser_install_required`；`code` 为短英文错误码（完整表见 `references/commands.md`）。
- 退出码：`0` 成功；`1` 运行时 / 网络 / 找不到记录 / 记录校验失败；`2` 用法错误；`130` 被中断。
- `--db PATH` 可以写在子命令前或后；`--help` 是参数与枚举值的权威说明。

## 配置优先级

命令行参数 > 环境变量 > 默认值；没有配置文件。

| 设置 | 命令行 | 环境变量 | 默认值 |
| --- | --- | --- | --- |
| 项目内部目录 | — | `PROJECT_INTERNAL_DIR` | `<project>/.cache`（相对路径按项目根解析） |
| 证据目录 | — | — | `<内部目录>/evidence` |
| 缓存文件 | `--db` | `EVIDENCE_CACHE_DB` | `<证据目录>/evidence.sqlite` |
| 项目根 | — | —（自动探测） | 当前目录所在 Git 仓库顶层，其次当前目录 |
| 时区 | — | `EVIDENCE_CACHE_TZ`（IANA 时区名），其次 `EVIDENCE_CACHE_TZ_OFFSET` | 系统本地时区 |
| GitHub 镜像 | — | `GITHUB_MIRROR`（逗号分隔） | `https://gh-proxy.com/,https://v4.gh-proxy.com/` |
| Clash 代理 | — | `CLASH_PROXY` | `http://127.0.0.1:7897` |
| GitHub token | — | `GITHUB_API_TOKEN`，其次 `GITHUB_TOKEN` | 无；绝不发给镜像站 |
| 浏览器安装批准 | `fetch --source github --install-browser` | `EVIDENCE_INSTALL_BROWSER=1` | 未批准时返回 `browser_install_required` |

## 数据生命周期与证据规则

- 缓存可丢弃：没有自动保留期或后台清理。用 `--stale-days` 找旧记录，用 `delete` 删除，删除前先用 `export` 保留需要的内容。SQLite 结构变化时直接重建，不做旧结构迁移。
- 证据规则：保留原始 URL；官方页面标 `official`，第三方评测 / 媒体 / 基准标 `third_party`，社区帖子标 `community`；没有日期的事实不算证据；不要缓存密钥、带 token 的 URL、登录页或私有面板；同一 subject 只保留一种拼写；加入近似重复前先用 `summary` 检查。
- 版本号唯一来源是 `pyproject.toml` 的 `version`，包代码通过 `importlib.metadata` 读取。

## 文件

- `evidence_cache/`：多模块 Python 包（`network`、`store`、`records`、`commands`、`cli`），放在 skill 根目录，不在 `scripts/` 里再嵌一层。
- `references/`：面向人类的中文完整文档（命令、记录格式、host 与抓取、存储与时间）。
- `tests/`：离线优先的 pytest 测试，覆盖时间、记录解析、存储语义、命令 JSON 契约与包仓库抓取。
