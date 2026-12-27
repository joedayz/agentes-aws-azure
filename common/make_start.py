"""Build start/ files from solution/ files.

Code between '# >>> SOLUTION: <hint>' and '# <<< SOLUTION' is replaced by a TODO
comment plus 'pass' on the same indentation.
Usage: python common/make_start.py <lesson_dir>
"""
import re
import sys
from pathlib import Path

lesson = Path(sys.argv[1])
pattern = re.compile(r"^([ \t]*)# >>> SOLUTION: (.*)\n.*?^[ \t]*# <<< SOLUTION\n", re.S | re.M)

for src in sorted((lesson / "solution").glob("*.py")):
    text = pattern.sub(lambda m: f"{m.group(1)}# TODO: {m.group(2)}\n{m.group(1)}raise NotImplementedError\n", src.read_text())
    (lesson / "start" / src.name).write_text(text)
    print(f"start/{src.name}")
