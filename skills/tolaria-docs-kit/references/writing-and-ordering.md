# 写作约定与多策略侧边栏排序

## Frontmatter 字段速查

| 字段 | 写在哪 | 作用 | 是否进入 Hugo |
| --- | --- | --- | --- |
| `type` | 所有笔记 | 笔记类型；每个 type 必须在 `types/<kebab-case>.md` 有对应说明文档，frontmatter 给出 `_icon` / `_color`，正文说明用途与写法（站点还需对应的 `.web/assets/icons/note-types/<icon>.svg` 才渲染标题徽标）；`Meta` 为保留类型（内部文档，不发布）；类型一览与颜色/图标登记在 `TOLARIA.md`（`types/` 不需要 `index.md`） | `Meta` 跳过；其余转换为 `type: docs` 与 `params.noteType` |
| `date` | 可发布笔记 | `lastmod`；**晚于当天的日期会被 Hugo 静默跳过（草稿开关）** | 是（`lastmod`） |
| `related_to` | 笔记 / 类型 | Tolaria 关系，指向所属入口页 | 否 |
| `_width: wide` | 所有笔记 | Tolaria 宽屏编辑 | 否 |
| `verification: 待核实` | 待核实笔记 | 可选自定义字段；需要时由项目自行在 `views/` 建汇总视图 | 否（仅作标记） |
| `weight` | 任意可发布页 / 入口页 | 显式整数侧边栏权重（见下方优先级） | 是（`weight`） |
| `sidebar_order` | `README.md` / `index.md` | 当前目录的排序策略 | 否（转换器消费） |
| `sidebar_group_order` | `README.md` / `index.md` | 当前目录的「目录组 vs 页面组」顺序 | 否（转换器消费） |

禁止在源 frontmatter 里写 `title`、`description`、`slug`、`lastmod`、`cascade`、`menu`、`seo`、`sidebar` 等站点专用字段：`title` 取自正文第一个 H1（代码块内的 `#` 不算），`description` 取自正文首个引用块（截到 240 字符，正文保留该引用块）。

## 三层排序优先级

对每一层目录（顶层内容块由根 `README.md` 控制，子目录由该目录的 `index.md` 控制）：

1. **全站默认**：`wiki_build.py --sidebar-order <策略> --sidebar-group-order <组序>`。
2. **目录覆盖**：`README.md` 或 `index.md` 的 `sidebar_order` / `sidebar_group_order` 只影响该目录的直接子项，不影响其他目录。
3. **单页 `weight`**：在 `links`、`links-interleaved`、`weight` 策略下，子项写了整数 `weight` 就直接使用该值；自动分配的序号从 `1` 开始并**跳过同目录已被占用的 `weight`**。

排序逻辑位于渲染器共享层 `content_tree()` / `order_children()`：Hugo 渲染器把结果写成每页 frontmatter 的 `weight`，Blume 等其他渲染器可以把同一顺序写成各自格式（如每目录 `meta.ts` 的 `pages` 数组），因此换渲染器不会改变侧边栏语义。

## 七种 `sidebar_order` 策略

假设 `docs/guide/` 下有子目录 `sub-a/`、`sub-b/` 和页面 `a.md`、`b.md`：

| 策略 | 行为 | 显式 `weight` 是否钉住 |
| --- | --- | --- |
| `links`（默认） | 子目录与普通页面各自成组；组内按 `index.md` 正文 wikilink 首次出现顺序，未链接项排最后按自然文件名排序；组间顺序由 `sidebar_group_order` 决定 | 是，自动序号跳过已占用值 |
| `links-interleaved` | 严格按 `index.md` 正文 wikilink 首次出现顺序排列，子目录与页面可交错；未链接项排最后 | 是 |
| `weight` | 按子项显式 `weight` 升序；未写 `weight` 的排后 | 是 |
| `title` | 按 H1 标题自然排序（`第2章` 在 `第10章` 前） | 否，统一分配 `1..N` |
| `filename` | 按文件名自然排序（`01-intro` 在 `02-setup` 前） | 否，统一分配 `1..N` |
| `date-desc` | 按 `date` 从新到旧，无日期排后 | 否，统一分配 `1..N` |
| `date-asc` | 按 `date` 从旧到新，无日期排后 | 否，统一分配 `1..N` |

> 为什么 `title` / `date-*` / `filename` 忽略子页 `weight`：既然目录明确指定了按标题或日期排序，就不应让历史遗留的 `weight` 字段静默破坏该顺序。需要个别钉住时请用 `links` 或 `weight` 策略。

## 三种 `sidebar_group_order` 组序

仅当子目录与普通页面需要分组或打破平局时生效：

- `auto`（默认）：在 `links` 模式下，按目录组与页面组各自**最靠前的 wikilink 位置**决定哪组在前；平手时目录组在前。在 `weight` 等其他模式下作为同分时的平局规则（目录在前）。
- `dirs-first`：同一目录下，子目录组整体排在普通页面组之前。
- `pages-first`：同一目录下，普通页面组整体排在子目录组之前。

### 示例

`docs/guide/index.md`：

```yaml
---
type: Guide
sidebar_order: links
sidebar_group_order: pages-first
---
```

对应的 `docs/guide/index.md` 正文：

```markdown
# 指南

- [[docs/guide/intro|先看这篇]]
- [[docs/guide/advanced/index|进阶专题]]
```

效果：普通页面组整体排在子目录组之前；页面组内 `intro` 在最前，目录组内 `advanced` 排在所有普通页面之后。

## Wikilink 与附件规则

- 站内链接写 `[[docs/<块>/page]]` 或 `[[docs/<块>/page|显示文字]]`，也支持 `[[文件名]]`（同名唯一时）与 `#锚点`。
- 代码块与行内代码里的 `[[...]]` 不会被转换。
- 未解析的 wikilink 在 `--strict` 下会导致构建失败；`README.md` 或 `index.md` 未直接链接的直属子页也会触发 `--strict` 失败。
- 附件引用写 `![图](attachments/diagrams/<块>/<名>.svg)` 或 `[文件](attachments/<路径>)`，转换后统一变为 `/attachments/...`。

## d2 流程图约定

- 每个 `.d2` 以 `vars: { d2-config: { layout-engine: elk } }` 开头，下一行写 `# max-width: <px>`。
- 节点标签用双引号普通文本，每行不超过 14 字，「标题」与「说明」之间空一行；不用 `|md` 富文本。
- 运行 `.scripts/build_diagrams.py` 会检查：缺 `# max-width`、缺 SVG、SVG 过期、孤儿 SVG、笔记引用不存在的附件、生成了 SVG 但没有任何笔记引用。
