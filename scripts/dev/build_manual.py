"""The user manual as web pages: docs/product/USER_MANUAL*.md -> frontend/public/manual/{en,ar}.html.

The pages are opened from the menu of SIRALOOM and are delivered in the package. Run it after changing the text.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "frontend/public/manual"
STYLE = """body{margin:0;background:#f5efe9;color:#33241f;font:16px/1.65 system-ui,'Segoe UI','Noto Sans Arabic',Tahoma,sans-serif}
main{max-width:860px;margin:0 auto;background:#fff;padding:40px 48px 80px}h1{font-size:30px;margin-top:0}h2{margin-top:48px;border-top:1px solid #eadfd7;padding-top:28px}
a{color:#8a4f49}nav ol{columns:2;padding-inline-start:22px}table{border-collapse:collapse;width:100%;margin:16px 0;font-size:15px}
th,td{border:1px solid #eadfd7;padding:8px 10px;text-align:start;vertical-align:top}th{background:#f7f0eb}img{max-width:100%;border:1px solid #eadfd7;border-radius:8px}
blockquote{margin:20px 0;padding:12px 18px;background:#f7f0eb;border-inline-start:4px solid #8a4f49}code{background:#f7f0eb;padding:1px 5px;border-radius:4px;direction:ltr;unicode-bidi:embed}
@media(max-width:700px){main{padding:20px 16px 60px}nav ol{columns:1}table{display:block;overflow-x:auto}}@media print{body{background:#fff}main{max-width:none;padding:0}h2{break-after:avoid}img,tr{break-inside:avoid}}"""


def inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)


def convert(source: str, language: str) -> str:
    out: list[str] = []
    chapters: list[str] = []
    title = ""
    for block in re.split(r"\n\s*\n", source.strip()):
        lines = block.strip().split("\n")
        first = lines[0]
        if first.startswith("# "):
            title = first[2:]
            out.append(f"<h1>{inline(title)}</h1>")
        elif first.startswith("## "):
            chapters.append(first[3:])
            out.append(f'<h2 id="c{len(chapters)}">{inline(first[3:])}</h2>')
        elif first.startswith("### "):
            out.append(f"<h3>{inline(first[4:])}</h3>")
        elif first.startswith("> "):
            out.append(f"<blockquote>{inline(' '.join(line[2:] for line in lines))}</blockquote>")
        elif first.startswith("!["):
            found = re.fullmatch(r"!\[(.+)\]\((\w+)\)", first)
            out.append(f'<p><img src="img/{language}-{found[2]}.webp" alt="{html.escape(found[1])}"></p>')
        elif first.startswith("|"):
            rows = [[inline(c.strip()) for c in line.strip().strip("|").split("|")] if line.strip("| ") else [""] for line in lines]
            head = [inline(c.strip()) for c in first[1:-1].split("|")]
            out.append("<table><thead><tr>" + "".join(f"<th>{c}</th>" for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows[2:]) + "</tbody></table>")
        elif re.match(r"\d+\. ", first):
            out.append("<ol>" + "".join(f"<li>{inline(re.sub(r'^[0-9]+[.] ', '', line))}</li>" for line in lines) + "</ol>")
        elif first.startswith("- "):
            out.append("<ul>" + "".join(f"<li>{inline(line[2:])}</li>" for line in lines) + "</ul>")
        else:
            out.append(f"<p>{inline(' '.join(lines))}</p>")
    contents = "<nav><ol>" + "".join(f'<li><a href="#c{i}">{inline(re.sub(r"^[0-9]+[.] ", "", c))}</a></li>' for i, c in enumerate(chapters, 1)) + "</ol></nav>"
    first_chapter = next(i for i, part in enumerate(out) if part.startswith("<h2"))
    out.insert(first_chapter, contents)
    other = '<a href="ar.html" lang="ar">العربية</a>' if language == "en" else '<a href="en.html" lang="en">English</a>'
    return (f'<!doctype html>\n<html lang="{language}" dir="{"rtl" if language == "ar" else "ltr"}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title><style>{STYLE}</style></head>\n'
            f"<body><main><p>{other}</p>\n" + "\n".join(out) + "\n</main></body></html>\n")


def pages() -> dict[Path, str]:
    return {OUT / f"{language}.html": convert((ROOT / "docs/product" / name).read_text(encoding="utf-8"), language)
            for language, name in (("en", "USER_MANUAL.md"), ("ar", "USER_MANUAL_AR.md"))}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for path, text in pages().items():
        path.write_text(text, encoding="utf-8")
        print(path)
