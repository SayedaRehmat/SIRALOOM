"""deploy/compose/LICENSE_AGREEMENT.txt, which the installer shows, from the text of the web pages (frontend/lib/license-agreement.json)."""
import json
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE, TARGET = ROOT / "frontend/lib/license-agreement.json", ROOT / "deploy/compose/LICENSE_AGREEMENT.txt"


def text() -> str:
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    out = [f"Version {data['version']}, {data['date']}", ""]
    for language in ("en", "ar"):
        out += [data["title"][language], "=" * len(data["title"][language]), ""]
        for number, section in enumerate(data["sections"], 1):
            out.append(f"{number}. {section['heading'][language]}")
            for paragraph in section["body"]:
                out += [*textwrap.wrap(paragraph[language], 96), ""]
        out.append("")
    return "\n".join(out).rstrip() + "\n"


if __name__ == "__main__":
    TARGET.write_text(text(), encoding="utf-8")
