---
type: Guide
date: {{DATE}}
related_to:
  - "[[README]]"
_width: wide
---

# 快速上手

> 本内容块演示一个标准入口页的结构；替换成你的第一个主题即可。

## 目录约定

- 每个主题在 `docs/<主题>/` 下建目录，入口页固定命名为 `index.md`；vault 根目录下的每个内容子目录也都要有 `index.md`（`docs/index.md`、`meta/index.md`），`types/` 不需要 `index.md`。
- 入口页正文用 wikilink 列出全部直属子页面，侧边栏顺序默认按链接出现顺序排列。
- 每个 `type` 在 `types/<kebab-case>.md` 有对应说明文档并给出 `_icon` 与 `_color`，类型一览见 `TOLARIA.md`；本页使用 `Guide` 类型，说明见 `types/guide.md`（类型文档不随站点发布）。
- 图片、附件与构建产物放在 `attachments/`；d2 流程图源码放在 `diagrams/`；内部 Meta 文档放在与 `docs/` 平级的 `meta/`。

## 下一步

- 复制本目录为 `docs/my-topic/`，修改 `index.md` 的 H1、摘要与链接。
- 在根目录 `README.md` 的内容地图中登记新主题。
