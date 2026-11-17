"""Pack the OrderDesk package, the two demo shops and the demo glue into bundle.json."""

import json
import shutil
import sys
from pathlib import Path

repo = Path(sys.argv[1])
here = Path(__file__).parent
files = {}
for path in sorted((repo / "orderdesk").glob("*.py")):
    if path.name in ("app.py", "__main__.py"):
        continue
    files[f"orderdesk/{path.name}"] = path.read_text(encoding="utf-8")
for shop in ("demo", "demo-pl"):
    for path in sorted((repo / "data" / shop).rglob("*")):
        if path.is_file() and path.suffix in (".toml", ".txt"):
            files[f"data/{shop}/{path.relative_to(repo / 'data' / shop).as_posix()}"] = path.read_text(
                encoding="utf-8"
            )
files["demo.py"] = (here / "demo.py").read_text(encoding="utf-8")
shutil.copy(repo / "orderdesk" / "static" / "library.js", here / "library.js")  # the shared snippet editor
(here / "bundle.json").write_text(json.dumps(files, ensure_ascii=False), encoding="utf-8")

pyo = Path(sys.argv[2])
(here / "py").mkdir(exist_ok=True)
for name in ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"):
    shutil.copy(pyo / name, here / "py" / name)
print(len(files), "files,", sum(len(v) for v in files.values()), "chars")
