"""Helpers for the chapter controls.

Every chapter has a lab.py, so chapter modules are loaded by path under a unique name
(ch01_lab, ch02_lab, ...) to avoid one chapter's module shadowing another's.
"""
import importlib.util
import sys
from pathlib import Path

BOOK = Path(__file__).parent.parent
PART_1 = BOOK / "part-1"


def chapter_module(chapter_dir: str, module: str = "lab", part: str = "part-1"):
    folder = BOOK / part / chapter_dir
    name = f"{chapter_dir.split('-')[0]}_{module}"
    if name in sys.modules:
        return sys.modules[name]
    sys.path.insert(0, str(folder))          # lets the chapter import its sibling modules
    try:
        spec = importlib.util.spec_from_file_location(name, folder / f"{module}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(folder))
