---
type: Guide
date: {{DATE}}
related_to:
  - "[[README]]"
_width: wide
---

# 文档

> 发布区内容索引：汇总 `docs/` 下的全部内容块，供 Tolaria 导航使用（站点构建从各内容块的 `index.md` 读取，不使用本页）。

## 内容块

- [[docs/getting-started/index|快速上手]]：了解本库的结构、写作约定与构建方式，从这里添加第一个主题。

## 目录约定

- 每个内容块放在 `docs/<内容块>/` 下，入口页固定为 `index.md`。
- 新增内容块后在本页与根目录 `README.md` 的内容地图中同步登记。
- 可发布笔记使用的每个 `type` 都要在 `types/<kebab-case>.md` 有对应说明文档（含 `_icon` 与 `_color`），类型一览与约定见 `TOLARIA.md`。
