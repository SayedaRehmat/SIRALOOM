"""Suggest HPO terms from a clinical note — offline, exact wording, never added without a person accepting.

The note is matched against the pinned HPO release's term labels and exact synonyms (whole words, longest
phrase first, so "focal seizure" wins over "seizure"). A phrase preceded in its sentence by a negation
("no", "denies", "without", "absence of", "negative for", "not") or followed by one ("seizures: none", "ataxia was not
seen") is suggested as EXCLUDED. In a list after a negation ("no seizures, hypotonia or ataxia") every item is negated
when the list ends with "or"; without it the meaning is open, and the item is CONFLICTING: a person reads the sentence. Each suggestion
carries the sentence it came from. Nothing leaves the server; no language model is involved.
"""
from __future__ import annotations

import re
from typing import Any

NEGATION = re.compile(r"\b(no|not|denies|denied|without|absence of|absent|negative for|free of|never had|ruled out)\b", re.I)
# What can stand between a finding and its own negation: "ataxia was not seen", "hearing loss: no", "hypotonia absent".
NEGATED_AFTER = re.compile(r"^\s*[:=–-]?\s*(?:(?:is|are|was|were|has been|have been)\s+)?"
                           r"(?:no|none|nil|absent|negative|denied|excluded|ruled out|not (?:present|seen|observed|noted|found|reported))\b(?!\s+\w+ing\b)", re.I)
_SENTENCES = re.compile(r"(?<=[.;!?])\s+|\n+")
_WORD = re.compile(r"[a-z0-9]+")
MIN_PHRASE_CHARS = 5
# Single generic words that are HPO labels or synonyms but mean something else in a note.
STOP_PHRASES = frozenset({"all", "mild", "severe", "onset", "abnormal", "frequent", "episodic", "progressive",
                          "chronic", "recurrent", "death", "tall", "short", "family history"})
# A finding in a relative is not the patient's phenotype (and "family history negative for X" is not an exclusion).
FAMILY = re.compile(r"\b(family history|mother|father|maternal|paternal|sibling|siblings|brother|sister|cousin|aunt|"
                    r"uncle|grandmother|grandfather|relative|relatives)\b(?!\s+reports?\b)", re.I)


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(_WORD.findall(text.casefold()))


def build_phrase_index(terms: dict[str, Any]) -> dict[tuple[str, ...], tuple[str, str]]:
    index: dict[tuple[str, ...], tuple[str, str]] = {}
    for term in terms.values():
        if getattr(term, "obsolete", False):
            continue
        for phrase in (term.label, *term.synonyms):
            tokens = _tokens(phrase)
            if not tokens or len(" ".join(tokens)) < MIN_PHRASE_CHARS or " ".join(tokens) in STOP_PHRASES:
                continue
            index.setdefault(tokens, (term.term_id, term.label))
    return index


def suggest_terms(note: str, index: dict[tuple[str, ...], tuple[str, str]], *, max_words: int = 8) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for sentence in _SENTENCES.split(note or ""):
        words = [(m.group(0), m.start()) for m in _WORD.finditer(sentence.casefold())]
        i = 0
        while i < len(words):
            match = None
            for n in range(min(max_words, len(words) - i), 0, -1):
                key = tuple(w for w, _ in words[i:i + n])
                if key in index:
                    match = (n, index[key])
                    break
            if not match:
                i += 1
                continue
            n, (term_id, label) = match
            before = sentence[:words[i][1]]
            # negation applies within the clause before the phrase
            part = re.split(r"[:]|\bbut\b|\bhowever\b", before, flags=re.I)[-1]
            clause = part.rsplit(",", 1)[-1]
            after = sentence[words[i + n - 1][1] + len(words[i + n - 1][0]):]
            if FAMILY.search(clause):
                i += n
                continue
            status = "PRESENT"
            if NEGATION.search(clause) or NEGATED_AFTER.search(after):
                status = "EXCLUDED"
            elif negated := NEGATION.search(part):
                list_ = part[negated.start():] + re.split(r"[:]|\bbut\b|\bhowever\b", after, flags=re.I)[0]
                status = "EXCLUDED" if re.search(r"\bn?or\b", list_, re.I) else "CONFLICTING"
            text = sentence[words[i][1]:words[i + n - 1][1] + len(words[i + n - 1][0])]
            entry = found.setdefault(term_id, {"hpo_id": term_id, "label": label, "status": status,
                                               "matched_text": text, "sentence": sentence.strip()})
            if entry["status"] != status:
                entry["status"] = "CONFLICTING"  # stated present and absent in different sentences
            i += n
    return sorted(found.values(), key=lambda s: (s["status"] != "PRESENT", s["label"].casefold()))
