"""One spelling everywhere: American English in every text a person can read.

    python scripts/dev/american_spelling.py            show British words in texts (exit 1 when there are any)
    python scripts/dev/american_spelling.py --write    correct them

Only sentences are looked at: strings with a space in Python and TypeScript, the texts of the pages, and the documents
for laboratories. Names in the code, codes in the database and addresses stay as they are; they are never shown.
"""
from __future__ import annotations

import io
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORDS = {
    "organisation": "organization", "organise": "organize", "organised": "organized", "normalisation": "normalization", "normalise": "normalize",
    "normalised": "normalized", "normalises": "normalizes", "normalising": "normalizing", "prioritisation": "prioritization", "prioritise": "prioritize",
    "prioritised": "prioritized", "recognise": "recognize", "recognised": "recognized", "recognises": "recognizes", "analyse": "analyze", "analysed": "analyzed",
    "analysing": "analyzing", "reanalyse": "reanalyze", "reanalysed": "reanalyzed", "licence": "license", "licences": "licenses", "programme": "program",
    "programmes": "programs", "colour": "color", "colours": "colors", "behaviour": "behavior", "centre": "center", "centres": "centers", "catalogue": "catalog",
    "catalogued": "cataloged", "summarise": "summarize", "summarised": "summarized", "authorise": "authorize", "authorised": "authorized",
    "unauthorised": "unauthorized", "authorisation": "authorization", "customise": "customize", "customised": "customized", "initialise": "initialize",
    "initialised": "initialized", "initialisation": "initialization", "optimise": "optimize", "optimised": "optimized", "specialise": "specialize",
    "specialised": "specialized", "standardise": "standardize", "standardised": "standardized", "utilise": "utilize", "favour": "favor", "favours": "favors",
    "labelled": "labeled", "unlabelled": "unlabeled", "labelling": "labeling", "modelled": "modeled", "modelling": "modeling", "cancelled": "canceled",
    "cancelling": "canceling", "judgement": "judgment", "judgements": "judgments", "tumour": "tumor", "tumours": "tumors", "artefact": "artifact",
    "artefacts": "artifacts", "harmonise": "harmonize", "harmonised": "harmonized", "harmonisation": "harmonization", "synchronise": "synchronize",
    "synchronised": "synchronized", "serialise": "serialize", "serialised": "serialized", "generalise": "generalize", "finalise": "finalize",
    "finalised": "finalized", "anonymise": "anonymize", "anonymised": "anonymized", "de-identified": "de-identified", "neighbour": "neighbor",
    "neighbours": "neighbors", "neighbouring": "neighboring", "counselling": "counseling", "categorise": "categorize", "categorised": "categorized",
    "characterise": "characterize", "characterised": "characterized", "minimise": "minimize", "minimised": "minimized", "visualise": "visualize",
    "visualisation": "visualization", "emphasise": "emphasize", "defence": "defense", "practise": "practice", "practised": "practiced", "fulfil": "fulfill",
    "enrol": "enroll", "haemoglobinopathy": "hemoglobinopathy", "haemoglobin": "hemoglobin", "anaemia": "anemia", "paediatric": "pediatric",
    "leukaemia": "leukemia", "foetal": "fetal", "oedema": "edema", "grey": "gray", "whilst": "while", "travelled": "traveled", "localisation": "localization",
    "localised": "localized", "digitised": "digitized", "penalised": "penalized", "sceptical": "skeptical", "honour": "honor", "labour": "labor",
    "metre": "meter", "litre": "liter", "randomised": "randomized", "stabilise": "stabilize", "materialise": "materialize", "materialised": "materialized",
    "realise": "realize", "realised": "realized", "amongst": "among", "ageing": "aging", "pseudonymised": "pseudonymized", "capitalised": "capitalized",
}
del WORDS["de-identified"]
PATTERN = re.compile(r"(?<![\w/.$#{\\-])(" + "|".join(sorted(WORDS, key=len, reverse=True)) + r")(?![\w/}=(]|\.\w|-\w+-\w)", re.IGNORECASE)
TEXT_FILES = ["docs/product", "docs/deployment", "docs/security.md", "docs/DEPLOYMENT.md", "docs/INTEGRATION_HL7_FHIR.md", "docs/LICENSED_RESOURCES.md",
              "docs/validation/VALIDATION_PACKAGE.md", "docs/validation/FINAL_CHECK.md", "docs/validation/FAILURE_MODES.md", "docs/validation/GRCH37_CONVERSION.md",
              "docs/validation/KNOWN_VARIANT_COVERAGE.md", "docs/validation/SECURITY_PRIVACY_EVIDENCE.md", "README.md"]


def american(text: str) -> str:
    def one(found: re.Match) -> str:
        word = found.group(1)
        new = WORDS[word.lower()]
        return new.upper() if word.isupper() and len(word) > 1 else new.capitalize() if word[0].isupper() else new
    if "exomiser-cli" in text:       # the name of its command is British
        return text
    return PATTERN.sub(one, text)


def python_file(source: str) -> str:
    out, lines = [], source.splitlines(keepends=True)
    edits = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type in (tokenize.STRING, tokenize.FSTRING_MIDDLE) and " " in token.string.strip():
            (r1, c1), (r2, c2) = token.start, token.end
            edits.append((r1 - 1, c1, r2 - 1, c2))
    for r1, c1, r2, c2 in reversed(edits):
        block = "".join(lines[r1:r2 + 1])
        end = len(block) - len(lines[r2]) + c2
        lines[r1:r2 + 1] = [block[:c1] + american(block[c1:end]) + block[end:]]
    out = "".join(lines)
    return out


SCRIPT_TEXT = re.compile(r'"(?:[^"\\\n]|\\.)*"|`(?:[^`\\]|\\.)*`|(?<=>)[^<>{}\n]+(?=<)')


def script_file(source: str) -> str:
    def one(found: re.Match) -> str:
        text = found.group(0)
        if text[0] in "\"`":
            return american(text) if " " in text.strip('"`').strip() else text
        return american(text)
    return SCRIPT_TEXT.sub(one, source)


def messages_file(source: str) -> str:
    """Every text of the pages, also one of a single word; the keys stay."""
    return re.sub(r'(?m)^(\s*"[\w.]+":\s*)(".*")', lambda m: m[1] + american(m[2]), source)


def files() -> list[tuple[Path, object]]:
    found: list[tuple[Path, object]] = [(ROOT / "frontend/lib/messages.ts", messages_file)]
    for folder in ("frontend/app", "frontend/components", "frontend/lib"):
        found += [(p, script_file) for p in sorted((ROOT / folder).rglob("*")) if p.suffix in {".ts", ".tsx", ".mjs"} and p.name != "messages.ts"
                  and ".test." not in p.name]
    found += [(p, python_file) for p in sorted((ROOT / "backend/app").rglob("*.py"))]
    for name in TEXT_FILES:
        path = ROOT / name
        found += [(p, american) for p in (sorted(path.rglob("*.md")) if path.is_dir() else [path])]
    found += [(ROOT / "deploy/compose/siraloomctl", american), (ROOT / "deploy/helm/siraloom/values.yaml", american)]
    return found


def main() -> int:
    write, wrong = "--write" in sys.argv, 0
    for path, change in files():
        before = path.read_text(encoding="utf-8")
        after = change(before)
        if before != after:
            wrong += 1
            if write:
                path.write_text(after, encoding="utf-8")
            else:
                for number, (a, b) in enumerate(zip(before.splitlines(), after.splitlines(), strict=True), 1):
                    if a != b:
                        print(f"{path.relative_to(ROOT)}:{number}: {a.strip()[:220]}")
    print(f"{wrong} files with British spelling{' corrected' if write else ''}")
    return 0 if write or not wrong else 1


if __name__ == "__main__":
    sys.exit(main())
