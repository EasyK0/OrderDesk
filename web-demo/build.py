"""Build the browser demo: python web-demo/build.py <unpacked pyodide package> <output folder>."""

import json
import shutil
import sys
from pathlib import Path

here = Path(__file__).parent
repo = here.parent
pyodide, site = Path(sys.argv[1]), Path(sys.argv[2])
files = {name: here / name for name in ("demo.py", "notes-pl.toml")}
for path in sorted((repo / "orderdesk").glob("*.py")):
    if path.name not in ("app.py", "__main__.py"):
        files[f"orderdesk/{path.name}"] = path
for shop in ("demo", "demo-pl"):
    for path in sorted((repo / "data" / shop).rglob("*")):
        if path.suffix in (".toml", ".txt"):
            files[f"data/{path.relative_to(repo / 'data').as_posix()}"] = path
bundle = {name: path.read_text(encoding="utf-8") for name, path in files.items()}

(site / "py").mkdir(parents=True, exist_ok=True)
(site / "bundle.json").write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
for path in (here / "index.html", here / "samples.json", repo / "orderdesk" / "static" / "library.js"):
    shutil.copy(path, site)
for name in ("pyodide.js", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"):
    shutil.copy(pyodide / name, site / "py")
shutil.copy(here / "pyodide-notice.txt", site / "py" / "NOTICE.txt")
print(len(bundle), "files packed into", site)
