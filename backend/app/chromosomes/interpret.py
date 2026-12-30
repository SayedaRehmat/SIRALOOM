"""What the numbers of chromosomes mean, in fixed sentences.

A read depth is an average over all cells. One copy more or less in a part of the cells gives a number between two whole numbers,
and the distance from the normal one is the share of those cells. Two different changes can give the same average, so an
uncertain picture is never given the name of a syndrome. A person decides.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.chromosomes.results import AUTOSOMES, KARYOTYPES, Counts

DOWN = "Antonarakis et al. 2020, Nat Rev Dis Primers 6:9 (PMID 32029743)"
T13_18 = "Pyle et al. 2025, Pediatrics 156:e2025072719 (PMID 40685149)"
T8 = "Amin et al. 2026, Am J Med Genet A (PMID 43168145)"
RARE = "Hsu et al. 1997, Prenat Diagn 17:201 (PMID 9110367)"
MONOSOMY_7 = "Sahoo et al. 2020, Best Pract Res Clin Haematol 33:101197 (PMID 33038986)"
TURNER = "Gravholt et al. 2024, Eur J Endocrinol 190:G53 (PMID 38748847)"
KLINEFELTER = "Zitzmann et al. 2021, Andrology 9:145 (PMID 32959490)"
TRIPLE_X = "Tartaglia et al. 2010, Orphanet J Rare Dis 5:8 (PMID 20459843)"
XYY = "Ridder et al. 2023, Endocr Connect 12:e230024 (PMID 37098811)"
LOSS_OF_Y = "Forsberg et al. 2014, Nat Genet 46:624 (PMID 24777449)"
SEX_CHROMOSOMES = "Skuse et al. 2018, Handb Clin Neurol 147:355 (PMID 29325624)"

LENGTHS = {      # GRCh38
    "1": 248956422, "2": 242193529, "3": 198295559, "4": 190214555, "5": 181538259, "6": 170805979, "7": 159345973, "8": 145138636, "9": 138394717,
    "10": 133797422, "11": 135086622, "12": 133275309, "13": 114364328, "14": 107043718, "15": 101991189, "16": 90338345, "17": 83257441, "18": 80373285,
    "19": 58617616, "20": 64444167, "21": 46709983, "22": 50818468, "X": 156040895, "Y": 57227415}
SYNDROMES = {"21": ("Down syndrome", DOWN), "18": ("Edwards syndrome", T13_18), "13": ("Patau syndrome", T13_18)}

NORMAL, CHANGED, UNSETTLED, NOT_READ = "NORMAL", "CHANGED", "UNSETTLED", "NOT_READ"
PATHOGENIC, LIKELY, UNCERTAIN = "PATHOGENIC", "LIKELY_PATHOGENIC", "VUS"
XY = "Chromosomes X and Y"
from backend.app.domain.laboratory_limits import default as limit
# No standard publishes these: ACMG's 2021 chromosomal microarray standard (Shao 2021, PMID 34131312) says the limits for
# a mixture of cell lines are determined by each laboratory's own validation. The defaults below come from public genomes
# and are named, with their measurement, in backend/app/domain/laboratory_limits.py. A laboratory sets its own smallest
# share in Settings, Interpretation, Chromosome number interpretation.
WHOLE = limit("chromosome.whole")                  # this near to a whole number is "all cells"
SMALL_SHARE = limit("chromosome.smallest_share")   # below, the class is uncertain until another method confirms it
MANY = limit("chromosome.many_changed")            # so many changed autosomes point to the sample, not to the patient

SECOND = "Confirm it with a second method, for example a karyotype or FISH"
TISSUE = "Test a second tissue, for example skin or cells of the mouth: in blood, changed cells can be acquired, and the share can differ from other tissues"
CONSENT = "Report this only if the X and Y chromosomes were asked for"


@dataclass(frozen=True)
class Finding:
    gene: str              # "Chromosome 21"; stands where other findings have a gene
    place: str
    symbol: str
    name: str
    measured: str
    proposed: str
    basis: str
    source: str


@dataclass
class Statement:
    gene: str
    result: str
    category: str
    text: list[str] = field(default_factory=list)
    source: str = ""


def percent(share: float) -> str:
    return f"about {max(5, round(share * 20) * 5)}% of the cells"


def interpret(counts: Counts, *, recorded_sex: str | None = None, smallest_share: float | None = None,
              whole: float | None = None, many_changed: int | None = None) -> tuple[list[Statement], list[Finding]]:
    statements: list[Statement] = []
    findings: list[Finding] = []
    examined = [c for c in AUTOSOMES if c in counts.copies]
    changed = [c for c in examined if _is_changed(counts, c)]
    whole = WHOLE if whole is None else whole
    many = len(changed) >= (MANY if many_changed is None else many_changed)
    for name in changed:
        statement, finding = _autosome(counts, name, many, smallest_share, whole)
        statements.append(statement)
        findings.append(finding)
    if examined:
        statements.append(_others(counts, examined, changed, many))
    if "X" in counts.copies:
        statement, finding = _sex(counts, recorded_sex, smallest_share, whole)
        statements.append(statement)
        if finding:
            findings.append(finding)
    elif not counts.sex_chromosomes:
        statements.append(Statement(XY, "not read", NOT_READ, ["The X and Y chromosomes were not ordered, so their result was not read"]))
    return statements, findings


def _is_changed(counts: Counts, name: str) -> bool:
    if counts.changed is not None:
        return name in counts.changed or name in counts.unreliable
    return abs(counts.copies[name] - 2) >= counts.smallest


def _others(counts: Counts, examined: list[str], changed: list[str], many: bool) -> Statement:
    text = []
    if many:
        text.append("Many chromosomes look changed at once. This points to a problem of the sample or the measurement; repeat the test before you report")
    unsure = [c for c in examined if c in counts.unreliable and c not in changed]
    if unsure:
        text.append(f"No reliable result for these chromosomes: {', '.join(unsure)}")
    text += counts.doubts
    if not counts.shows_mosaic:
        text.append("This method does not show a change that only a part of the cells carries")
    text.append("Not excluded: a change in a small part of the cells or in another tissue, changes of a part of a chromosome, balanced changes and a complete third set of chromosomes")
    rest = [c for c in examined if c not in changed]
    if len(examined) == 22:
        which = "The other chromosomes from 1 to 22" if changed else "All chromosomes from 1 to 22"
    else:
        which = f"Chromosomes {', '.join(rest or examined)}"
    return Statement(which, "2 copies of each" if rest else "changed, see above", UNSETTLED if many or unsure else NORMAL, text)


def _autosome(counts: Counts, name: str, many: bool, smallest_share: float | None = None,
              whole_near: float | None = None) -> tuple[Statement, Finding]:
    smallest = SMALL_SHARE if smallest_share is None else smallest_share
    near_whole = WHOLE if whole_near is None else whole_near
    value = counts.copies[name]
    distance = abs(value - 2)
    gain = value > 2
    copies = (3 if distance <= 1 + near_whole else 4) if gain else (1 if distance <= 1 + near_whole else 0)
    share = min(1.0, distance / abs(copies - 2))
    if name in counts.stated:
        copies, share = counts.stated[name]
    whole = share >= 1 - near_whole or not counts.shows_mosaic
    unreliable = name in counts.unreliable
    measured = f"{copies} {'copy' if copies == 1 else 'copies'}" + ("" if whole else f" in {percent(share)}")
    kind = {3: "Trisomy", 4: "Tetrasomy", 1: "Monosomy", 0: "Nullisomy"}[copies]
    label = f"{kind} {name}" + ("" if whole else f" in {percent(share)}")
    syndrome, source = SYNDROMES.get(name, (None, RARE)) if copies == 3 else (None, RARE)
    text, proposed, category = [], UNCERTAIN, UNSETTLED
    if syndrome and whole:
        text.append(f"Three copies of chromosome {name} in all or nearly all cells: {syndrome}")
        text.append("Look in the karyotype whether the third copy is free or joined to another chromosome (Robertsonian translocation): the risk for further children depends on it"
                    if counts.entered else "Order a karyotype: read depth does not show whether the third copy is free or joined to another chromosome (Robertsonian translocation), and the risk for further children depends on it")
        proposed, category = PATHOGENIC, CHANGED
    elif syndrome:
        text.append(f"Three copies of chromosome {name} in {percent(share)}: mosaic {syndrome}")
        text.append("The share of changed cells in blood does not tell how strongly the patient is affected")
        text.append(TISSUE)
        if share >= smallest:
            proposed, category = PATHOGENIC, CHANGED
    elif copies == 3 and whole:
        text.append(f"Three copies of chromosome {name} in all cells are hardly ever found in a living patient. Look for another explanation: a blood disease, a cell line, a problem of the measurement")
        text.append(TISSUE)
    elif copies == 3:
        text.append(f"Three copies of chromosome {name} in {percent(share)}")
        if name == "8":
            source = T8
            text.append("Mosaic trisomy 8 is a known disorder with very different signs. Trisomy 8 is also found in diseases of the blood")
        else:
            text.append("The effect of a mosaic trisomy depends on the chromosome and on the tissues with changed cells")
        text.append(TISSUE)
    elif copies == 1 and name == "7":
        source = MONOSOMY_7
        text.append("Loss of chromosome 7 in blood can be a sign of a disease of the bone marrow, also with a hereditary cause (GATA2, SAMD9, SAMD9L). Speak with a hematologist soon")
        text.append(TISSUE)
    elif copies == 1 and not whole:
        text.append(f"One copy of chromosome {name} in {percent(share)}. In blood this is usually acquired")
        text.append(TISSUE)
    else:
        text.append("This result does not fit a living patient. A problem of the sample or the measurement is likely; repeat the test")
    if not whole and share < smallest:
        text.append("Such a small share can be an error of the measurement")
    if unreliable:
        text.append("The caller marked this result as unreliable")
        proposed, category = UNCERTAIN, UNSETTLED
    if many:
        proposed, category = UNCERTAIN, UNSETTLED
    if not counts.entered:
        text.append(SECOND)
    gene = f"Chromosome {name}"
    return (Statement(gene, measured, category, text, source),
            Finding(gene, name, f"{name}x{copies}" + ("" if whole else ":MOSAIC"), label, measured, proposed, text[0], source))


# --- X and Y ---

def karyotype(x: int, y: int) -> str:
    return f"{44 + x + y},{'X' * x}{'Y' * y}"


def _sex_copies(counts: Counts, whole: float | None = None) -> tuple[float, float]:
    """The numbers of X and Y, as whole numbers where nothing speaks for a mixture."""
    x, y = counts.copies["X"], counts.copies["Y"]
    if counts.changed is not None and not counts.lines:       # the caller decided: what it does not call changed is normal
        doubtful = counts.changed | counts.unreliable
        return (x if "X" in doubtful else float(round(x)), y if "Y" in doubtful else float(round(y)))
    near = max(WHOLE if whole is None else whole, counts.smallest)
    return tuple(float(round(v)) if abs(v - round(v)) < min(near, 0.5) or not counts.shows_mosaic else v for v in (x, y))


def _is_whole(counts: Counts, name: str, value: float, whole: float | None = None) -> bool:
    """A small shift that the caller calls a change is a mixture, not a rounding error."""
    called = counts.changed is not None and not counts.lines and name in counts.changed | counts.unreliable
    return abs(value - round(value)) < (WHOLE if whole is None else whole) \
        and not (called and round(value) == counts.usual.get(name))


def _lines(counts: Counts, whole: float | None = None) -> list[tuple[str, float]] | None:
    """The cell lines that explain the numbers in the simplest way; None: no simple explanation."""
    if counts.lines:
        return sorted(counts.lines, key=lambda line: (line[0] in {"46,XX", "46,XY"}, -line[1]))
    x, y = _sex_copies(counts, whole)
    whole_x, whole_y = _is_whole(counts, "X", x, whole), _is_whole(counts, "Y", y, whole)
    if whole_x and whole_y:
        return [(karyotype(round(x), round(y)), 1.0)] if round(x) and round(x) + round(y) <= 5 else None
    if whole_y and round(y) == 0 and 1 < x < 3:
        return [("45,X", 2 - x), ("46,XX", x - 1)] if x < 2 else [("47,XXX", x - 2), ("46,XX", 3 - x)]
    if whole_x and round(x) == 1 and 0 < y < 2:
        return [("45,X", 1 - y), ("46,XY", y)] if y < 1 else [("47,XYY", y - 1), ("46,XY", 2 - y)]
    if whole_y and round(y) == 1 and 1 < x < 2:
        return [("47,XXY", x - 1), ("46,XY", 2 - x)]
    if whole_x and round(x) == 2 and 0 < y < 1:
        return [("47,XXY", y), ("46,XX", 1 - y)]
    if 1 < x < 2 and 0 < y < 1 and abs(x + y - 2) < 0.2:
        return [("46,XX", x - 1), ("46,XY", 2 - x)]
    return None


def _sex(counts: Counts, recorded_sex: str | None, smallest_share: float | None = None,
         whole_near: float | None = None) -> tuple[Statement, Finding | None]:
    smallest = SMALL_SHARE if smallest_share is None else smallest_share
    near_whole = WHOLE if whole_near is None else whole_near
    lines = _lines(counts, near_whole)
    sex = str(recorded_sex or "").upper()
    x, y = counts.copies["X"], counts.copies["Y"]
    if lines is None:
        text = ["The numbers of X and Y do not fit a simple explanation. Order a karyotype or FISH", TISSUE, CONSENT]
        shown = f"X: {x:.1f}, Y: {y:.1f} copies on average"
        return (Statement(XY, shown, UNSETTLED, text, SEX_CHROMOSOMES),
                Finding(XY, "X", "XY:UNCLEAR", "Unclear number of X and Y chromosomes", shown, UNCERTAIN, text[0], SEX_CHROMOSOMES))
    first, share = lines[0]
    mixed = len(lines) > 1
    other = "/".join(k for k, _s in lines[1:])
    shown = first if not mixed else f"{'/'.join(k for k, _s in lines)}, {first} in {percent(share)}"
    has_y = any(KARYOTYPES.get(k, (0, 1 if "Y" in k else 0))[1] for k, _s in lines)
    disagrees = (sex == "FEMALE" and has_y) or (sex == "MALE" and not has_y)
    warning = ["The result does not fit the sex recorded for the patient. Check for exchanged samples, a wrong record, a transplant of bone marrow, or a difference of sex development"] if disagrees else []
    unreliable = ["The caller marked this result as unreliable"] if {"X", "Y"} & counts.unreliable else []
    if first in {"46,XX", "46,XY"} and not mixed:
        if warning:      # somebody must find out why before the report goes out
            return (Statement(XY, shown, UNSETTLED, [*warning, *unreliable, CONSENT], SEX_CHROMOSOMES),
                    Finding(XY, "X", f"X{KARYOTYPES[first][0]}Y{KARYOTYPES[first][1]}:SEX_DIFFERS", f"{first}, not the recorded sex", shown, UNCERTAIN, warning[0], SEX_CHROMOSOMES))
        return Statement(XY, shown, UNSETTLED if unreliable else NORMAL, ["The usual number of X and Y chromosomes", *unreliable]), None

    text, proposed, source = _meaning(first, share, mixed, other, sex)
    if mixed and share < smallest:
        text.append("Such a small share can be an error of the measurement")
        proposed = UNCERTAIN
    if unreliable:
        proposed = UNCERTAIN
    basis = text[0]
    text += [*warning, *unreliable, *([TISSUE] if mixed or proposed == UNCERTAIN else []), *([] if counts.entered else [SECOND]), CONSENT]
    copies = KARYOTYPES.get(first)
    symbol = (f"X{copies[0]}Y{copies[1]}" if copies else first.replace(",", "-")) + (f":MOSAIC:{other.replace(',', '-')}" if mixed else "")
    place = "Y" if copies and copies[0] == 1 and (copies[1] > 1 or "Y" in other) else "X"
    return (Statement(XY, shown, UNSETTLED if proposed == UNCERTAIN or warning else CHANGED, text, source),
            Finding(XY, place, symbol, shown, shown, proposed, basis, source))


def _meaning(first: str, share: float, mixed: bool, other: str, sex: str) -> tuple[list[str], str, str]:
    part = f" in {percent(share)}" if mixed else ""
    if first == "45,X" and "Y" in other:
        return ([f"The Y chromosome is missing{part}", "In older men the blood often loses the Y chromosome with age; this is acquired and no syndrome",
                 "In a child, or when the genital organs developed differently, 45,X/46,XY mosaicism is likely. The guideline on Turner syndrome advises the same follow-up of the heart and other organs"],
                UNCERTAIN, f"{LOSS_OF_Y}; {TURNER}")
    if first == "45,X" and mixed:
        return ([f"The second X chromosome is missing{part}", "In a girl or a younger woman this can be Turner syndrome with a second cell line",
                 "Older women lose an X chromosome in blood with age. The guideline does not call it Turner syndrome in a woman over 50 with less than 5% of such cells"],
                UNCERTAIN, TURNER)
    if first == "45,X" and sex == "MALE":
        return (["One X chromosome and no Y chromosome were found in a patient recorded as male. In older men the blood can lose the Y chromosome with age"],
                UNCERTAIN, f"{LOSS_OF_Y}; {TURNER}")
    if first == "45,X":
        return (["One X chromosome and no second sex chromosome: Turner syndrome", "The guideline asks for a karyotype of at least 30 cells; it can show a second cell line",
                 "With signs of virilization, test also for material of the Y chromosome"], PATHOGENIC, TURNER)
    known = {"47,XXY": ("An extra X chromosome in a male: Klinefelter syndrome", KLINEFELTER), "47,XXX": ("An extra X chromosome in a female: trisomy X", TRIPLE_X),
             "47,XYY": ("An extra Y chromosome: XYY syndrome", XYY)}
    if first in known:
        name, source = known[first]
        return ([name + (f", {percent(share)}" if mixed else ""), "The signs differ much between people, and many are never diagnosed"], LIKELY if mixed else PATHOGENIC, source)
    if first in {"46,XX", "46,XY"}:
        return (["Cells with XX and cells with XY were found together. Possible are mixed samples, a transplant of bone marrow, or two cell lines from birth (chimerism)"], UNCERTAIN, SEX_CHROMOSOMES)
    return ([f"More than one extra sex chromosome{part}. This is rare; the patient should see a clinical geneticist"], LIKELY if mixed else PATHOGENIC, SEX_CHROMOSOMES)

def iscn_name(counts: Counts, findings: list[Finding], *, smallest_share: float | None = None) -> str | None:
    """The whole result as one ISCN 2020 karyotype, for example `47,XY,+21` or `mos 47,XX,+21[25]/46,XX[75]`.

    ACMG's 2021 technical standard for chromosomal microarray analysis (Shao 2021, PMID 34131312) requires the result to be
    reported in ISCN, and a clinical geneticist reads this name before anything else. A whole chromosome needs no band file.
    Written from the copies SIRALOOM read: where the result is a mixture of cell lines, the share stands where ISCN writes the
    number of counted cells, and the report says that it is a share and not a count.
    """
    from backend.app.domain import iscn

    if not counts.sex_chromosomes:
        return None
    if "X" in counts.copies:
        x, y = _sex_copies(counts)
        x_copies, y_copies = int(round(x)), int(round(y))
    elif counts.lines:
        from backend.app.chromosomes.results import KARYOTYPES

        typed = KARYOTYPES.get(counts.lines[0][0])
        if typed is None:
            return None
        x_copies, y_copies = typed
    else:
        return None
    changes: dict[str, int] = {}
    share = 0.0
    for finding in findings:
        name = finding.place
        if name in ("X", "Y", XY):
            continue
        copies = counts.stated.get(name, (None, None))[0]
        if copies is None:
            value = counts.copies.get(name)
            if value is None:
                continue
            copies = int(round(value))
        if copies != 2:
            changes[name] = copies
            given = counts.stated.get(name)
            if given:
                share = max(share, given[1])
            else:
                value = counts.copies.get(name, 2.0)
                distance = abs(value - 2)
                if copies != 2:
                    share = max(share, min(1.0, distance / abs(copies - 2)))
    if len(counts.lines) > 1:
        # Several lines of sex chromosomes were typed in. ISCN writes them as they were counted; with an autosome change on
        # top of them SIRALOOM does not guess which line carries it, and writes no name.
        if changes:
            return None
        return iscn.mosaic([(name, share * 100) for name, share in counts.lines])
    if not changes:
        return iscn.karyotype(x_copies=x_copies, y_copies=y_copies)
    changed = iscn.karyotype(x_copies=x_copies, y_copies=y_copies, autosome_changes=changes)
    whole = iscn.karyotype(x_copies=x_copies, y_copies=y_copies)
    near = WHOLE if smallest_share is None else WHOLE
    if share >= 1 - near or not counts.shows_mosaic:
        return changed
    return iscn.mosaic([(changed, share * 100), (whole, (1 - share) * 100)])
