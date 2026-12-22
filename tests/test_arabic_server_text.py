"""Every sentence the automatic ACMG assessment can write has an Arabic display text (frontend/lib/server-text-rules.mjs)."""
import ast
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FILLERS = {"criterion": "PM2", "result.criterion": "BP4", "r.criterion": "BA1"}
CALLS = {"EvaluationResult", "CriterionAssessment", "SourceCriterionAssessment", "_result"}


def _text(node):
    if isinstance(node, ast.IfExp):
        return _text(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else FILLERS.get(ast.unparse(part.value), "0.5")
                       for part in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _text(node.left), _text(node.right)
        return (left or "0.5") + (right or "0.5") if left or right else None
    return None


def _sentences():
    found = set()

    def visit(node):
        if isinstance(node, ast.Raise) or (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)):
            return
        text = _text(node)
        if text is not None:
            # whole sentences: they end with a full stop and are not log or key text
            if text.endswith(".") and len(re.findall(r"[A-Za-z]{2,}", text)) >= 4:
                found.add(text)
            return
        for child in ast.iter_child_nodes(node):
            visit(child)

    for name in ("evaluators", "source_assessment", "criterion_execution"):
        visit(ast.parse((ROOT / f"backend/app/acmg/{name}.py").read_text()))
    engine = ast.parse((ROOT / "backend/app/evidence/engine.py").read_text())
    for node in ast.walk(engine):
        if isinstance(node, ast.keyword) and node.arg == "statement":
            text = _text(node.value)
            if text and text.endswith("."):
                found.add(text)
    return sorted(found)


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_every_automatic_acmg_reason_has_arabic():
    sentences = _sentences()
    assert len(sentences) > 50
    script = ("import { SERVER_TEXT_RULES, translateWith } from './frontend/lib/server-text-rules.mjs';"
              "import fs from 'node:fs'; const s = JSON.parse(fs.readFileSync(0));"
              "console.log(JSON.stringify(s.filter(x => translateWith(SERVER_TEXT_RULES, x) === x)));")
    out = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(sentences), text=True,
                         capture_output=True, cwd=ROOT, check=True)
    assert json.loads(out.stdout) == []
