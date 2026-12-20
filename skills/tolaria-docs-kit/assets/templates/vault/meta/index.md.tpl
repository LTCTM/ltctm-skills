---
type: Meta
_organized: true
date: {{DATE}}
related_to:
  - "[[AGENTS]]"
_width: wide
---

# Meta 文档

> 本目录存放工程约定、构建与协作说明等内部 Meta 文档，与 `docs/` 平级，不进入站点发布。

## 入口

- [[AGENTS|文档库协作规范]]：笔记写作、排序与发布边界。
- [[TOLARIA|Tolaria 通用约定]]：Tolaria 本身的笔记格式、类型与视图约定。

## 目录约定

- 内部文档统一写 `type: Meta` 与 `_width: wide`，放在 `meta/` 下（与 `docs/` 平级）；类型说明见 [[types/meta]]。
- `meta/` 及其子目录都要有 `index.md` 入口页，由入口页用 wikilink 列出直属子页。
- 可发布笔记不要用 wikilink 链接本目录下的文档。
