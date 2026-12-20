# Host 健康、抽取规则与现取来源

本页说明 `attempt` / `query --view hosts` 背后的 host 状态模型，以及 `fetch --source github|npm|pypi` 的抓取行为、回退顺序和落库规则。记录格式见 [record-format.md](record-format.md)，命令与 JSON 契约见 [commands.md](commands.md)。

## Host 健康模型

### `hosts` 表字段

| 字段 | 含义 |
| --- | --- |
| `host` | 主键，小写域名；URL 推导时会去掉 `www.` 前缀 |
| `oks` / `fails` | 成功 / 失败累计次数（只统计计数的尝试） |
| `fail_streak` | 当前连续失败次数；成功一次清零 |
| `last_ok_at` / `last_fail_at` | 最近一次成功 / 失败时间（ISO 无偏移文本） |
| `last_error` | 最近一次失败原因短文本 |
| `policy` | 下次抓取该 host 的策略提示，自由短文本（如 `api`、`browser`、`mirror`） |
| `updated_at` | 最后更新时间 |

`query --view hosts` 与 `attempt` 的响应都会在原始字段外补充：

- `selectors`：该 host 的抽取规则列表，按 `tag` 排序，每项为 `{"tag": ..., "type": ..., "value": ...}`；
- `blocked`：布尔值，判断条件是 `fail_streak >= threshold` 且 `last_fail_at` 落在最近 `days` 天窗口内（`threshold` 默认 3，`days` 默认 7）。

### `attempt` 的计数语义

- 成功尝试（不带 `--fail`）：`oks += 1`，`fail_streak = 0`，更新 `last_ok_at`。
- 失败尝试（带 `--fail`）：`fails += 1`，`fail_streak += 1`，更新 `last_fail_at` 与 `last_error`。
- `--no-count`：不改变任何计数与最近时间，只写入 `--policy` 和 / 或 `--selector`；必须至少给其中一个，否则返回 `usage/invalid_args`。
- 输出里的 `result` 为 `ok`、`failed` 或 `meta`（`--no-count`）。
- 第一次出现某个 host 时会插入新行；`--host` 与 `--url` 至少给一个，都能推导 host。
- 导入一份 Markdown 记录成功时也会自动把对应 host 记为一次成功（`touch_host(ok=true)`）。

### 抽取规则 `--selector`

格式为 `TAG=TYPE: EXPR`，可重复：

```bash
python -m evidence_cache attempt --host github.com --no-count \
  --selector stars=json: .stargazers_count \
  --selector version=json: .tag_name
```

- `TAG`：规则名，与 fact key 共用写法：以小写字母或数字开头，只含 `a-z`、`0-9`、`.`、`_`、`-`；同一次调用中不能重复。
- `TYPE`：`json`、`css`、`xpath`、`regex` 之一。
- `EXPR`：表达式正文，例如 JSONPath 风格 `.stargazers_count`、CSS 选择器 `span.tag` 或正则。
- 同一 host 同一 tag 再次写入会覆盖，其他 tag 保留；同一次调用中重复 tag 报 `usage/invalid_args`。
- 格式错误（缺 `=`、缺 `:`、空表达式、未知类型）都会返回 `usage/invalid_args`，退出码 `2`。

### 典型用法

```bash
# 失败尝试与原因
python -m evidence_cache attempt --host gnu.org --fail --error timeout

# 成功后清零连续失败
python -m evidence_cache attempt --url https://gnu.org/software/

# 写入策略与规则，不计入尝试次数
python -m evidence_cache attempt --host github.com --no-count --policy api --selector stars=json: .stargazers_count

# 复查需要避开的 host
python -m evidence_cache query --view hosts --failing --limit 20
python -m evidence_cache query --view hosts --blocked --threshold 3 --days 7
```

## `fetch`：现取来源事实

`fetch` 用于取证，**每次都现取，绕过版本缓存**，并把真实抓取时间写进返回字段与记录。`--target` 含义随 `--source` 变化：

- `github`：`owner/name`；
- `npm`：包名，允许 `@scope/name`；
- `pypi`：包名。

### `--source github`

依次请求：

1. `GET https://api.github.com/repos/<owner>/<name>`
2. `GET https://api.github.com/repos/<owner>/<name>/releases/latest`（没有 release 时视为空对象）

成功输出：

```json
{
  "schema_version": 1,
  "ok": true,
  "source": "github",
  "repo": "owner/name",
  "url": "https://github.com/owner/name",
  "stars": 1234,
  "license": "MIT",
  "archived": false,
  "pushed_at": "2026-11-01T00:00:00Z",
  "description": "Example repository",
  "version": "v1.2.3",
  "published_at": "2026-10-01T00:00:00Z",
  "authenticated": true,
  "checked_at": "2026-12-01T10:00:00"
}
```

- `authenticated` 表示是否设置了 `GITHUB_API_TOKEN` 或 `GITHUB_TOKEN`；匿名访问时 stderr 会多一条日志提醒限额为 60 次/小时。
- `--store` 落库：`subject` 默认取仓库名（或 `--subject`），`page_kind: repo`、`source_kind: official`、`fetched_by: github-api`，facts 写入 `stars`（抓取日）、`license`（抓取日）与 `version`（日期取 release 发布日，缺失时退回抓取日）。返回额外字段 `subject` 与 `stored: "inserted" | "updated"`。
- 两个 API 都失败时把 `api.github.com` 记为失败并抛出 `error/network_error`（错误信息提示可设置 `GITHUB_API_TOKEN` 提高配额）。

**GitHub 回退链**（每个 API 请求独立按顺序尝试）：

1. 直连 `https://api.github.com`，带授权头（若设置 token）；
2. 依次请求镜像：默认 `https://gh-proxy.com/`、`https://v4.gh-proxy.com/`，可用 `GITHUB_MIRROR`（逗号分隔）覆盖；镜像请求**绝不**携带 token 授权头；
3. 通过 `CLASH_PROXY`（默认 `http://127.0.0.1:7897`）直连 API，带授权头；
4. 可选的 headless 浏览器兜底（需 `EVIDENCE_INSTALL_BROWSER=1` 或 `--install-browser` 明确批准）：用 `uvx` / `npx` / `bunx` 启动 Playwright，加载 API URL 并读取返回的 JSON 正文。

浏览器流程从不读 stdin、不交互。若 API、镜像、代理都失败且浏览器兜底未获批准，返回：

```json
{"schema_version": 1, "ok": false, "error": {"kind": "browser_install_required", "code": "browser_install_required", "message": "browser fallback is not approved; ask the user, then rerun with --install-browser or EVIDENCE_INSTALL_BROWSER=1"}}
```

调用方应先询问用户，得到同意后再带 `--install-browser` 重跑，或设置 `EVIDENCE_INSTALL_BROWSER=1`。若机器上找不到 `uvx` / `npx` / `bunx`，同样返回 `browser_install_required` 并提示先安装 runner。

### `--source npm`

请求顺序：`https://registry.npmjs.org/<encoded>/latest`，失败再试镜像 `https://registry.npmmirror.com/<encoded>/latest`（镜像可能滞后）。包名会 URL 编码，支持 `@scope/name`。

成功输出字段：`source: "npm"`、`package`、`version`、`license`、`description`、`homepage`、`tarball`、`checked_at`。

- `license` 会规整为 64 字符以内的单行文本（支持字符串或 `{type/name}` 对象），超长或缺失时为 `null`。
- `--store` 落库：`page_kind: store`、`source_kind: official`、`url: https://www.npmjs.com/package/<pkg>`、`title` 为包名、fact `version` 日期取抓取日（`/latest` 不返回发布时间），有 license 时写入 `license` fact（抓取日），`fetched_by` 为 `npm registry`；返回 `subject` 与 `stored`。
- 失败时把 `registry.npmjs.org` 记为失败并返回 `error/network_error`。

### `--source pypi`

请求 `https://pypi.org/pypi/<encoded>/json`。

成功输出字段：`source: "pypi"`、`package`、`version`、`license`、`description`、`homepage`、`published_at`、`checked_at`。

- `license` 从 `license_expression` 或 `license` 规整，规则同 npm。
- `published_at` 取 `urls[]` 中第一个有效的 `upload_time_iso_8601`；`version` fact 的日期取 `published_at` 前 10 位，缺失时退回抓取日。
- `--store` 落库：`page_kind: store`、`source_kind: official`、`url: https://pypi.org/project/<pkg>/`、`title` 为包名、facts 为 `version` 与（有则）`license`，`fetched_by` 为 `PyPI JSON API`；返回 `subject` 与 `stored`。
- 失败时把 `pypi.org` 记为失败并返回 `error/network_error`。

## 环境变量与权限

| 变量 | 作用 | 默认 |
| --- | --- | --- |
| `GITHUB_API_TOKEN` / `GITHUB_TOKEN` | GitHub REST 授权头 `Bearer <token>`；只发送到 `api.github.com`（直连或 Clash 代理），绝不发给镜像站 | 无 |
| `GITHUB_MIRROR` | 逗号分隔的镜像前缀列表 | `https://gh-proxy.com/,https://v4.gh-proxy.com/` |
| `CLASH_PROXY` | API 直连失败后的本地 HTTP 代理 | `http://127.0.0.1:7897` |
| `EVIDENCE_INSTALL_BROWSER` | 设为 `1` 时预先批准浏览器兜底安装 | 未批准 |

不要缓存密钥、带 token 的 URL、登录后页面或私有面板；`fetch` 只针对公开 API 和公开包元数据。
