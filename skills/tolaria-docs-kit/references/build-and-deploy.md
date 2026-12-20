# 构建、部署与模板同步

> `init_project.py` / `build_installer.py` 与模板生成到项目的 `.scripts/` 脚本都遵守统一的机器调用契约：stdout 输出 JSON（`schema_version`、`ok`），失败时 stderr 输出 JSON 错误（`kind` / `code` / `message`）并以退出码区分用法错误（`2`）与运行 / 校验失败（`1`）。完整错误码与 JSON 示例见 [cli.md](cli.md)。

## 环境安装（`.init_hugo_env/install_hugo.py`）

单文件、仅 Python 标准库，不需要 `pip install`，也不依赖 `.scripts/.venv` 或 sidecar JSON（没有可用系统 Python 时，把下面的 `python` 换成 `uv run --no-project python`）：

```bash
# 安装或复用系统 Hugo（>= 0.146.0），并把 Hextra 与 d2 装进 .web/
python .init_hugo_env/install_hugo.py .web

# 强制使用站点内 Hugo（CI 推荐）
python .init_hugo_env/install_hugo.py .web --own

# 只读检查 / 查看计划（不会创建目录或写盘）
python .init_hugo_env/install_hugo.py .web --check
python .init_hugo_env/install_hugo.py .web --dry-run

# 固定版本或强制重装
python .init_hugo_env/install_hugo.py .web --tool-version hugo=0.172.4 --tool-version hextra=0.13.0 --force
```

- Hugo 支持 Windows amd64、Linux amd64/arm64；Hextra 装在 `.web/themes/hextra/`，版本记号写在 `.web/themes/hextra/.ltctm-hextra.version`。
- d2 优先复用 PATH 上可用的副本，否则装进 `.web/bin/`；脚本从不修改系统 Hugo。
- 下载走 `py-scaffold-kit` 的 `net.download`：优先使用已有下载器，缺失时在支持的平台上自动引导安装 aria2-next / aria2c 到 `~/.local/bin`，失败再回退标准库 `urllib`，并尝试 GitHub 镜像；版本查询缓存遵循 `LTCTM` 全局约定（`LTCTM-softwares/version-cache.sqlite`）。

## 转换器（`.scripts/wiki_build.py`）

```bash
uv run --project .scripts .scripts/wiki_build.py --strict
```

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--repo-root` | `.scripts/` 上级目录 | 仓库根（`.web/` 所在处） |
| `--root` | 自动探测 `<repo>/docs-vault/`，否则 `<repo>` | vault 根 |
| `--target` | `hugo` | 渲染器目标，取值来自 `wiki_builders.BUILDERS` 注册表（默认 `hugo`；新增方式见 [references/renderers.md](renderers.md)，如 Blume） |
| `--site-dir` | 随目标而定（Hugo 为 `.web`） | 站点目录，多个渲染器各自使用独立目录 |
| `--out` | `<site-dir>/<CONTENT_SUBDIR>`（Hugo 为 `content`） | 内容输出目录（相对路径按 `--repo-root` 解析） |
| `--sidebar-order` | `links` | 全站默认排序策略 |
| `--sidebar-group-order` | `auto` | 全站默认组序（`auto` / `dirs-first` / `pages-first`） |
| `--strict` | 关闭 | 把未解析 wikilink、入口页缺链、非法 `weight` / `sidebar_order`、站点专用 frontmatter 等告警视为失败；`type: Meta` 的笔记会被跳过，不参与发布与链接校验 |
| `--clean` / `--no-clean` | 默认开启清理 | 转换前先删除旧生成产物（内容输出、附件输出，以及渲染器的 `public`/`resources` 或 `dist`/`.blume`/`.blume-verify`），用于清除旧页面和旧附件；保留配置、模板与主题。`--no-clean` 跳过清理，仅适合本地快速预览 |

默认 Hugo 渲染器的路由规则：`README.md` → `/` 与 `_index.md`；`docs/<块>/index.md` → `/<块>/` 与 `<块>/_index.md`；`docs/<块>/page.md` → `/<块>/page/` 与 `<块>/page.md`。URL 会剥掉 `docs/` 前缀与存量 `01-` 数字前缀，并带尾斜杠。首页自动带 `cascade: { type: docs }`。其他渲染器由各自 `Builder` 的 `route_for` / `output_path` 定义路由与输出文件名。

## 流程图（`.scripts/build_diagrams.py`）

```bash
uv run --project .scripts .scripts/build_diagrams.py          # 增量编译 + 一致性校验
uv run --project .scripts .scripts/build_diagrams.py --check  # 只校验不编译
```

d2 查找顺序：`<repo_root>/<site_dir>/bin/d2(.exe)` → 系统 `PATH`。支持 `--repo-root`、`--root`、`--site-dir`。

## 部署（`.scripts/deploy_hugo.py`）

1. 复制根目录 `deploy.config.example.toml` 为 `deploy.config.toml`（已被 `.gitignore` 排除），填写：
   - `ssh_user`：SSH 登录用户名；
   - `host_env`：存放服务器主机名或 IP 的**环境变量名**；
   - `remote_base`：远端 `$HOME` 下的父目录（如 `sites`）；
   - `remote_name`：站点目录名。
2. 执行 `uv run --project .scripts just deploy`（或 `python .scripts/deploy_hugo.py --site-dir .web --config deploy.config.toml`；渲染器的产物不在 `<site-dir>/public` 时加 `--out <构建产物目录>`，例如 Blume 的 `--site-dir .web-blume --out .web-blume/dist`）。

部署脚本把 `<site-dir>/public/`（或 `--out` 指定目录）打成内存 tar.gz，经单条 SSH 连接传到远端，解包到同级临时目录后原子切换为 `$HOME/<remote_base>/<remote_name>`（旧目录先备份再删除）。远端只需要 `sh`、`tar`、`mktemp`，认证使用本机 SSH 私钥，非默认端口写在 `~/.ssh/config`。

## justfile 配方

| 配方 | 作用 |
| --- | --- |
| `just diagrams` / `just diagrams-check` | 编译并校验 d2 / 只校验 |
| `just pre-docs` | 文档转换前的产物钩子（`code` 模式默认调用 `app-dist`） |
| `just hugo-convert` | `diagrams` → `pre-docs` → `wiki_build.py --strict`；默认先清除旧生成物，可追加 `--no-clean` 保留 |
| `just hugo-dev` / `just hugo-build` | 本地预览 / 构建到 `.web/public`；默认先清除旧构建产物，可追加 `--no-clean` 保留旧产物 |
| `just install-hugo` | 内部走 `--no-project` 运行 `.init_hugo_env/install_hugo.py .web` |
| `just build`（`code` 模式） | `app-build` + `hugo-build` |
| `just deploy` | 构建并 SSH 发布 |
| `just test` / `just format-check` | 运行 `.scripts` 测试 / ruff 格式检查 |

`justfile` 会把 `.web/bin` 临时放到子进程 `PATH` 最前，因此 `hugo-dev` / `hugo-build` 优先使用项目内 Hugo。多渲染器项目可为额外渲染器增加独立配方（例如 Blume 的 `blume-convert` / `blume-build`），默认 `hugo-*` 配方不变；转换器通过 `--target` 选择渲染器、`--site-dir` 隔离站点目录，接入方式见 [references/renderers.md](renderers.md)。

> 本页的命令、justfile 配方与部署说明属于**内部 Meta 文档**范畴，应写在仓库根目录的 `build-and-dist.md` 或 `meta/*.md` 里（`meta/` 与 `docs/` 平级，`type: Meta`，不发布），不要混入发布区 `docs/` 的工具页或指南。

> `scaffolds` / `scaffolds-check` / `install-hugo` 的配方内部都用 `uv run --no-project python`，不依赖 `.scripts` 第三方依赖；但若外层写成 `uv run --project .scripts just install-hugo`，uv 会在启动 `just` 之前先同步 `.scripts/.venv`。裸机首次自举请直接运行 `install_hugo.py`，或用已有的全局 `just` / `uvx --from rust-just just install-hugo`，之后再执行需要 `.scripts` 环境的 `hugo-dev` / `hugo-build` / `test`。

## 模板维护

skill 内所有项目模板都放在 `assets/templates/` 下：

- `scripts/`：写入目标项目 `.scripts/` 的四个构建/部署脚本与 `pyproject.toml`。
- `init_hugo_env/install_hugo.py`：由 `py-scaffold-kit` 拼装的单文件环境安装脚本（通过配方 `embed_data` 内嵌 `install_hugo.json`，无 sidecar）。**不要手改**；业务积木、配方与文案在 `assets/installer-src/install_hugo/`，通用积木规则归 `py-scaffold-kit`。
- `site/`：写入 `.web/` 的 `hugo.yaml.tpl`、`layouts/`、`assets/` 与 `gitignore`。
- `vault/`、`mode-docs/`、`mode-code/`：文档库与两种根目录模式的模板；`*.tpl` 中的 `{{UPPER_SNAKE}}` 占位符由 `init_project.py` 渲染，`{{ .Title }}` 等 Hugo 模板语法保持原样。

修改模板或安装器配方后运行：

```bash
# 改了 assets/installer-src/ 时先重新拼装（自动调用 py-scaffold-kit 并校验分支纯度）
python <skill-dir>/scripts/build_installer.py

uv run --project <skill-dir> pytest
uv run --project <skill-dir> ruff check <skill-dir>/scripts <skill-dir>/tests
```
