"""The user manual (frontend/public/manual/*.html) from its text in docs/product/USER_MANUAL*.md:  python scripts/dev/build_manual.py"""
from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "frontend/public/manual"
SOURCES = {"en": ROOT / "docs/product/USER_MANUAL.md", "ar": ROOT / "docs/product/USER_MANUAL_AR.md"}
WORDS = {"en": ("ltr", "Contents", "ar", "العربية", "Print"), "ar": ("rtl", "المحتويات", "en", "English", "طباعة")}
STYLE = """*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:24px}body{margin:0;background:#f5f0ea;color:#33241f;font:15.5px/1.65 Inter,system-ui,'Segoe UI','IBM Plex Sans Arabic','Noto Sans Arabic',Tahoma,sans-serif}
a{color:#7a4b46}.page{display:grid;grid-template-columns:270px minmax(0,1fr);max-width:1180px;margin:0 auto}aside{position:sticky;top:0;height:100vh;overflow-y:auto;padding:32px 20px 32px 24px}
.brand{padding:0 10px;letter-spacing:.24em;font-size:14px;color:#94605a;margin:0 0 24px}aside p{font-size:12px;color:#80695e;margin:0 0 8px;padding:0 10px}aside ol{list-style:none;margin:0 0 24px;padding:0}aside li a{display:block;padding:6px 10px;border-radius:6px;text-decoration:none;color:#5b463d;font-size:14px}aside li a:hover{background:#f0e3db}
.tools{display:flex;gap:16px;font-size:13px;padding:0 10px}.tools button{font:inherit;border:0;background:none;color:#7a4b46;text-decoration:underline;padding:0;cursor:pointer}
main{background:#fff;padding:48px 56px 96px;border-inline:1px solid #e9e0d6}h1{font-size:30px;line-height:1.25;margin:0 0 16px;font-weight:600}h2{font-size:21px;font-weight:600;margin:56px 0 14px;padding-top:24px;border-top:1px solid #e9e0d6}h2 span{color:#94605a;margin-inline-end:8px}h3{font-size:16px;margin:28px 0 6px}
p{margin:10px 0}ol,ul{padding-inline-start:24px;margin:12px 0}li{margin:7px 0}table{border-collapse:collapse;width:100%;margin:18px 0;font-size:14.5px}th,td{border:1px solid #e9e0d6;padding:8px 11px;text-align:start;vertical-align:top}th{background:#f7f0eb;font-weight:600}
blockquote{margin:22px 0;padding:14px 18px;background:#f9f5f0;border-inline-start:3px solid #94605a}blockquote p{margin:0}code{background:#f7f0eb;padding:1px 5px;border-radius:4px;direction:ltr;unicode-bidi:embed}figure{margin:22px 0}img{display:block;width:100%;height:auto;border:1px solid #e9e0d6;border-radius:8px}figcaption{font-size:13px;color:#80695e;margin-top:6px}
@media(max-width:900px){.page{display:block}aside{position:static;height:auto;padding:20px 16px 8px}aside ol{columns:2;margin-bottom:12px}main{padding:24px 16px 64px;border:0}table{display:block;overflow-x:auto}}
@media print{body{background:#fff;font-size:11pt}.page{display:block}aside{display:none}main{padding:0;border:0}h2,h3{break-after:avoid}figure,tr,blockquote{break-inside:avoid}}"""


def inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<strong>\1</strong>", text)   # one star: a name that stands on the screen
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)


def page(language: str) -> str:
    direction, contents, other, other_name, printing = WORDS[language]
    chapters: list[str] = []
    title, out = "", []
    for block in re.split(r"\n\s*\n", SOURCES[language].read_text(encoding="utf-8").strip()):
        lines = block.split("\n")
        image = re.fullmatch(r"!\[([^\]]+)\]\((\w+)\)", block)
        if block.startswith("# "):
            title = block[2:]
            out.append(f"<h1>{inline(title)}</h1>")
        elif block.startswith("## "):
            chapters.append(block[3:])
            out.append(f'<h2 id="c{len(chapters)}"><span>{len(chapters)}</span>{inline(block[3:])}</h2>')
        elif block.startswith("### "):
            out.append(f"<h3>{inline(block[4:])}</h3>")
        elif image:
            out.append(f'<figure><img src="img/{language}-{image[2]}.webp" alt="" width="1440" height="900"><figcaption>{inline(image[1])}</figcaption></figure>')
        elif block.startswith("> "):
            out.append(f"<blockquote><p>{inline(' '.join(x[2:] for x in lines))}</p></blockquote>")
        elif block.startswith("|"):
            rows = [[inline(c.strip()) for c in line.strip("|").split("|")] for line in lines if not re.fullmatch(r"[|\-]+", line)]
            head, *body = rows
            out.append("<table><thead><tr>" + "".join(f"<th>{c}</th>" for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in body) + "</tbody></table>")
        elif re.match(r"(- |1\. )", block):
            tag = "ul" if block.startswith("- ") else "ol"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(re.sub(r'^(- |[0-9]+[.] )', '', line))}</li>" for line in lines) + f"</{tag}>")
        else:
            out.append(f"<p>{inline(' '.join(lines))}</p>")
    menu = "".join(f'<li><a href="#c{n}">{inline(name)}</a></li>' for n, name in enumerate(chapters, 1))
    return (f'<!doctype html>\n<html lang="{language}" dir="{direction}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>SIRALOOM · {html.escape(title)}</title><style>{STYLE}</style></head>\n<body><div class=\"page\"><aside><div class=\"brand\"><bdi>SIRALOOM</bdi></div>"
            f'<nav aria-label="{contents}"><p>{contents}</p><ol>{menu}</ol></nav><div class="tools"><a href="{other}.html" lang="{other}">{other_name}</a>'
            f'<button type="button" onclick="print()">{printing}</button></div></aside>\n<main>' + "\n".join(out) + "\n</main></div></body></html>\n")


def pages() -> dict[Path, str]:
    return {TARGET / f"{language}.html": page(language) for language in SOURCES}


if __name__ == "__main__":
    for path, text in pages().items():
        path.write_text(text, encoding="utf-8")
