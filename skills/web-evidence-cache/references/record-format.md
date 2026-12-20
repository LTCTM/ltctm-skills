# Markdown 记录格式参考

一份 Markdown 文件就是一条页面证据：YAML frontmatter 保存结构化字段，正文（第一个 `---` 结束行之后的内容）作为记录的 `content` 原样存入缓存。frontmatter 由 PyYAML 解析；无法解析或字段不合法时整份记录导入失败，并在错误消息里指出下标与字段名。

## 字段总表

| 字段 | 含义 | 规则 |
| --- | --- | --- |
| `subject` | 调查对象（必填） | 同一对象只保留一种拼写；可以是软件项目、论文、公司、标准或任何实体 |
| `url` | 实际抓取的完整 URL（必填） | 去掉 fragment，保留查询串；`www.` 前缀在派生 `host` 时去掉 |
| `title` | 页面标题 | 原样抄写；拿不到可留空 |
| `summary` | 短摘要 | 一到三句话说明这页能证明什么 |
| `facts` | 可核验的观察值 | YAML 列表，每项必须同时有 `key`、`value`、`date` |
| `page_kind` | 页面类型 | `homepage`、`docs`、`repo`、`release`、`changelog`、`faq`、`store`、`issue`、`article`、`other`；默认 `other` |
| `source_kind` | 说话者身份 | `official`、`third_party`、`community`；默认 `official`，第三方说法必须显式标注 |
| `published_at` | 页面自身发布或更新日期 | 从页面抄写，例如 `2026-01-10`；不要用抓取时间代替；允许 `YYYY-MM` 等无法精确解析的原始文本 |
| `fetched_at` | 观察时间 | ISO 8601 或 `YYYY-MM-DD HH:MM`；省略时取导入时刻 |
| `http_status` | HTTP 状态码（可选） | 整数；用于排查 404 等 |
| `etag` / `last_modified` | 条件请求元数据（可选） | 原样保存页面响应头 |
| `lang` | 内容语言（可选） | BCP 47 标签 |
| `fetched_by` | 抓取者（可选） | 自由文本，例如 agent 名或会话名 |
| `notes` | 补充说明（可选） | 自由文本 |

派生字段不需要写在 Markdown 里：`host` 由 `url` 计算，`content_hash` 与 `size_bytes` 由正文计算，`id` 是数据库主键。导入时写出的未知字段不会写入数据库，会产生 `ignored unknown field: <name>` 警告（目录导入仍会成功，警告随结果返回）。

## `facts` 规则

每个 fact 是一条可引用观察：

```yaml
facts:
  - key: version
    value: 2.4.1
    date: 2026-01-10
  - key: license
    value: MIT
    date: 2026-01-15
```

- `key` 标识读到的项目，例如 `version`、`license`、`stars`、`price`、`release_date`；必须以小写字母或数字开头，只含 `a-z`、`0-9`、`.`、`_`、`-`（`KEY_RE`）；同一页内不能重复。以数字开头的术语（`7z`、`360`、`123` 等）允许直接使用。
- `value` 原样抄写观察值，保留单位与限定词；数字也可以写成字符串或数字，最终都会转成字符串入库。
- `date` 是读到该值的日期，或事实本身对应的发布日期（例如 release 版本用发布日）；只写日期时保存为 `YYYY-MM-DD`，写到时刻时保存为 `YYYY-MM-DDTHH:MM:SS`。
- 只写字符串的简写（如 `- 1.37.0`）会被拒绝；缺 `key`、`value`、`date` 或重复 `key` 也会被拒绝，错误信息会指出 `facts[<下标>]`。
- `facts` 整段省略表示「本次不修改已有 facts」；写 `facts: []` 表示清空该页 facts。

`facts` 单独存表，便于不解析正文直接查询（`query --view pages --search` 也会搜 fact 的 key 与 value）。

## 来源分类

- `official`：调查对象自己的站点、仓库、发布页或官方文档。
- `third_party`：评测、媒体、基准、聚合站、转载或自己加了说法的镜像。
- `community`：用户帖子、论坛、社区插件、非官方 wiki。

页面放在第三方域名下并不自动等于页面里每一句话都是第三方说法，但除非该页是对象自己的发布渠道，否则默认应标 `third_party`。

## URL 与身份

- `url` 是记录的身份键。同一 URL 再次导入会更新已有行，不会产生重复记录。
- 规范化规则：去掉 `#fragment` 与首尾空白，查询串保留；派生 `host` 时去掉 `www.` 前缀并转小写。
- 再次导入时，Markdown 里缺失的字段保留数据库中已有值；`fetched_at` 总会更新为本次时间；`facts` 缺失保留旧 facts，`facts: []` 清空。
- 导入成功会把该页面的 host 记为一次成功抓取（`attempt` 健康状态随之清零失败连续计数）。

## 示例

### 文档页

```markdown
---
subject: Example Project
url: https://example.com/docs/install
page_kind: docs
source_kind: official
fetched_at: 2026-01-15T10:30:00
fetched_by: research-agent
title: Installation guide
summary: Official instructions for installing Example Project.
facts:
  - key: version
    value: 2.4.1
    date: 2026-01-10
---

Install with the package manager, then run the verification command.
```

### 发布页

```markdown
---
subject: Example Project
url: https://example.com/releases/2.4.1
page_kind: release
source_kind: official
fetched_at: 2026-01-15T10:35:00
title: Example Project 2.4.1
facts:
  - key: release_date
    value: "2026-01-10"
    date: 2026-01-10
  - key: license
    value: MIT
    date: 2026-01-15
---
```

### 第三方评测

```markdown
---
subject: Example Project
url: https://review.example.org/example-project-benchmark
page_kind: article
source_kind: third_party
fetched_at: 2026-01-16T09:00:00
title: Example Project benchmark
summary: Third-party benchmark of import throughput.
facts:
  - key: benchmark_import_ms
    value: "1200"
    date: 2026-01-16
---
```

## 导入 / 导出行为

- `import PATH`：`PATH` 可以是单个 `.md` 文件、目录或 `-`（从 stdin 读 UTF-8）。目录只扫描直属 `*.md`，跳过没有 frontmatter 的文件（结果记 `skipped`，原因 `no frontmatter`）；单文件没有 frontmatter 按错误处理（结果记 `failed`，退出码 `1`）。
- `import --archive`：仅目录模式生效，导入成功（`inserted` / `updated`）的文件移动到 `<db 所在目录>/imported/`，也可用 `--archive-dir DIR` 指定归档目录；不会写到 `inbox/imported/`。
- `export --url URL`：把单条记录渲染成同样的 Markdown 写到 stdout（UTF-8，这是唯一非 JSON 的 stdout 输出形态）。
- `export --output DIR [--subject ...]`：每条记录写一个 `.md` 文件，文件名由 host、路径与 URL 哈希组成；`--subject` 是子串匹配。导出字段包括 `subject`、`url`、`host`、`title`、`summary`、`facts`、`page_kind`、`source_kind`、`published_at`、`fetched_at`、`http_status`、`etag`、`last_modified`、`lang`、`fetched_by`、`notes`，正文作为 Markdown 内容；`id`、`content_hash`、`size_bytes` 是数据库派生字段，不导出。
- Markdown 格式目前不带格式版本号；字段名保持稳定，修改时需要在导入侧做映射。SQLite 结构不匹配时的自动重建只针对数据库结构，不会迁移旧 Markdown。

## 写入前检查

- 保留原始 URL，不要替换成缓存位置。
- 每条 fact 有日期；没有日期的事实不是证据。
- 不确定的结论不写进 `facts`，或写到 `notes` 并明确标注待核实。
- 不要把密钥、带 token 的 URL、登录后页面或私有面板内容缓存进来。
