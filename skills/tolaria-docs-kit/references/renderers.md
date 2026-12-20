# 多渲染器扩展（以 Blume 为例）

`wiki_build.py` 默认用 Hugo + Hextra，但渲染器不是写死的：转换核心与渲染器通过 `Builder` 分层，未来可以接入 Blume、VitePress、Docusaurus、MkDocs 等任意静态站生成器，而不改动 vault 结构、wikilink 转换或侧边栏排序规则。

## 分层

- **渲染器无关核心**（见 `assets/templates/scripts/wiki_builders.py`）：vault 探测 `resolve_vault_root`、`load_notes`、frontmatter/H1/首屏引用块解析、`rewrite_links`、`required_children`、附件复制，以及 `content_tree` + `order_children` / `resolve_sidebar_order` 多策略排序。
- **渲染器层**：`Builder` 子类负责站点目录布局、页面文件名、路由、frontmatter 字段与侧边栏元数据输出；通过 `@register_builder` 注册后，`wiki_build.py --target <NAME>` 即可选用。
- **隔离参数**：`--site-dir` 让不同渲染器各自拥有独立站点目录（如 `.web/` 与 `.web-blume/`）；`build_diagrams.py --site-dir` 控制查找站点 `bin/`；`deploy_hugo.py --site-dir --out` 可部署输出目录不是 `public/` 的渲染器。

## `Builder` 扩展契约

| 成员 | 含义 | 默认值 |
| --- | --- | --- |
| `NAME` | `--target` 名称，必须非空 | 无 |
| `DEFAULT_SITE_DIR` | 相对 `--repo-root` 的默认站点目录 | 子类必须声明 |
| `CONTENT_SUBDIR` | 转换产物输出子目录 | `content` |
| `ATTACHMENT_SUBDIR` | 附件复制目标子目录 | `static/attachments` |
| `CLEAN_SUBDIRS` | 默认清理时额外删除的、相对站点目录的生成子目录 | `()`（Hugo 为 `public` / `resources`；Blume 为 `dist` / `.blume` / `.blume-verify`） |
| `clean_paths(repo_root, extra=())` | 返回默认清理要删除的完整路径；覆盖内容、附件与 `CLEAN_SUBDIRS` | 基于上述类属性；`--no-clean` 时跳过 |
| `INDEX_BASENAME` | 入口页输出文件名 | `index.md` |
| `DATE_KEY` | frontmatter 日期键 | `lastmod` |
| `TRAILING_SLASH` | 路由是否带尾斜杠 | `False` |
| `key_path` / `route_for` / `output_path` | 自定义 URL 与输出路径映射 | 基于 `docs/` 前缀映射 |
| `metadata` / `frontmatter` / `render` | 自定义页面字段与正文输出 | 通用 frontmatter + Markdown |
| `prepare` / `finish` | 渲染前准备与页面写完后生成站点元数据 | 空钩子 |

`wiki_builders.BUILDERS` 保存已注册的目标；`wiki_build.py` 直接读取该表，`DEFAULT_TARGET = "hugo"` 保持不变。

## Blume 示例

Blume 很适合作为例子：它在几乎所有渲染器差异点上都和 Hugo 不同，但可以完全复用共享核心。

| 维度 | Hugo + Hextra（默认） | Blume |
| --- | --- | --- |
| 站点目录 | `.web` | `.web-blume` |
| 内容输出 | `<site>/content/` | `<site>/docs/` |
| 附件输出 | `<site>/static/attachments/` | `<site>/public/attachments/` |
| 入口页文件名 | `_index.md` | `index.md` |
| 路由尾斜杠 | 带 `/` | 不带 `/` |
| 日期 frontmatter 键 | `lastmod` | `lastModified` |
| 首屏引用块 | 保留在正文，`description` 截到 240 字符 | 作为页面 `description` 与首屏 lead，正文去掉重复引用块 |
| 侧边栏顺序 | 每页 frontmatter `weight` | 每目录 `meta.ts` 的 `pages` 数组 |
| 构建产物目录 | `<site>/public/` | `<site>/dist/` |

在 `.scripts/wiki_builders.py` 顶部补充 `import json`，然后添加以下子类：

```python
@register_builder
class BlumeBuilder(Builder):
    """Render the vault as a Blume docs site."""

    NAME = "blume"
    DEFAULT_SITE_DIR = Path(".web-blume")
    CONTENT_SUBDIR = "docs"
    ATTACHMENT_SUBDIR = "public/attachments"
    CLEAN_SUBDIRS = ("dist", ".blume", ".blume-verify")
    DATE_KEY = "lastModified"

    def metadata(self, note: Note) -> dict[str, object]:
        data = super().metadata(note)
        if note.lead_quote:
            data["description"] = note.lead_quote
        return data

    def render(self, note: Note) -> str:
        if not note.lead_quote:
            return super().render(note)
        body = strip_leading_blockquote(note.body)
        return self.frontmatter(note) + body.rstrip() + "\n"

    def write_meta(self, out_root: Path, parent: str, dirs: list[str], pages: list[str], notes: dict[str, Note]) -> None:
        target = out_root if parent in ("", CONTENT_DIR) else out_root / parent.removeprefix(f"{CONTENT_DIR}/")
        index_key = ROOT_NOTE if parent in ("", CONTENT_DIR) else f"{parent}/index"
        index_note = notes.get(index_key)
        fallback = parent.rsplit("/", 1)[-1].replace("-", " ").title() if parent not in ("", CONTENT_DIR) else "首页"
        title = index_note.title if index_note else fallback
        ordered = order_children(parent, dirs, pages, notes, self.sidebar_order, self.sidebar_group_order)
        slugs = [key.removesuffix("/index").rsplit("/", 1)[-1] for key in ordered]
        lines = [
            'import { defineMeta } from "blume";',
            "",
            "export default defineMeta({",
            f"  title: {json.dumps(title, ensure_ascii=False)},",
            "  pages: [",
            *(f"    {json.dumps(slug, ensure_ascii=False)}," for slug in slugs),
            "  ],",
            "});",
            "",
        ]
        (target / "meta.ts").write_text("\n".join(lines), encoding="utf-8", newline="\n")

    def finish(self, notes: dict[str, Note], out: Path) -> None:
        for parent, (dirs, pages) in content_tree(notes).items():
            self.write_meta(out, parent, dirs, pages, notes)
```

要点：

- `meta.ts` 的页面顺序来自共享的 `order_children(...)`，因此 `weight`、`sidebar_order`、`sidebar_group_order` 在 Blume 与 Hugo 上语义完全一致。
- `strip_leading_blockquote` 只影响正文渲染，不改变 `Note` 的解析结果；不覆盖 `render` 的渲染器会像 Hugo 一样把引用块留在正文。
- `@register_builder` 会自动把 `"blume"` 写入 `BUILDERS`，无需改 `wiki_build.py`。

## 接入步骤

1. 把 `BlumeBuilder` 放进 `.scripts/wiki_builders.py`（并补 `import json`），运行 `wiki_build.py --target blume --strict` 验证转换结果。
2. 准备 `.web-blume/` 站点骨架（`blume.config.ts`、`theme.css`、`components/` 等），与 Hugo 的 `.web/` 互不干扰。
3. 在 `justfile` 中为额外渲染器增加配方，默认 `hugo-*` 不变：

   ```just
   blume-convert:
       uv run --project .scripts .scripts/wiki_build.py --target blume --strict

   [working-directory('.web-blume')]
   blume-build: blume-convert
       npm run build
   ```

   如果 Blume 的 `npm run build` 自带内容准备步骤，可改为直接消费转换得到的 `.web-blume/docs/`，或让 `blume-convert` 单独负责内容转换。
4. 需要发布该渲染器产物时，使用通用部署参数：`uv run --project .scripts .scripts/deploy_hugo.py --site-dir .web-blume --out .web-blume/dist`。

> 渲染器的配置、配方与项目专属操作说明写进内部 Meta 文档（如根目录的 `build-and-dist.md`，`type: Meta`），不要写进发布区 `docs/`；`docs/` 里的工具页只介绍公开渲染器本身。

## 增加更多渲染器

VitePress、Docusaurus、MkDocs 等渲染器按同一模式接入：

1. 继承 `Builder`，声明目录/文件名/日期键等类属性，按需覆盖 `metadata`、`render`、`route_for`、`finish`。
2. 用 `@register_builder` 装饰，使 `wiki_build.py --target <name>` 可选。
3. 为它准备独立站点目录与 `justfile` 配方；`--site-dir` 与 `deploy_hugo.py --out` 负责隔离与部署。
4. 共享层与文档规范（vault 布局、wikilink、排序策略、`--strict` 校验）保持不变。
