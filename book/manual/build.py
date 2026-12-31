"""Build the printed manual of Agentic AI Engineering (A4 PDF, JoeDayz Academy layout).

The chapter READMEs stay the single source of the text. This script adds what a printed
manual needs around them: cover, contents, chapter openers, the "what you will learn",
summary and review boxes (from chapters/chNN.yaml), the lab box and numbered steps,
rendered Mermaid diagrams and the appendices.

    python book/manual/build.py            # writes book/dist/agentic-ai-engineering.pdf
    python book/manual/build.py --html     # also keeps the intermediate HTML

Needs: weasyprint, markdown-it-py, pygments, pyyaml, and the Mermaid CLI (mmdc) on PATH.
Fonts (Inter, DejaVu Sans Mono) are downloaded once to ~/.cache/agentic-book-fonts.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import re
import shutil
import subprocess
import sys
import textwrap
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from markdown_it import MarkdownIt
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound

MANUAL = Path(__file__).resolve().parent
BOOK = MANUAL.parent
ROOT = BOOK.parent
BUILD = MANUAL / "build"
DIST = BOOK / "dist"
REPO_URL = "https://github.com/joedayz/agentes-aws-azure"
FONT_DIR = Path.home() / ".cache" / "agentic-book-fonts"
FONT_SOURCES = {
    "inter": "https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip",
    "dejavu": "https://github.com/dejavu-fonts/dejavu-fonts/releases/download/version_2_37/dejavu-fonts-ttf-2.37.zip",
}

TITLE = "Agentic AI Engineering"
SUBTITLE = "Arquitectura, desarrollo, seguridad y operación de agentes inteligentes con AWS y Microsoft Azure"
MOTTO = "Deterministic where possible, agentic where necessary, defensible whenever consequential."
AUTHOR = "José Amadeo Díaz"
EDITION_DATE = "Diciembre de 2026"

PARTS = {
    1: ("Parte I", "Fundamentos de Agentic AI Engineering"),
    2: ("Parte II", "Implementación en cloud"),
    3: ("Parte III", "Production-Grade Agent Engineering"),
}

# (number, part, title, source folder relative to the repository root)
CHAPTERS = [
    (1, 1, "Agente o no", "book/part-1/ch01-agente-o-no"),
    (2, 1, "Modelos fundacionales", "book/part-1/ch02-modelos"),
    (3, 1, "Prompts como artefactos", "book/part-1/ch03-prompts"),
    (4, 1, "RAG", "book/part-1/ch04-rag"),
    (5, 1, "Herramientas", "book/part-1/ch05-herramientas"),
    (6, 1, "Patrones de arquitectura", "book/part-1/ch06-patrones"),
    (7, 1, "Memoria y estado", "book/part-1/ch07-memoria"),
    (8, 1, "Seguridad y evaluación básicas", "book/part-1/ch08-seguridad-evaluacion"),
    (9, 2, "Bedrock y Converse API", "aws/01-bedrock-modelos"),
    (10, 2, "Prompts y Guardrails", "aws/02-bedrock-prompt-guardrails"),
    (11, 2, "Knowledge Bases", "aws/03-bedrock-knowledge-bases"),
    (12, 2, "Agente con Converse, Lambda y Knowledge Base", "aws/04-agente-converse-lambda-kb"),
    (13, 2, "Strands Agents", "aws/05-strands-agents-sdk"),
    (14, 2, "AgentCore", "aws/06-agentcore-runtime"),
    (15, 2, "Multiagente en AWS", "aws/07-multi-agente"),
    (16, 2, "Observabilidad, evaluación e IaC en AWS", "aws/08-observabilidad-evals-iac"),
    (17, 2, "Azure OpenAI en Foundry", "azure/01-azure-openai-foundry"),
    (18, 2, "Content Safety", "azure/02-content-safety"),
    (19, 2, "Azure AI Search", "azure/03-ai-search-rag"),
    (20, 2, "Foundry Agent Service", "azure/04-foundry-agent-service"),
    (21, 2, "Microsoft Agent Framework", "azure/05-agent-framework"),
    (22, 2, "Functions y Logic Apps", "azure/06-functions-logic-apps"),
    (23, 2, "Multiagente en Azure", "azure/07-multi-agente"),
    (24, 2, "Observabilidad, evaluación e IaC en Azure", "azure/08-observabilidad-evals-iac"),
    (25, 3, "Arquitectura empresarial de agentes y de soluciones", "book/part-3/ch25-architecture"),
    (26, 3, "Agent Security Engineering", "book/part-3/ch26-security"),
    (27, 3, "Agent Evaluation & Testing Engineering", "book/part-3/ch27-evaluation"),
    (28, 3, "State, Memory & Durable Execution", "book/part-3/ch28-durable"),
    (29, 3, "Enterprise Integration & Interoperability", "book/part-3/ch29-interop"),
    (30, 3, "AgentOps, SRE & Production Engineering", "book/part-3/ch30-agentops"),
    (31, 3, "AI Governance, Risk & Compliance", "book/part-3/ch31-governance"),
    (32, 3, "Enterprise Agentic Support Platform", "book/part-3/ch32-platform"),
]

# Sections that belong to the laboratory instead of the theory.
LAB_SECTIONS_BOOK = ("Laboratorio", "Evidencia")
LAB_SECTIONS_COURSE = ("Prerrequisitos", "Paso a paso", "Limpieza")
# A one-paragraph "Objetivo" is replaced by "Qué aprenderás" and the lab box; a longer one
# (lists, diagrams) is kept under this title.
OBJECTIVE_KEPT_AS = "Visión general"


@dataclass
class Chapter:
    number: int
    part: int
    title: str
    folder: str
    meta: dict
    preamble: str = ""
    sections: list[tuple[str, str]] = field(default_factory=list)

    @property
    def nn(self) -> str:
        return f"{self.number:02d}"

    @property
    def is_course(self) -> bool:
        return not self.folder.startswith("book/")

    @property
    def anchor(self) -> str:
        return f"ch{self.nn}"


# ---------------------------------------------------------------- markdown helpers

FENCE_RE = re.compile(r"^(\s*)(```|~~~)")
LINK_RE = re.compile(r"(?<!!)\[([^\]\n]+)\]\(([^)\s]+)\)")
NAV_RE = re.compile(r"^\[(Libro|Índice)\]\(")


def split_fences(text: str):
    """Yield (is_code, chunk) so that rewrites never touch fenced code."""
    buf, in_code, marker = [], False, ""
    for line in text.split("\n"):
        m = FENCE_RE.match(line)
        if m and (not in_code or m.group(2) == marker):
            if not in_code:
                if buf:
                    yield False, "\n".join(buf)
                buf, in_code, marker = [line], True, m.group(2)
            else:
                buf.append(line)
                yield True, "\n".join(buf)
                buf, in_code = [], False
            continue
        buf.append(line)
    if buf:
        yield in_code, "\n".join(buf)


def outside_code(text: str, fn) -> str:
    return "\n".join(chunk if code else fn(chunk) for code, chunk in split_fences(text))


def parse_sections(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Split a README into its preamble and its level-2 sections (fence aware)."""
    preamble, sections, title, buf = [], [], None, []
    in_code = False
    for line in text.split("\n"):
        if FENCE_RE.match(line):
            in_code = not in_code
        if not in_code and line.startswith("## "):
            if title is None:
                preamble = buf
            else:
                sections.append((title, "\n".join(buf).strip()))
            title, buf = line[3:].strip(), []
            continue
        buf.append(line)
    if title is None:
        preamble = buf
    else:
        sections.append((title, "\n".join(buf).strip()))
    return "\n".join(preamble).strip(), sections


def load_chapter(number, part, title, folder) -> Chapter:
    meta_file = MANUAL / "chapters" / f"ch{number:02d}.yaml"
    meta = yaml.safe_load(meta_file.read_text(encoding="utf-8"))
    if meta.get("number") != number:
        raise SystemExit(f"{meta_file}: number {meta.get('number')} does not match {number}")
    text = (ROOT / folder / "README.md").read_text(encoding="utf-8")
    lines = text.split("\n")
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    lines = [l for l in lines if not NAV_RE.match(l) and l.strip() != f"> *{MOTTO}*"]
    preamble, sections = parse_sections("\n".join(lines))
    return Chapter(number, part, title, folder, meta, preamble, sections)


class LinkMap:
    """Turn repository-relative links into chapter anchors or GitHub URLs."""

    def __init__(self, chapters: list[Chapter]):
        self.by_readme = {(ROOT / c.folder / "README.md").resolve(): c for c in chapters}
        self.plain = {(ROOT / "INDEX.md").resolve(), (BOOK / "README.md").resolve(), (ROOT / "README.md").resolve()}

    def rewrite(self, text: str, base: Path) -> str:
        def repl(m):
            label, href = m.group(1), m.group(2)
            if href.startswith(("http://", "https://", "mailto:")):
                return m.group(0)
            if href.startswith("#"):
                return label
            path_part, _, _frag = href.partition("#")
            target = (base / path_part).resolve()
            if target in self.by_readme:
                return f"[{label}](#{self.by_readme[target].anchor})"
            if target in self.plain:
                return label
            try:
                rel = target.relative_to(ROOT).as_posix()
            except ValueError:
                return label
            kind = "tree" if target.is_dir() else "blob"
            return f"[{label}]({REPO_URL}/{kind}/main/{rel})"

        return outside_code(text, lambda chunk: LINK_RE.sub(repl, chunk))


# ---------------------------------------------------------------- lab steps

STEP_RE = re.compile(r"^(\d+)\.\s+(.*)$")
BOLD_TITLE_RE = re.compile(r"^\*\*(.+?)\*\*[.:]?\s*(.*)$")


def split_step_title(text: str) -> tuple[str, str]:
    m = BOLD_TITLE_RE.match(text)
    if m:
        return m.group(1).rstrip(".:"), m.group(2)
    if text.endswith(":") and len(text) <= 110:
        return text[:-1], ""
    head, sep, rest = text.partition(". ")
    if sep and len(head) <= 80 and head.count("`") % 2 == 0:
        return head, rest
    lead, colon, tail = text.partition(": ")
    if colon and len(lead) <= 80 and lead.count("`") % 2 == 0:
        return lead, tail[:1].upper() + tail[1:]
    if sep and len(head) <= 100:
        return head, rest
    if len(text) <= 100:
        return text.rstrip("."), ""
    return "", text


def steps_to_headings(body: str, start: int) -> tuple[str, int]:
    """Top-level numbered items become "Paso N — título" headings, like the printed labs."""
    out, lines, i, n, in_code = [], body.split("\n"), 0, start, False
    while i < len(lines):
        line = lines[i]
        if FENCE_RE.match(line) and not line.startswith(" "):
            in_code = not in_code
        m = None if in_code else STEP_RE.match(line)
        if not m:
            out.append(line)
            i += 1
            continue
        width = len(m.group(1)) + 2
        j, cont = i + 1, []
        while j < len(lines):
            nxt = lines[j]
            if nxt.strip() == "":
                cont.append("")
            elif nxt.startswith(" "):
                cont.append(nxt[width:] if nxt.startswith(" " * width) else nxt.lstrip())
            else:
                break
            j += 1
        n += 1
        title, rest = split_step_title(m.group(2))
        heading = f"Paso {n} — {title}" if title else f"Paso {n}"
        out += ["", f'<h3 class="step">{md_inline(heading)}</h3>', ""]
        if rest:
            out += [rest, ""]
        out += cont
        i = j
    return "\n".join(out), n


# ---------------------------------------------------------------- rendering

class CodeFormatter(HtmlFormatter):
    def wrap(self, source):
        return source


def highlight_code(code: str, lang: str, _attrs) -> str:
    try:
        lexer = get_lexer_by_name(lang) if lang else TextLexer()
    except ClassNotFound:
        lexer = TextLexer()
    body = highlight(code, lexer, CodeFormatter(nowrap=True))
    return f'<pre class="hl"><code>{body}</code></pre>'


MD = MarkdownIt("commonmark", {"html": True, "highlight": highlight_code, "typographer": False}).enable("table")


def md(text: str) -> str:
    return MD.render(text)


def md_inline(text: str) -> str:
    return MD.renderInline(text)


class Diagrams:
    """Collect Mermaid blocks, render them once to PNG (cached by content) and number them."""

    CONFIG = {
        "theme": "base",
        "themeVariables": {
            "fontFamily": "Helvetica, Arial, sans-serif",
            "fontSize": "15px",
            "primaryColor": "#eef7fa",
            "primaryBorderColor": "#00a8d0",
            "primaryTextColor": "#06303f",
            "secondaryColor": "#f3f7e4",
            "tertiaryColor": "#ffffff",
            "lineColor": "#06303f",
            "clusterBkg": "#f6fafb",
            "clusterBorder": "#c9dfe6",
            "edgeLabelBackground": "#ffffff",
            "actorBkg": "#eef7fa",
            "actorBorder": "#00a8d0",
            "noteBkgColor": "#f3f7e4",
            "noteBorderColor": "#c8d880",
        },
    }
    SCALE = 3

    def __init__(self):
        self.dir = BUILD / "mermaid"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.config = BUILD / "mermaid-config.json"
        self.config.write_text(json.dumps(self.CONFIG), encoding="utf-8")
        self.pending: dict[str, str] = {}

    def path_for(self, source: str) -> Path:
        digest = hashlib.sha256((json.dumps(self.CONFIG) + source).encode()).hexdigest()[:16]
        png = self.dir / f"{digest}.png"
        if not png.exists():
            self.pending[str(png)] = source
        return png

    def render_pending(self):
        if not self.pending:
            return
        if not shutil.which("mmdc"):
            raise SystemExit("mmdc (Mermaid CLI) is required: npm install -g @mermaid-js/mermaid-cli")

        def run(item):
            png, source = item
            src = Path(png).with_suffix(".mmd")
            src.write_text(source, encoding="utf-8")
            res = subprocess.run(["mmdc", "-i", str(src), "-o", png, "-s", str(self.SCALE), "-b", "white",
                                  "-c", str(self.config), "-q"], capture_output=True, text=True)
            if res.returncode != 0:
                raise SystemExit(f"mmdc failed for {src}:\n{res.stderr[-2000:]}")

        print(f"rendering {len(self.pending)} diagrams", file=sys.stderr)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(run, self.pending.items()))
        self.pending.clear()

    @staticmethod
    def width_css(png: Path) -> str:
        from PIL import Image

        with Image.open(png) as im:
            return f"width:{im.width / Diagrams.SCALE:.0f}px"


MERMAID_RE = re.compile(r"^([ \t]*)```mermaid\n(.*?)\n\1```[ \t]*$", re.S | re.M)


class Renderer:
    def __init__(self, chapters: list[Chapter]):
        self.links = LinkMap(chapters)
        self.diagrams = Diagrams()
        self.figures: list[tuple[str, Path, str]] = []  # placeholder, png, caption

    def section_md(self, ch: Chapter, title: str, body: str) -> str:
        """Mermaid blocks become numbered figures; their caption is the section title."""

        def repl(m):
            idx = sum(1 for f in self.figures if f[0].startswith(f"@@FIG-{ch.nn}-")) + 1
            png = self.diagrams.path_for(textwrap.dedent(m.group(2)))
            key = f"@@FIG-{ch.nn}-{idx}@@"
            caption = f"<b>Figura {ch.number}.{idx}</b> {html.escape(strip_md(title))}."
            self.figures.append((key, png, caption))
            return f"\n{m.group(1)}{key}\n"

        body = MERMAID_RE.sub(repl, body)
        return self.links.rewrite(body, ROOT / ch.folder)

    def finish(self, document: str) -> str:
        self.diagrams.render_pending()
        for key, png, caption in self.figures:
            fig = (f'<figure class="diagram"><img src="{png.as_uri()}" style="{Diagrams.width_css(png)}">'
                   f"<figcaption>{caption}</figcaption></figure>")
            document = document.replace(f"<p>{key}</p>", fig).replace(key, fig)
        return document


def strip_md(text: str) -> str:
    return re.sub(r"[`*_]", "", text)


def esc(text: str) -> str:
    return html.escape(text, quote=True)


# ---------------------------------------------------------------- page builders

def tiles_svg(variant: int) -> str:
    """Four rounded tiles; one of them is tilted and coloured, as on the chapter openers."""
    accent = ["#c8d880", "#ffffff", "#c8d880"][variant % 3]
    return f"""<svg class="tiles" viewBox="0 0 130 130" xmlns="http://www.w3.org/2000/svg">
  <rect x="2" y="22" width="52" height="52" rx="8" fill="#06303f"/>
  <rect x="2" y="78" width="52" height="52" rx="8" fill="#06303f"/>
  <rect x="62" y="78" width="52" height="52" rx="8" fill="#06303f"/>
  <rect x="66" y="12" width="52" height="52" rx="8" fill="{accent}" transform="rotate(9 92 38)"/>
</svg>"""


def cover_art_svg() -> str:
    """Cover illustration: tiles as a supervisor, three agents and their tools, joined by edges."""
    navy2, navy3, cyan, lime, white = "#0b4457", "#0f5a70", "#00a8d0", "#c8d880", "#ffffff"

    def tile(x, y, fill, glyph, size=62, rot=0):
        cx, cy = x + size / 2, y + size / 2
        g = []
        if glyph == "graph":
            pts = [(cx, cy - 15), (cx - 15, cy + 12), (cx + 15, cy + 12)]
            for (ax, ay) in pts[1:]:
                g.append(f'<line x1="{pts[0][0]}" y1="{pts[0][1]}" x2="{ax}" y2="{ay}" stroke="#06303f" stroke-width="3.5"/>')
            for (ax, ay) in pts:
                g.append(f'<circle cx="{ax}" cy="{ay}" r="7.5" fill="#06303f"/>')
        elif glyph == "dots":
            for dx in (-11, 11):
                for dy in (-11, 11):
                    g.append(f'<rect x="{cx + dx - 8}" y="{cy + dy - 8}" width="16" height="16" rx="4" fill="#06303f" opacity="0.85"/>')
        elif glyph == "faint":
            for dx in (-11, 11):
                for dy in (-11, 11):
                    g.append(f'<rect x="{cx + dx - 8}" y="{cy + dy - 8}" width="16" height="16" rx="4" fill="#ffffff" opacity="0.12"/>')
        elif glyph == "check":
            g.append(f'<path d="M{cx - 14} {cy} l9 10 l19 -21" fill="none" stroke="#06303f" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>')
        elif glyph == "lines":
            for k, w in enumerate((30, 22, 26)):
                g.append(f'<rect x="{cx - 15}" y="{cy - 12 + k * 10}" width="{w}" height="5" rx="2.5" fill="#06303f" opacity="0.85"/>')
        transform = f' transform="rotate({rot} {cx} {cy})"' if rot else ""
        return f'<g{transform}><rect x="{x}" y="{y}" width="{size}" height="{size}" rx="11" fill="{fill}"/>{"".join(g)}</g>'

    edges = [((300, 98), (138, 196)), ((300, 98), (300, 196)), ((300, 98), (462, 196)),
             ((138, 227), (138, 312)), ((300, 227), (219, 312)), ((462, 227), (462, 312)), ((462, 227), (381, 312))]
    lines = "".join(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="#1d6f86" stroke-width="2.5" stroke-dasharray="1 7" stroke-linecap="round"/>' for a, b in edges)
    tiles = [
        tile(266, 30, lime, "graph", size=70, rot=-8),
        tile(107, 165, cyan, "dots"), tile(269, 165, white, "dots"), tile(431, 165, cyan, "dots"),
        tile(27, 165, navy2, "faint"), tile(511, 165, navy2, "faint"),
        tile(107, 296, navy3, "lines"), tile(188, 296, lime, "check"), tile(350, 296, navy3, "lines"),
        tile(431, 296, lime, "dots"), tile(27, 296, navy2, "faint"), tile(269, 296, navy2, "faint"), tile(511, 296, navy2, "faint"),
    ]
    return (f'<svg class="art" viewBox="0 0 600 380" xmlns="http://www.w3.org/2000/svg">{lines}{"".join(tiles)}</svg>')


def cover() -> str:
    logo = (MANUAL / "assets" / "logo-dark.png").as_uri()
    return f"""<section class="cover">
  <img class="logo" src="{logo}">
  {cover_art_svg()}
  <div class="text">
    <p class="kicker">Libro y manual del curso</p>
    <h1>{TITLE}</h1>
    <p class="subtitle">{SUBTITLE}</p>
    <p class="motto">{MOTTO}</p>
    <p class="author"><b>Autor</b> {AUTHOR}</p>
  </div>
</section>"""


def colophon() -> str:
    logo = (MANUAL / "assets" / "logo-light.png").as_uri()
    repo = REPO_URL.removeprefix("https://")
    return f"""<section class="colophon"><div class="block">
  <img src="{logo}">
  <h2>{TITLE}</h2>
  <p>Libro y manual del curso · {EDITION_DATE}</p>
  <p class="label">Edición</p><p>JoeDayz Academy</p>
  <p class="label">Autor</p><p>{AUTHOR}</p>
  <p class="label">Repositorio del curso</p><p><a href="{REPO_URL}">{repo}</a></p>
  <p class="legal">Amazon Web Services, Amazon Bedrock, Microsoft Azure, Azure OpenAI, OpenAI, Terraform, OpenTelemetry,
  OWASP, NIST y los demás nombres de productos citados son marcas de sus respectivos titulares.</p>
</div></section>"""


def toc(chapters: list[Chapter], appendices: list[tuple[str, str]]) -> str:
    def row(num, label, anchor, cls=""):
        return (f'<tr class="{cls}"><td class="num">{num}</td><td class="t"><a href="#{anchor}">{label}</a></td>'
                f'<td class="pg"><a href="#{anchor}"></a></td></tr>')

    def part(title):
        return f'<tr class="part"><td colspan="3">{title}</td></tr>'

    rows = ['<section class="toc front"><p class="runhead">Contenido</p><h1 class="section">Contenido</h1><table class="toc-table">',
            row("", "Antes de empezar: uso del manual y entorno", "antes")]
    current = None
    for ch in chapters:
        if ch.part != current:
            current = ch.part
            label, name = PARTS[ch.part]
            rows.append(part(f"{label}. {esc(name)}"))
        rows.append(row(ch.nn, esc(ch.title), ch.anchor))
        rows.append(row("", f'<span class="labnum">Lab {ch.nn}</span>{md_inline(ch.meta["lab"]["title"])}',
                        f"{ch.anchor}-lab", "toc-lab"))
    rows.append(part("Apéndices"))
    rows += [row("", esc(name), anchor) for anchor, name in appendices]
    rows.append("</table></section>")
    return "\n".join(rows)


def before_you_start() -> str:
    text = (MANUAL / "front" / "antes-de-empezar.md").read_text(encoding="utf-8")
    return (f'<section class="front" id="antes"><p class="runhead">Antes de empezar</p>'
            f'<h1 class="section">Antes de empezar</h1>{md(text)}</section>')


def opener(ch: Chapter) -> str:
    label, _ = PARTS[ch.part]
    lab = ch.meta["lab"]["title"]
    return f"""<section class="opener" id="{ch.anchor}">
  <div class="big">{ch.nn}</div>
  {tiles_svg(ch.part - 1)}
  <table class="map">
    <tr><td class="k">Teoría</td><td class="v">Conceptos, decisiones y repaso</td><td class="pg"><a href="#{ch.anchor}-theory"></a></td></tr>
    <tr><td class="k">Laboratorio {ch.nn}</td><td class="v">{md_inline(lab)}</td><td class="pg"><a href="#{ch.anchor}-lab"></a></td></tr>
  </table>
  <div class="band">
    <p class="kicker">Capítulo {ch.nn} · {label}</p>
    <h1>{esc(ch.title)}</h1>
    <p class="sub">{md_inline(ch.meta["subtitle"])}</p>
  </div>
</section>"""


def is_lab_section(ch: Chapter, title: str) -> bool:
    """Lab sections by convention, or the ones a chapter lists in `lab.sections`."""
    if "sections" in ch.meta["lab"]:
        return title in ch.meta["lab"]["sections"]
    names = LAB_SECTIONS_COURSE if ch.is_course else LAB_SECTIONS_BOOK
    return any(title == n or title.startswith(n + ":") for n in names)


def theory(ch: Chapter, r: Renderer) -> str:
    meta = ch.meta
    parts = [f'<section class="theory" id="{ch.anchor}-theory">',
             f'<p class="runhead">Capítulo {ch.nn} · {esc(ch.title)}</p>',
             "<h2>Qué aprenderás</h2>",
             '<p class="learn-intro">Al terminar este capítulo podrás:</p><ul>']
    items = meta["learn"]
    for k, item in enumerate(items):
        parts.append(f"<li>{md_inline(item)}{'.' if k == len(items) - 1 else ';'}</li>")
    parts.append("</ul>")
    if ch.preamble and not ch.is_course:
        parts.append(md(r.section_md(ch, ch.title, ch.preamble)))
    for title, body in ch.sections:
        if is_lab_section(ch, title):
            continue
        if title == "Objetivo":
            if "\n\n" not in body.strip():
                continue
            title = OBJECTIVE_KEPT_AS
        parts.append(f"<h2>{md_inline(title)}</h2>")
        parts.append(md(r.section_md(ch, title, body)))
    parts.append("<h2>Resumen</h2><ul>")
    parts += [f"<li>{md_inline(s)}</li>" for s in meta["summary"]]
    parts.append('</ul><div class="review"><h3>Preguntas de repaso</h3><ol>')
    parts += [f"<li>{md_inline(q['q'])}</li>" for q in meta["questions"]]
    parts.append("</ol></div><h2>Laboratorio</h2>")
    parts.append(f'<p>Sigue el <a href="#{ch.anchor}-lab">Laboratorio {ch.nn}: {md_inline(meta["lab"]["title"])}</a>.</p>')
    parts.append("</section>")
    return "\n".join(parts)


def course_notes(preamble: str) -> list[tuple[str, str]]:
    """The "Costo estimado: ..." and "Limpieza: ..." lines of a course lesson, for the lab box."""
    notes = []
    for para in re.split(r"\n\s*\n|\s(?=Limpieza:)", preamble):
        para = " ".join(para.split())
        for key in ("Costo estimado", "Limpieza"):
            if para.startswith(key + ":"):
                notes.append((key, para[len(key) + 1:].strip()))
    return notes


def lab(ch: Chapter, r: Renderer) -> str:
    meta = ch.meta["lab"]
    folder = ch.folder
    files = (f"<b>Carpetas</b> <code>{folder}/start</code> · <code>{folder}/solution</code>"
             if (ROOT / folder / "start").is_dir() else f"<b>Carpeta</b> <code>{folder}</code>")
    notes = "".join(f'<p class="note"><b>{esc(k)}.</b> {md_inline(v)}</p>' for k, v in course_notes(ch.preamble)) if ch.is_course else ""
    parts = [f'<section class="lab" id="{ch.anchor}-lab">',
             f'<p class="runhead">Lab {ch.nn} · {esc(strip_md(meta["title"]))}</p>',
             f"""<div class="labbox"><span class="chip">Laboratorio {ch.nn}</span><h1>{md_inline(meta["title"])}</h1>
<div class="grid"><div class="cell main"><p class="label">Objetivo</p><p class="val">{md_inline(meta["objective"])}</p></div>
<div class="cell"><p class="label">Alcance</p><p class="val">{md_inline(meta["scope"])}</p></div></div>
<div class="sep"></div><p class="label">Archivos de la práctica</p><p class="files">{files}</p>{notes}</div>"""]
    step = 0
    for title, body in ch.sections:
        if not is_lab_section(ch, title):
            continue
        body = r.section_md(ch, title, body)
        if title.startswith("Paso a paso"):
            body, step = steps_to_headings(body, step)
            if title != "Paso a paso":
                parts.append(f"<h2>{md_inline(title)}</h2>")
        elif title != "Laboratorio":
            parts.append(f"<h2>{md_inline(title)}</h2>")
        parts.append(md(body))
    parts.append("</section>")
    return "\n".join(parts)


def appendix_adrs() -> str:
    rows = []
    for f in sorted((BOOK / "docs" / "adr").glob("ADR-*.md")):
        text = f.read_text(encoding="utf-8")
        head = text.split("\n", 1)[0].lstrip("# ").strip()
        ident, _, title = head.partition(":")
        status = re.search(r"\*\*Estado:\*\*\s*(.+)", text)
        where = re.search(r"\*\*Capítulo o componente:\*\*\s*(.+)", text)
        link = f"{REPO_URL}/blob/main/{f.relative_to(ROOT).as_posix()}"
        rows.append(f"| [{ident.strip()}]({link}) | {title.strip()} | {status.group(1).strip() if status else ''} | "
                    f"{where.group(1).strip() if where else ''} |")
    table = "| ADR | Decisión | Estado | Capítulo o componente |\n|---|---|---|---|\n" + "\n".join(rows)
    intro = ("Cada decisión de arquitectura del libro está registrada como un ADR en `book/docs/adr`, con su contexto, "
             "las opciones consideradas y sus consecuencias. Esta tabla las resume; el texto completo está en el repositorio.")
    return (f'<section class="appendix" id="ap-adr"><p class="runhead">Apéndice A. Registro de decisiones</p>'
            f'<h1 class="section">Apéndice A. Registro de decisiones</h1>{md(intro)}{md(table)}</section>')


def appendix_glossary() -> str:
    terms = yaml.safe_load((MANUAL / "front" / "glossary.yaml").read_text(encoding="utf-8"))
    items = "".join(f"<dt>{esc(t['term'])}</dt><dd>{md_inline(t['def'])}</dd>" for t in sorted(terms, key=lambda t: t["term"].lower()))
    return (f'<section class="appendix" id="ap-glossary"><p class="runhead">Apéndice B. Glosario</p>'
            f'<h1 class="section">Apéndice B. Glosario</h1><dl class="glossary">{items}</dl></section>')


def appendix_answers(chapters: list[Chapter]) -> str:
    parts = ['<section class="appendix answers" id="ap-answers"><p class="runhead">Apéndice C. Respuestas</p>',
             '<h1 class="section">Apéndice C. Respuestas a las preguntas de repaso</h1>']
    for ch in chapters:
        parts.append(f'<h3>Capítulo {ch.nn}. {esc(ch.title)}</h3><ol>')
        parts += [f"<li>{md_inline(q['a'])}</li>" for q in ch.meta["questions"]]
        parts.append("</ol>")
    parts.append("</section>")
    return "\n".join(parts)


# ---------------------------------------------------------------- fonts and output

def ensure_fonts() -> dict[str, Path]:
    inter = FONT_DIR / "inter" / "extras" / "ttf"
    mono = FONT_DIR / "dejavu" / "dejavu-fonts-ttf-2.37" / "ttf"
    for name, folder in (("inter", inter), ("dejavu", mono)):
        if folder.is_dir():
            continue
        print(f"downloading font {name}", file=sys.stderr)
        data = urllib.request.urlopen(FONT_SOURCES[name], timeout=60).read()
        zipfile.ZipFile(io.BytesIO(data)).extractall(FONT_DIR / name)
    return {"inter": inter, "mono": mono}


def font_css(fonts: dict[str, Path]) -> str:
    faces = []
    for weight, style, file in [(400, "normal", "Inter-Regular"), (400, "italic", "Inter-Italic"),
                                (500, "normal", "Inter-Medium"), (600, "normal", "Inter-SemiBold"),
                                (700, "normal", "Inter-Bold"), (700, "italic", "Inter-BoldItalic")]:
        faces.append(f'@font-face {{ font-family: "Inter"; font-weight: {weight}; font-style: {style}; '
                     f'src: url("{(fonts["inter"] / (file + ".ttf")).as_uri()}"); }}')
    for weight, file in [(600, "InterDisplay-SemiBold"), (700, "InterDisplay-Bold"), (900, "InterDisplay-Black")]:
        faces.append(f'@font-face {{ font-family: "Inter Display"; font-weight: {weight}; '
                     f'src: url("{(fonts["inter"] / (file + ".ttf")).as_uri()}"); }}')
    for weight, file in [(400, "DejaVuSansMono"), (700, "DejaVuSansMono-Bold")]:
        faces.append(f'@font-face {{ font-family: "DejaVu Sans Mono"; font-weight: {weight}; '
                     f'src: url("{(fonts["mono"] / (file + ".ttf")).as_uri()}"); }}')
    return "\n".join(faces)


def build(keep_html: bool, only: set[int] | None) -> Path:
    chapters = [load_chapter(*c) for c in CHAPTERS if not only or c[0] in only]
    r = Renderer(chapters)
    appendices = [("ap-adr", "Apéndice A. Registro de decisiones"), ("ap-glossary", "Apéndice B. Glosario"),
                  ("ap-answers", "Apéndice C. Respuestas a las preguntas de repaso")]
    body = [cover(), colophon(), toc(chapters, appendices), before_you_start()]
    for ch in chapters:
        body += [opener(ch), theory(ch, r), lab(ch, r)]
    body += [appendix_adrs(), appendix_glossary(), appendix_answers(chapters)]
    css = font_css(ensure_fonts()) + "\n" + (MANUAL / "style.css").read_text(encoding="utf-8")
    document = (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{TITLE}</title>'
                f'<meta name="author" content="{AUTHOR} · JoeDayz Academy"><style>{css}</style></head>'
                f"<body>{''.join(body)}</body></html>")
    document = r.finish(document)
    BUILD.mkdir(parents=True, exist_ok=True)
    DIST.mkdir(parents=True, exist_ok=True)
    if keep_html:
        (BUILD / "manual.html").write_text(document, encoding="utf-8")
    from weasyprint import HTML

    out = DIST / "agentic-ai-engineering.pdf"
    HTML(string=document, base_url=str(MANUAL)).write_pdf(out)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--html", action="store_true", help="keep the intermediate HTML in book/manual/build")
    ap.add_argument("--only", type=int, nargs="*", help="build only these chapter numbers (for previews)")
    args = ap.parse_args(argv)
    out = build(args.html, set(args.only) if args.only else None)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
