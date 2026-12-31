"""Controls for the printed manual (book/manual/build.py).

They check the inputs and the text transformations, not the PDF: rendering needs WeasyPrint,
the fonts and the Mermaid CLI, and runs with `python book/manual/build.py`.
"""
import importlib.util
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("markdown_it")
pytest.importorskip("pygments")

BOOK = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("manual_build", BOOK / "manual" / "build.py")
build = importlib.util.module_from_spec(spec)
sys.modules["manual_build"] = build
spec.loader.exec_module(build)

CHAPTERS = [build.load_chapter(*c) for c in build.CHAPTERS]


def test_every_chapter_has_its_metadata_and_source():
    assert [c.number for c in CHAPTERS] == list(range(1, 33))
    for ch in CHAPTERS:
        assert (build.ROOT / ch.folder / "README.md").is_file()
        assert ch.sections, ch.folder


@pytest.mark.parametrize("ch", CHAPTERS, ids=lambda c: c.nn)
def test_chapter_metadata_follows_the_manual_format(ch):
    meta = ch.meta
    assert meta["subtitle"].strip()
    assert 4 <= len(meta["learn"]) <= 6
    assert all(i[0].islower() and not i.endswith((".", ";")) for i in meta["learn"])
    assert 3 <= len(meta["summary"]) <= 5 and all(s.endswith(".") for s in meta["summary"])
    assert 3 <= len(meta["questions"]) <= 5
    assert all(q["q"].strip() and q["a"].strip() for q in meta["questions"])
    assert {"title", "objective", "scope"} <= set(meta["lab"])
    text = repr(meta)
    assert "—" not in text, "the house style avoids em-dashes in prose"


@pytest.mark.parametrize("ch", CHAPTERS, ids=lambda c: c.nn)
def test_every_chapter_has_a_laboratory_section(ch):
    assert any(build.is_lab_section(ch, t) for t, _ in ch.sections), ch.folder


def test_course_lessons_put_cost_and_cleanup_in_the_lab_box():
    for ch in (c for c in CHAPTERS if c.is_course):
        keys = [k for k, _ in build.course_notes(ch.preamble)]
        assert keys == ["Costo estimado", "Limpieza"], ch.folder


@pytest.mark.parametrize("text, expected", [
    ("**Listar modelos.** En `01_list_models.py` completa el TODO.", ("Listar modelos", "En `01_list_models.py` completa el TODO.")),
    ("Verifica la CLI y el acceso a Bedrock:", ("Verifica la CLI y el acceso a Bedrock", "")),
    ("Completa `04_tool_use.py`. Verás `stopReason: tool_use`.", ("Completa `04_tool_use.py`", "Verás `stopReason: tool_use`.")),
    ("Lee `dataset.json`: seis casos con la pregunta, las herramientas que debe usar y los textos que debe contener la respuesta. Uno más.",
     ("Lee `dataset.json`", "Seis casos con la pregunta, las herramientas que debe usar y los textos que debe contener la respuesta. Uno más.")),
])
def test_step_titles(text, expected):
    assert build.split_step_title(text) == expected


def test_numbered_steps_become_headings_and_keep_their_code():
    body = "Intro.\n\n1. **Crear.** Ejecuta:\n   ```bash\n   echo 1. no\n   ```\n2. Compara con `solution/` si algo falla.\n"
    out, n = build.steps_to_headings(body, 0)
    assert n == 2
    assert "Paso 1 — Crear" in out and "Paso 2 — Compara con" in out
    assert "```bash\necho 1. no\n```" in out


def test_links_become_chapter_anchors_or_repository_urls():
    links = build.LinkMap(CHAPTERS)
    base = build.ROOT / "book" / "part-1" / "ch01-agente-o-no"
    text = "[sig](../ch02-modelos/README.md) [ev](evidence.md) [libro](../../README.md)\n```\n[x](evidence.md)\n```"
    out = links.rewrite(text, base)
    assert "[sig](#ch02)" in out
    assert f"[ev]({build.REPO_URL}/blob/main/book/part-1/ch01-agente-o-no/evidence.md)" in out
    assert re.search(r"(^| )libro( |$)", out.split("\n")[0])
    assert "[x](evidence.md)" in out, "code blocks are left untouched"
