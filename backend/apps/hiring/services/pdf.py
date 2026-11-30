"""HTML → PDF with WeasyPrint (approved library). Templates render with Django's engine and
autoescape on, so candidate-entered text cannot inject markup."""

from __future__ import annotations

from django.template import Context, Engine

_engine = Engine(autoescape=True)

BASE_CSS = """
@page { size: A4; margin: 18mm 16mm; }
body { font-family: "DejaVu Sans", sans-serif; font-size: 10.5pt; color: #1f2933; }
h1 { font-size: 17pt; margin: 0 0 6pt; }
h2 { font-size: 12.5pt; margin: 14pt 0 4pt; }
table { border-collapse: collapse; width: 100%; }
td, th { border: 0.6pt solid #cbd2d9; padding: 4pt 6pt; text-align: left; }
.muted { color: #616e7c; font-size: 9pt; }
"""


def inr(value) -> str:
    """Indian digit grouping: 850000 -> 8,50,000."""
    n = int(value or 0)
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if n < 0 else "") + s


def render_html(template: str, context: dict) -> str:
    return _engine.from_string(template).render(Context(context))


def to_pdf(html: str) -> bytes:
    from weasyprint import CSS, HTML

    return HTML(string=html).write_pdf(stylesheets=[CSS(string=BASE_CSS)])
