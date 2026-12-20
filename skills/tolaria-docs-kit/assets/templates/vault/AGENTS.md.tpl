---
type: Meta
_organized: true
_width: wide
---

# AGENTS.md — 文档库协作规范

> 本文件约束 `{{VAULT_LABEL}}` 的笔记写作与维护。先读 [[README]] 了解内容范围，Tolaria 通用约定见 `TOLARIA.md`；构建与部署命令看仓库根目录的 `justfile`（可用 `uv run --project .scripts just --list` 列出全部配方）。

## 内容定位

- 结论优先：每块内容让读者先快速作出判断，再按需进入细节页看证据或步骤。
- 来源优先：功能、版本、价格、平台支持以官方文档与官方仓库为准；引用第三方评测或报道时标明「第三方」并附链接。
- 时效可查：涉及版本、价格、平台或「当前状态」时写明核对日期（如「截至 {{DATE}}」）。
- 不确定就标注：无法核实的写「待核实」并说明卡点，同时可在 frontmatter 加 `verification: 待核实`（需要时由项目自行在 `views/` 建汇总视图）；小节清空后删掉该字段。不要把推测写成事实。

## 通用文档规范

- 标题、正文与结论使用中文；文件名使用英文 kebab-case，一个文件只写一个主题。
- 每篇文档以合适的 `type` frontmatter 和唯一的中文 H1 开头，H1 只写主题名或产品名，不加「专题：」「操作手册：」等前缀；定位与范围放在紧随其后的首个引用块（构建时会提取为页面 `description`）。
- 所有笔记写 `_width: wide`；新笔记先选项目定义的 `type`，并保留 `related_to` 指向所属入口页。
- 站内笔记一律用 wikilink：`[[docs/<块>/index]]`、`[[docs/<块>/page|显示文字]]`，路径从 vault 根写起；不要写成 `[文字](docs/...)`。Markdown 链接语法只用于站外网址与 `attachments/` 资源。
- Markdown 超链接的 `[文字](url)` 中只写纯文本，不要嵌套行内代码、加粗或斜体；需要强调命令名时把行内代码放在链接外。
- 修改、移动或重命名笔记时，同步更新所有指向它的 wikilink；保留原文已有的官方网址，不得删除、缩写或凭记忆重写。
- 两个围栏代码块（` ``` `）不要直接相邻，中间至少隔一行正文（如「Windows 用：」「Linux 则：」）。
- 同类内容复用统一小节名，H2 尽量不超过 20 字，同一篇文档内同一小节名只出现一次。

## 类型与入口页

- 每个被笔记使用的 `type` 都必须在 `types/<kebab-case>.md` 有对应文档：frontmatter 写 `type: Type`、`_icon`、`_color`、`_order` 与 `_width: wide`，正文首个 H1 写类型名并说明用途、适用范围与写法；`types/` 不设 `index.md`，类型一览与颜色/图标登记在 `TOLARIA.md` 的「类型（Types）」一节，新增、重命名或删除 `type` 时同步维护类型文档与该表。
- `types/*.md` 中的 `_icon` / `_color` 会用于站点标题徽标；站点还需在 `.web/assets/icons/note-types/<icon>.svg` 放入同名 SVG（skill 不预置图标）。
- `Meta` 是本 skill 保留的类型：`type: Meta` 标记项目内部文档，不进入站点发布；对应文档为 `types/meta.md`。
- vault 根目录下的每个内容子目录都要有 `index.md` 作为入口页：`docs/index.md`、`docs/<内容块>/index.md`、`meta/index.md`；`types/` 不需要 `index.md`，资源目录 `attachments/`、`diagrams/` 除外。
- 每个内容块放在 `docs/<内容块>/`，必须有 `index.md` 作为入口页，并在根 `README.md` 的内容地图与 `docs/index.md` 中登记。
- `README.md` 与各目录 `index.md` 必须直接链接其全部直属子页面（或子目录的 `index.md`），否则 `--strict` 构建会报错。
- 入口页与汇总页不单独维护过期日期：`date` 取所有子页面中最新的日期，子页面更新后同步更新入口页。

## 内部文档（Meta）

仓库内部文档（构建、脚本、协作约定）与发布区分开，但仍在同一个 Tolaria vault 内：

- 仓库级规范放根目录（`AGENTS.md`、`TOLARIA.md`、可选的 `build-and-dist.md`）；工程约定文档统一放 `meta/`（与 `docs/` 平级，入口页 `meta/index.md`；Markdown、kebab-case）。统一写 `type: Meta` 与 `_width: wide`。
- `Meta` 是保留类型：`wiki_build.py` 只从 `README.md` 与 `docs/<内容块>/` 读取发布笔记，`meta/` 下的文档不参与发布；即使 `type: Meta` 的笔记放在 `docs/` 内容块目录里也会被跳过，`--strict` 不把它们当作必须链接的子页。
- 复用 Tolaria 的搜索与视图，不要在 `.scripts/` 等子目录再建 types/views/index 或独立构建体系；项目已生成 `types/` 类型文档，`views/` 仍按需自建。
- 工程文档多到影响内容 vault 浏览时，改用 `mode=code`（独立的 `docs-vault/`），而不是在代码目录里嵌套第二套 docs 系统。

## 发布、日期与草稿

- `README.md` 是发布区首页；`AGENTS.md`、`TOLARIA.md`、`build-and-dist.md`（如存在）、`meta/**`、`types/**` 以及 `type: Meta` 的笔记属于内部文档（不发布），不进入站点正文；不要在可发布笔记里用 wikilink 链接它们，也不要在发布区写入仓库内部命令、justfile 配方或脚本布局。
- 不要在源 frontmatter 里写站点生成器专用字段（`title`、`description`、`slug`、`lastmod`、`cascade`、`menu`、`seo` 等）；`weight`、`sidebar_order`、`sidebar_group_order` 是允许的排序字段。
- **未来日期即草稿**：Hugo 默认不构建 `date` 晚于当天的页面，且不报错、不警告。正式页面不要误写未来日期；需要打草稿时故意写未来日期，发布当天改回实际日期。
- **完整更新同步 `date`**：按官方资料完整核对并改写某篇笔记后，把 `date` 改为实际更新当天；只改错字、补断链等局部修订不必改日期。

## 侧边栏排序（weight 与分组）

同一目录下的子目录与普通页面如何排序，由「全站默认 → 目录 `index.md` 覆盖 → 单页显式 `weight`」三层决定，不要写死假设：

1. **排序策略 `sidebar_order`**（写在 `README.md` 或目录 `index.md` 的 frontmatter，也可用 `wiki_build.py --sidebar-order` 设全站默认）：
   - `links`（默认）：按入口页正文 wikilink 首次出现顺序；子目录与普通页面各自成组。此模式下子页面可写整数 `weight` 钉住位置，自动序号会跳过同目录已占用的 `weight`。
   - `links-interleaved`：严格按入口页 wikilink 首次出现顺序，子目录与页面可交错；同样支持显式 `weight` 钉住。
   - `weight`：按子项显式 `weight` 升序，未写的排后。
   - `title` / `filename` / `date-desc` / `date-asc`：按标题 / 文件名自然排序（`2` 在 `10` 前）或 `date` 排序（无日期排后）；由目录策略统一分配 `1..N`，忽略子页残留的 `weight`。
2. **组间顺序 `sidebar_group_order`**（写在 `README.md` 或目录 `index.md`，或 `--sidebar-group-order` 设全站默认）：
   - `auto`（默认）：按目录组与页面组各自最靠前的链接位置决定组序，平手时目录组在前。
   - `dirs-first`：同一目录下子目录组整体排在普通页面组之前。
   - `pages-first`：同一目录下普通页面组整体排在子目录组之前。

## 流程图（d2）

- 源码放 vault 的 `diagrams/<内容块>/`，文件名用 kebab-case；生成的 SVG 镜像到 `attachments/diagrams/`，不提交 Git、不手改 SVG，改图只改 `.d2`。
- 每个 `.d2` 开头写 `vars: { d2-config: { layout-engine: elk } }`，并在 vars 块后写 `# max-width: <px>`（单线窄图 340–420，带分支中等图 480–700，多列横向图 760–1000）。
- 节点标签每行控制在 14 字以内，用双引号普通文本加 `\n` 换行，「标题」与「说明」之间空一行；不要用 `|md` 富文本标签；结构简单时不设置颜色、字体等样式。
- 正文引用写 `![说明](attachments/diagrams/<内容块>/<图名>.svg)`；改完 `.d2` 运行 `.scripts/build_diagrams.py` 编译并校验。
