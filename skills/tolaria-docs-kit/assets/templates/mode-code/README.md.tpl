# {{PROJECT_TITLE}}

> 代码与文档同仓：程序在 `app/`，Tolaria 文档库在 `docs-vault/`，静态 Wiki 由 Hugo + Hextra 生成到 `.web/`。

## 目录结构

- `app/`：程序源码（Python 项目通常是一个独立的 uv 项目）。
- `docs-vault/`：Tolaria 文档库（`docs/`、`meta/`、`types/`、`attachments/`、`diagrams/`；每个内容块都有 `index.md`，`meta/` 入口页为 `meta/index.md`，`docs/` 本身与 `types/` 不需要 `index.md`，每个 `type` 在 `types/` 有含颜色与图标的说明文档，类型一览见 `docs-vault/TOLARIA.md`；`views/` 可按需自建），规范见 `docs-vault/AGENTS.md` 与 `docs-vault/TOLARIA.md`。
- `.init_hugo_env/install_hugo.py`：单文件环境安装脚本，把 Hugo extended、Hextra 与 d2 装进 `.web/`。
- `.scripts/`：文档转换、流程图校验与 SSH 部署脚本（uv 项目）。
- `.web/`：Hugo + Hextra 站点骨架与构建产物（`content/`、`public/` 等不入 Git）。
- `justfile`：代码与文档的统一命令入口。

## 常用入口

未全局安装 just 时，用 `uv run --project .scripts just <配方>` 调用；首次自举直接跑单文件脚本，不必先同步 `.scripts`：

- 安装文档工具链：`uv run --no-project python .init_hugo_env/install_hugo.py .web`（已装全局 just 时也可 `just install-hugo`）
- 本地预览文档：`uv run --project .scripts just hugo-dev`
- 构建文档：`uv run --project .scripts just hugo-build`（会先执行 `pre-docs` 产物钩子、编译 d2 流程图并做 `--strict` 校验）
- 代码与文档一起构建：`uv run --project .scripts just build`

具体配方以根目录 `justfile` 为准；协作分工见 `AGENTS.md`。
