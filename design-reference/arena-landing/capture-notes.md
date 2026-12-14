# Arena landing capture

- Source: https://01a15d9c-47e4-7242-b423-8614424e0ea0.arena.site/
- Snapshot: `index.html` (14,743 bytes)
- The fetched document is Arena's preview wrapper: it uses an embedded iframe, a compact floating banner, Inter/system typography, a light `#f5f5f5` shell, and responsive full-viewport iframe sizing.
- The page's inner design is not exposed as same-origin HTML by the fetch response; the wrapper references `?embed=true`.
- Requested image candidates under `/images/` returned HTTP 404, so production uses a local CSS gradient/pattern fallback and does not hotlink Arena assets.
