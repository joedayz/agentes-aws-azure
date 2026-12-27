"""Build start/ files from solution/ files.

Code between '# >>> SOLUTION: <hint>' and '# <<< SOLUTION' is replaced by a TODO
comment plus 'pass' on the same indentation.
Usage: python common/make_start.py <lesson_dir> [solution_relative_path:start_relative_name ...]
"""
import re
import sys
from pathlib import Path

lesson = Path(sys.argv[1])
pattern = re.compile(r"^([ \t]*)# >>> SOLUTION: ([^\n]*)\n.*?^[ \t]*# <<< SOLUTION\n", re.S | re.M)

extras = [(lesson / "solution" / a.split(":")[0], lesson / "start" / a.split(":")[1]) for a in sys.argv[2:]]
sources = [(p, lesson / "start" / p.name) for p in sorted([*(lesson / "solution").glob("*.py"), *(lesson / "solution").glob("*.sh")])] + extras

for src, dest in sources:
    original = src.read_text()
    stop = 'echo "Complete the TODO above, then run this script again." >&2; exit 1' if src.suffix == ".sh" else "raise NotImplementedError"
    text = pattern.sub(lambda m: f"{m.group(1)}# TODO: {m.group(2)}\n{m.group(1)}{stop}\n", original)
    expected = original.count("# >>> SOLUTION")
    if text.count("# TODO:") != expected or "SOLUTION" in text:
        sys.exit(f"{src.name}: expected {expected} blocks replaced, markers left over")
    dest.write_text(text)
    print(dest.relative_to(lesson))
