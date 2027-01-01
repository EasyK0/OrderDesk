# Browser demo

The real OrderDesk code running in the browser with [Pyodide](https://pyodide.org) (Python compiled to WebAssembly). English by default, `?lang=pl` for the Polish demo shop. Nothing is installed and nothing is sent.

```bash
npm pack pyodide@314.0.8 && tar xzf pyodide-314.0.8.tgz    # Pyodide files, once
python web-demo/build.py package site                       # the finished page, in site/
python -m http.server -d site                               # open http://localhost:8000
```

`samples.json` holds the sample emails of both languages and what each one should lead to; `tests/test_web_demo.py` checks them. The browser build of Python has no `sqlite3`, so `demo.py` swaps the sales system for an in-memory book with the same methods. The program writes its notes in English; `notes-pl.toml` holds what the Polish page shows instead. `.github/workflows/pages.yml` builds and publishes the page from `main`.

The published page includes files of [Pyodide](https://github.com/pyodide/pyodide) (Mozilla Public License 2.0), which contain [CPython](https://github.com/python/cpython) and its standard library ([PSF licence](https://www.python.org/psf/license/)). `pyodide-notice.txt` says so and is published next to them as `py/NOTICE.txt`; update the versions in it together with Pyodide.
