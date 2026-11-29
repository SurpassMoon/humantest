from dataclasses import dataclass
from html import escape
from pathlib import Path
from uuid import uuid4


@dataclass
class Entry:
    label: str
    seconds: float
    error: str = ""
    image: str = ""
    note: str = ""


class Report:
    def __init__(self, root, name):
        self.path = Path(root) / uuid4().hex
        self.path.mkdir(parents=True)
        self.name = name
        self.entries = []

    def add(self, entry):
        self.entries.append(entry)
        outcome = "FAIL" if entry.error else "PASS"
        print(f"{outcome} {entry.label} ({entry.seconds:.2f}s)", flush=True)
        for line in (entry.error, entry.note):
            if line:
                print(line, flush=True)

    def write(self):
        rows = []
        for entry in self.entries:
            result = "FAIL" if entry.error else "PASS"
            picture = (f'<a href="{entry.image}"><img src="{entry.image}" '
                       f'alt="{escape(entry.label, quote=True)}"></a>' if entry.image else "")
            rows.append(
                f"<tr><td>{escape(entry.label)}</td><td>{entry.seconds:.2f} s</td>"
                f"<td>{result}</td><td><pre>{escape(entry.error or entry.note)}</pre></td>"
                f"<td>{picture}</td></tr>"
            )
        result = "FAIL" if any(entry.error for entry in self.entries) else "PASS"
        trace = '<a href="trace.zip">Playwright trace</a>' if (self.path / "trace.zip").is_file() else ""
        text = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><title>{escape(self.name)} — {result}</title>
<style>
body {{ font: 16px system-ui; margin: 2rem; color: #202d39; }}
table {{ width: 100%; border-collapse: collapse; }}
td, th {{ border-bottom: 1px solid #d7e1e6; padding: .75rem; text-align: left; vertical-align: top; }}
tr:nth-child(even) {{ background: #f4f7f7; }}
pre {{ white-space: pre-wrap; overflow-wrap: anywhere; margin: 0; }}
img {{ width: min(22vw, 320px); border: 1px solid #d7e1e6; }}
</style>
<h1>{escape(self.name)} — {result}</h1>
<p>{trace}</p>
<table><thead><tr><th>Step</th><th>Time</th><th>Result</th><th>Details</th><th>Screenshot</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></html>"""
        path = self.path / "report.html"
        path.write_text(text, encoding="utf-8")
        return path
