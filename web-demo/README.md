# Browser demo

The real OrderDesk code running in the browser with [Pyodide](https://pyodide.org) (Python compiled to WebAssembly), on the Polish demo shop. Nothing is installed and nothing is sent.

```bash
npm pack pyodide@0.26.4 && tar xzf pyodide-0.26.4.tgz      # Pyodide files, once
python web-demo/build.py . package                          # bundle.json, library.js, py/
cp web-demo/py/python_stdlib.zip web-demo/py/python_stdlib.wasm
cd web-demo && python -m http.server                        # open http://localhost:8000
```

`index.html` is written for a host that adds the `<head>` (with `<meta charset="utf-8">`); to open it locally, add that line at the top. The browser build of Python has no `sqlite3`, so `demo.py` swaps the sales system for an in-memory book with the same methods.
