---
type: Type
_icon: lock
_color: "#6b7280"
_order: 2
_width: wide
---

# Meta

> 内部元文档类型：用于仓库内部规范、构建说明与协作约定，不进入站点发布。

## 适用范围

- 仓库级规范（`AGENTS.md`、`TOLARIA.md`）与 `meta/` 下的工程约定文档（如构建、脚本、justfile 配方说明）。
- 不应出现在可发布正文里的内部说明。

## 写法约定

- frontmatter 统一写 `type: Meta` 与 `_width: wide`。
- 文件名使用英文 kebab-case，放在 `meta/`（与 `docs/` 平级，入口页 `meta/index.md`）或仓库根目录的规范文件。
- 可发布笔记不要用 wikilink 链接 Meta 文档。
- 类型徽标：图标 `lock`，颜色 `#6b7280`（类型一览见 `TOLARIA.md`）；站点标题徽标需在 `.web/assets/icons/note-types/lock.svg` 放同名 SVG。
