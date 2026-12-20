---
type: Guide
date: {{DATE}}
related_to:
  - "[[docs/getting-started/index]]"
_width: wide
---

# {{PROJECT_TITLE}}

> {{SITE_DESCRIPTION}}

## 内容地图

- [[docs/getting-started/index|快速上手]]：了解本库的结构、写作约定与构建方式，从这里添加第一个主题。

## 维护约定

- 新增内容块时在 `docs/<内容块>/index.md` 建入口页，并在上方「内容地图」与 `docs/index.md` 中补一行链接。
- vault 根目录下的每个内容子目录都要有 `index.md`：`docs/index.md`、`docs/<内容块>/index.md`、`meta/index.md`；`types/` 不需要 `index.md`，资源目录 `attachments/`、`diagrams/` 除外。
- 每个 `type` 都要在 `types/<kebab-case>.md` 有对应说明文档（含 `_icon` 与 `_color`），类型一览与约定见 `TOLARIA.md`；新增类型时同步补充。
- 写作与排序规范见 `AGENTS.md`，Tolaria 约定见 `TOLARIA.md`；内部 Meta 文档入口见 `meta/index.md`。
