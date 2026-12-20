---
type: Meta
_organized: true
_width: wide
---

# TOLARIA.md — Tolaria Vault 通用约定

本目录是一个 [Tolaria](https://github.com/refactoringhq/tolaria) vault。项目级写作与构建规则见同目录的 `AGENTS.md`；本文件只记录 Tolaria 本身的通用约定。

## 核心约定

- 笔记就是 Markdown 文件，一篇文件只写一个主题。
- 用正文第一个 H1 作为笔记标题；Tolaria 在笔记列表、wikilink 和搜索中使用该标题。
- 在 frontmatter 的 `type:` 字段中记录笔记类型。
- `type: Meta` 保留给项目内部文档（不进入站点发布）；其他类型由项目按需定义，每个 `type` 都必须在 `types/` 下有对应说明文档（含 `_icon` 与 `_color`），类型一览与约定维护在本文件「类型（Types）」一节；`views/` 仍为可选、按需创建。
- 所有笔记（包括 `AGENTS.md` 与新建笔记）都在 frontmatter 写 `_width: wide`，不要只依赖应用层默认宽度。
- 正文与 frontmatter 字段都用 wikilink（`[[...]]`）建立连接。
- 优先用类型（types）与关系（relationships）组织知识；文件夹只用于内容分块，不要把文件夹当作语义来源。
- Tolaria 会递归读取所有子目录，新建笔记默认放在 vault 根目录，整理时再按主题归入 `docs/<内容块>/`（内部 Meta 文档归入与 `docs/` 平级的 `meta/`）。
- vault 根目录下的每个内容子目录都要有 `index.md` 入口页（`docs/index.md`、`docs/<内容块>/index.md`、`meta/index.md`）；`types/` 是类型文档目录，不需要 `index.md`（类型一览写在本文件）；`attachments/` 与 `diagrams/` 是资源目录，不写笔记。
- 保存的视图放在 `views/*.yml`。
- `attachments/` 是资源目录，不是笔记；正文引用其中的文件，但不要把它当成笔记或类型。
- 以下划线 `_` 开头的 frontmatter 属性（如 `_width`、`_icon`、`_color`、`_order`）通常由 Tolaria 管理，除非用户明确要求，否则不要改动或批量重命名。

## 笔记格式

```yaml
---
type: Guide
related_to: "[[README]]"
status: Active
date: 2026-01-01
_width: wide
---

# 示例笔记

正文内容。
```

## 类型（Types）

类型本身是普通笔记，统一存放在 `types/<kebab-case>.md`，frontmatter 写 `type: Type`，用正文首个 H1 声明类型名。每个被笔记使用的 `type` 都必须有一份对应的类型文档：frontmatter 给出 `_icon` 与 `_color`，正文说明用途、适用范围与写法。`types/` 不需要 `index.md`，类型一览与约定统一维护在本节；新增、重命名或删除类型时同步更新对应类型文档与本表。类型文档中的空属性会成为新建同类型笔记时的占位符，已有值会成为默认值。

| type | 说明 | `_icon` | `_color` | 类型文档 |
| --- | --- | --- | --- | --- |
| `Guide` | 指南与入口页 | `compass` | `#3b82f6` | `types/guide.md` |
| `Meta` | 内部元文档（不发布） | `lock` | `#6b7280` | `types/meta.md` |

```yaml
---
type: Type
_icon: compass
_color: "#3b82f6"
_order: 0
_list_properties_display:
  - related_to
_sort: "title:asc"
related_to:
_width: wide
---

# Guide
```

常用类型元数据：`_icon` / `_color` / `_order`、`_sidebar_label`、`_list_properties_display`、`_sort`、`template`、`view`、`visible`。编辑已有类型时保留原有的键名风格，不要批量规范化下划线键。站点标题徽标还要求 `.web/assets/icons/note-types/<icon>.svg` 存在与 `_icon` 同名的 SVG；skill 不预置图标，项目按类型文档给出的 `_icon` 名称自行放入。

## 关系（Relationships）

任何值里包含 `[[wikilinks]]` 的 frontmatter 属性都会被 Tolaria 视为关系。常用键名有 `related_to`、`belongs_to`、`has`，也可以自定义。单值用带引号的 wikilink，多值用 YAML 列表：

```yaml
related_to: "[[docs/example/index]]"
```

编辑已有笔记时保留它正在使用的关系标签，不要为了统一而批量改写。

## Wikilinks

- `[[filename]]` 或 `[[Note Title]]`：按文件名或标题链接。
- `[[filename|显示文字]]`：自定义显示文字。
- 路径式链接从 vault 根写起（如 `[[docs/example/index]]`），不要写 `./` 或前导 `/`。

## 视图（Views）

视图文件放在 `views/*.yml`，文件名用 kebab-case（文件名即稳定的视图 ID）。不要创建 JSON 视图或 `.view.json` 文件。

```yaml
name: 待核实清单
icon: circle-alert
color: "#f59e0b"
sort: "modified:asc"
filters:
  all:
    - field: verification
      op: equals
      value: 待核实
```

规则要点：
- `name` 必填；`icon`、`color`、`sort` 可选。`sort` 格式为 `option:direction`，内置 `modified`、`created`、`title`、`status`，自定义属性用 `property:<属性名>`。
- `filters` 根节点必须恰好是一个 `all:` 或一个 `any:` 组。
- 条件字段为 `field`、`op`、`value`；`field` 可用内置字段（`type`、`status`、`title`、`favorite`、`body`）或本库实际使用的 frontmatter 键。
- 操作符：`equals`、`not_equals`、`contains`、`not_contains`、`any_of`、`none_of`、`is_empty`、`is_not_empty`、`before`、`after`；`any_of` / `none_of` 的 `value` 必须是 YAML 列表。
- `equals` / `not_equals` / `contains` / `not_contains` 可配 `regex: true`；关系过滤可直接用 `"[[...]]"`。

## 文件名

统一使用英文 kebab-case（如 `my-note-title.md`），一个文件一篇笔记。

## Agent 操作边界

- 按上述 frontmatter、H1 与 wikilink 约定创建和编辑笔记、类型与视图。
- 不要凭文件夹推断笔记类型；不要把 `attachments/` 里的文件当笔记处理。
- 不要静默覆盖已有的自定义 `AGENTS.md` 或修改 Tolaria 应用级配置。
- 需要了解 Tolaria 产品行为（Portent 组织模型、Inbox、归档、AutoGit 等）时，查阅 Tolaria 应用会话提供的内置文档。
