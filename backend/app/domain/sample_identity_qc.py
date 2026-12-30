"""Sample identity QC from the case VCF: genetic sex check and trio Mendelian consistency.

Uses established BCFtools plugins shipped with the worker's pinned BCFtools:

* ``bcftools +guess-ploidy`` infers sex from chrX non-PAR genotypes (genotype
  likelihoods PL/GL when present, otherwise GT with an error model);
* ``bcftools +mendelian2`` counts Mendelian-consistent and inconsistent genotypes
  for a child/father/mother trio. A high inconsistency rate indicates a sample swap
  or that a stated parent is not the biological parent.

SIRALOOM records the tools' own numbers. Whether a result passes is a
laboratory policy (its validated thresholds); without a configured threshold the
trio result is returned for human review rather than auto-passed.
"""
from __future__ import annotations

import os
import subprocess
from backend.app.domain.laboratory_limits import default as limit
from backend.app.domain.limit_settings import value_of
from backend.app.domain.laboratory_limits import unvalidated_note
from dataclasses import dataclass, replace
from pathlib import Path

_SEX_GENOMES = {"GRCh38": "hg38", "GRCh37": "hg19"}
# chrX outside the pseudoautosomal regions (1-based, inclusive), as used by guess-ploidy.
_X_NON_PAR = {"GRCh38": (2781480, 155701382), "GRCh37": (2699521, 154931043)}


class SampleIdentityQCError(RuntimeError):
    pass


def _plugin_env() -> dict:
    env = dict(os.environ)
    if not env.get("BCFTOOLS_PLUGINS"):
        for candidate in ("/opt/conda/libexec/bcftools", "/opt/siraloom-bio/libexec/bcftools"):
            if Path(candidate).is_dir():
                env["BCFTOOLS_PLUGINS"] = candidate
                break
    return env


def _run(cmd: list[str], timeout: int = 1800) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=_plugin_env(), check=False)
    except FileNotFoundError as exc:
        raise SampleIdentityQCError("bcftools is not available in this worker") from exc
    except subprocess.TimeoutExpired as exc:
        raise SampleIdentityQCError(f"{cmd[1]} timed out") from exc
    if proc.returncode != 0:
        raise SampleIdentityQCError(f"{' '.join(cmd[:2])} failed: {(proc.stderr or proc.stdout)[-1500:]}")
    return proc.stdout


@dataclass(frozen=True)
class SexCall:
    sample: str
    predicted_sex: str  # "M" or "F" as reported by guess-ploidy
    score: float | None  # log P(haploid) - log P(diploid) per site: F < 0 < M
    sites: int
    method: str = "GUESS_PLOIDY"
    haploid_x: int | None = None
    diploid_x: int | None = None
    x_heterozygosity: float | None = None


def parse_guess_ploidy(text: str) -> list[SexCall]:
    calls = []
    for line in text.splitlines():
        if not line.startswith("SEX\t"):
            continue
        fields = line.split("\t")
        if len(fields) >= 7:  # verbose: SEX sample sex logP(hap) logP(dip) nSites score
            calls.append(SexCall(fields[1], fields[2], float(fields[6]), int(fields[5])))
        elif len(fields) >= 3:
            calls.append(SexCall(fields[1], fields[2], None, 0))
    return calls


def run_sex_check(bcftools: str, vcf: str, *, genome_build: str, tag: str = "GT") -> list[SexCall]:
    genome = _SEX_GENOMES.get(genome_build)
    if genome is None:
        raise SampleIdentityQCError(f"Sex check does not support genome build {genome_build!r}")
    if tag not in {"GT", "PL", "GL"}:
        raise SampleIdentityQCError("tag must be GT, PL or GL")
    return parse_guess_ploidy(_run([bcftools, "+guess-ploidy", vcf, "-g", genome, "-t", tag, "-v"]))


def count_x_genotype_ploidy(bcftools: str, vcf: str, *, genome_build: str) -> dict[str, tuple[int, int]]:
    """Per sample, (haploid, diploid) called genotypes on chrX outside the PARs.

    Callers such as DRAGEN write male chrX genotypes as haploid (``GT=1``).
    guess-ploidy's GT model cannot use those calls and, on a variant-only VCF,
    reports such a male as female (HG002: 746 haploid and 17 diploid calls in an
    exome, inferred "F"). The caller's own ploidy is the stronger evidence.
    """
    start, end = _X_NON_PAR[genome_build]
    samples = [line for line in _run([bcftools, "query", "-l", vcf]).splitlines() if line]
    counts = {sample: [0, 0] for sample in samples}
    text = _run([bcftools, "query", "-t", f"chrX:{start}-{end},X:{start}-{end}", "-f", "[%GT\t]\n", vcf])
    for line in text.splitlines():
        for sample, gt in zip(samples, line.split("\t")):
            alleles = [a for a in gt.replace("|", "/").split("/") if a not in ("", ".")]
            if not alleles:
                continue
            counts[sample][0 if len(alleles) == 1 else 1] += 1
    return {sample: (haploid, diploid) for sample, (haploid, diploid) in counts.items()}


def apply_caller_ploidy(calls: list[SexCall], ploidy: dict[str, tuple[int, int]], *, min_calls: int = 20) -> list[SexCall]:
    """Use the caller's haploid chrX calls as the sex call when they dominate non-PAR chrX."""
    out = []
    for call in calls:
        haploid, diploid = ploidy.get(call.sample, (0, 0))
        total = haploid + diploid
        if total >= min_calls and haploid / total >= 0.5:
            out.append(SexCall(call.sample, "M", call.score, call.sites, method="CALLER_HAPLOID_X", haploid_x=haploid, diploid_x=diploid))
        else:
            out.append(SexCall(call.sample, call.predicted_sex, call.score, call.sites, method=call.method, haploid_x=haploid, diploid_x=diploid))
    return out


# Of the variant genotypes on chrX outside the PARs, the share that is heterozygous: 0.10-0.12 in the two men and 0.59 in
# the woman of one GATK exome trio. A man's are reads of similar sequence elsewhere.
MALE_X_HET, FEMALE_X_HET, MIN_X_VARIANTS = 0.25, 0.35, 50


def count_x_variant_genotypes(bcftools: str, vcf: str, *, genome_build: str) -> dict[str, tuple[int, int]]:
    """Per sample, (heterozygous, homozygous for the variant) genotypes on chrX outside the PARs.

    Substitutions with one alternative only: false heterozygous indels in repeats brought a man to 0.25-0.35."""
    start, end = _X_NON_PAR[genome_build]
    samples = [line for line in _run([bcftools, "query", "-l", vcf]).splitlines() if line]
    counts = {sample: [0, 0] for sample in samples}
    for line in _run([bcftools, "query", "-t", f"chrX:{start}-{end},X:{start}-{end}", "-i", 'TYPE="snp" && N_ALT=1',
                      "-f", "[%GT\t]\n", vcf]).splitlines():
        for sample, gt in zip(samples, line.split("\t")):
            alleles = gt.replace("|", "/").split("/")
            if len(alleles) == 2 and "." not in alleles and alleles != ["0", "0"]:
                counts[sample][0 if alleles[0] != alleles[1] else 1] += 1
    return {sample: (het, hom) for sample, (het, hom) in counts.items()}


def apply_x_heterozygosity(calls: list[SexCall], counts: dict[str, tuple[int, int]]) -> list[SexCall]:
    """guess-ploidy weighs every single heterozygous genotype against a man: with 115 of them among 1,442 sites it called
    the man of a GATK exome a woman. The share of heterozygous genotypes separates the sexes clearly; between the two
    limits nothing is claimed."""
    out = []
    for call in calls:
        het, hom = counts.get(call.sample, (0, 0))
        if call.method != "GUESS_PLOIDY" or het + hom < MIN_X_VARIANTS:
            out.append(call)
            continue
        share = round(het / (het + hom), 4)
        sex = "M" if share < MALE_X_HET else "F" if share > FEMALE_X_HET else "UNKNOWN"
        out.append(replace(call, predicted_sex=sex, method="X_HETEROZYGOSITY", x_heterozygosity=share))
    return out


def evaluate_sex(calls: list[SexCall], recorded: dict[str, str | None], *, min_sites: int = 1) -> list[dict]:
    """Compare inferred sex with the sex recorded for each sample (MALE/FEMALE/UNKNOWN)."""
    out = []
    for call in calls:
        expected = {"MALE": "M", "FEMALE": "F"}.get(str(recorded.get(call.sample) or "").upper())
        if call.method == "GUESS_PLOIDY" and call.sites < min_sites and call.score is not None:
            status = "INSUFFICIENT_DATA"
        elif call.predicted_sex == "UNKNOWN":
            status = "INSUFFICIENT_DATA"
        elif expected is None:
            status = "NO_RECORDED_SEX"
        else:
            status = "CONSISTENT" if call.predicted_sex == expected else "DISCORDANT"
        out.append({"sample": call.sample, "inferred_sex": {"M": "MALE", "F": "FEMALE"}.get(call.predicted_sex, call.predicted_sex),
                    "recorded_sex": recorded.get(call.sample), "score": call.score, "x_sites": call.sites, "status": status,
                    "method": call.method, "haploid_x_genotypes": call.haploid_x, "diploid_x_genotypes": call.diploid_x,
                    "x_heterozygosity": call.x_heterozygosity})
    return out


@dataclass(frozen=True)
class TrioConsistency:
    child: str
    father: str
    mother: str
    consistent: int
    inconsistent: int

    @property
    def error_rate(self) -> float | None:
        total = self.consistent + self.inconsistent
        return round(self.inconsistent / total, 6) if total else None


def parse_mendelian2(text: str, child: str, father: str, mother: str) -> TrioConsistency:
    values: dict[str, int] = {}
    for line in text.splitlines():
        fields = line.split("\t")
        if len(fields) >= 2 and fields[0] in {"ngood", "nmerr"}:
            values[fields[0]] = int(fields[1])
    if "ngood" not in values or "nmerr" not in values:
        raise SampleIdentityQCError("bcftools +mendelian2 output did not contain ngood/nmerr counts")
    return TrioConsistency(child, father, mother, values["ngood"], values["nmerr"])


def run_trio_check(bcftools: str, vcf: str, *, child: str, father: str, mother: str) -> TrioConsistency:
    for name in (child, father, mother):
        if not name or "," in name:
            raise SampleIdentityQCError("Trio sample names must be non-empty and must not contain commas")
    # Autosomes only: sex-chromosome transmission rules differ and are covered by the sex check.
    autosomes = ",".join(f"chr{i}" for i in range(1, 23)) + "," + ",".join(str(i) for i in range(1, 23))
    text = _run([bcftools, "+mendelian2", vcf, "-t", autosomes, "-p", f"{child},{father},{mother}", "-m", "c"])
    return parse_mendelian2(text, child, father, mother)


# Real families gave 0.04% (GIAB, chromosome 20) and 1.4% (a noisier file); an unrelated man in place of the father gave 19.6%.
# backend/app/domain/laboratory_limits.py names the standard behind each of these limits. ACMG's 2021 technical standard for
# next-generation sequencing (Rehder 2021, PMID 33927380) requires the laboratory to establish and report the limits of its
# own pipeline, and AMP with CAP (Roy 2018, PMID 29154853) requires it to validate them. No standard publishes a number, so
# each value below is a default the laboratory replaces, and the result says which of the two it used.
TRIO_ALARM_RATE = limit("identity.trio_error_rate")


def evaluate_trio(result: TrioConsistency, *, max_error_rate: float | None) -> dict:
    rate = result.error_rate
    if rate is None:
        status = "INSUFFICIENT_DATA"
    elif max_error_rate is None:
        # The laboratory sets its own limit. Without one, only a clear mismatch raises the alarm.
        status = "INCONSISTENT" if rate > TRIO_ALARM_RATE else "REQUIRES_REVIEW"
    else:
        status = "CONSISTENT" if rate <= max_error_rate else "INCONSISTENT"
    return {"child": result.child, "father": result.father, "mother": result.mother,
            "consistent_genotypes": result.consistent, "mendelian_errors": result.inconsistent,
            "error_rate": rate, "laboratory_max_error_rate": max_error_rate, "status": status}


SEX_METRIC = "SAMPLE_GENETIC_SEX_CHECK"
TRIO_METRIC = "TRIO_MENDELIAN_ERROR_RATE"
ALLELE_BALANCE_METRIC = "ALLELE_BALANCE_CONTAMINATION_SCREEN"

# Hazard A8 (contaminated or mixed sample), screened from the VCF alone. A mixed sample shifts allele balance:
# heterozygous calls drift away from 0.5 and homozygous-alternate calls lose reads.
#
# **How much a clean sample shifts depends on the caller, and by more than the warning allows.** Measured on clean genomes
# (PASS SNVs with depth >= 20): one HG002 genome called by DeepVariant 1.6 gave 3.6% of heterozygous calls outside 0.3-0.7
# and 1.0% of homozygous-alternate calls below 0.9, but 297 clean public genomes called by DRAGEN 4.4.7 gave a median of
# 6.54% and 5.91%, the worst 10.18% and 9.13% (`docs/validation/SNV_FAMILIES_2026-12-28.md`). The first limits, 10% and 5%,
# were taken from the DeepVariant genome alone and warned about 257 of those 297 clean genomes (failure W2). The limits
# below clear every clean genome measured so far and still stand far below a mixed sample, which the tests hold at 15%
# contamination and above.
#
# **They are a default, not a validation.** A laboratory sets its own from its own clean samples, as the sheet shows, and
# passes them with the request. A screen, not a measurement: the laboratory's read-level estimate (e.g. VerifyBamID)
# remains the reference method.
AB_MIN_DEPTH = limit("identity.least_depth")
AB_HET_OUTLIER_LIMIT = limit("identity.heterozygous_outside_band")
AB_HOM_ALT_LOW_LIMIT = limit("identity.homozygous_alt_low")
AB_MIN_SITES = limit("identity.least_sites")


def allele_balance_screen(rows, *, het_limit: float | None = None, hom_limit: float | None = None,
                          least_sites: int | None = None, least_depth: int | None = None) -> dict:
    """``rows`` yields (GT, AD) strings for PASS SNVs of one sample.

    ``het_limit`` and ``hom_limit``: the laboratory's own limits, measured on its own clean samples. None uses the
    defaults above, which were measured on public genomes of two callers and are not a laboratory's validation.
    """
    het_limit = AB_HET_OUTLIER_LIMIT if het_limit is None else float(het_limit)
    hom_limit = AB_HOM_ALT_LOW_LIMIT if hom_limit is None else float(hom_limit)
    sites = AB_MIN_SITES if least_sites is None else int(least_sites)
    depth = AB_MIN_DEPTH if least_depth is None else int(least_depth)
    het = het_outlier = hom = hom_low = 0
    for genotype, depths in rows:
        try:
            counts = [int(x) for x in str(depths).split(",")]
        except ValueError:
            continue
        if len(counts) < 2 or counts[0] + counts[1] < depth:
            continue
        fraction = counts[1] / (counts[0] + counts[1])
        alleles = genotype.replace("|", "/")
        if alleles == "0/1":
            het += 1
            het_outlier += fraction < 0.3 or fraction > 0.7
        elif alleles == "1/1":
            hom += 1
            hom_low += fraction < 0.9
    if het + hom < sites:
        return {"status": "INSUFFICIENT_DATA", "heterozygous_sites": het, "homozygous_alt_sites": hom,
                "message": f"Fewer than {sites} SNVs with depth >= {depth} and allele depths (AD)."}
    het_fraction = het_outlier / het if het else 0.0
    hom_fraction = hom_low / hom if hom else 0.0
    flagged = het_fraction > het_limit or hom_fraction > hom_limit
    return {
        "status": "WARN" if flagged else "PASS",
        "heterozygous_sites": het,
        "heterozygous_outside_0.3_0.7": round(het_fraction, 4),
        "homozygous_alt_sites": hom,
        "homozygous_alt_below_0.9": round(hom_fraction, 4),
        "limits": {"heterozygous_outside_0.3_0.7": het_limit, "homozygous_alt_below_0.9": hom_limit,
                   "fewest_sites": sites, "lowest_depth": depth,
                   "set_by": "the laboratory" if (het_limit, hom_limit) != (AB_HET_OUTLIER_LIMIT, AB_HOM_ALT_LOW_LIMIT)
                   else "the default of the program, not a laboratory's validation",
                   "standard": unvalidated_note("identity.heterozygous_outside_band")},
        "message": (
            "Allele balance is skewed: the sample may be contaminated or mixed. Confirm with the laboratory's "
            "read-level contamination estimate before reporting." if flagged else
            "Allele balance is consistent with a single, uncontaminated sample."
        ),
    }


FINGERPRINT_METRIC = "GENOTYPE_FINGERPRINT_MATCH"
FINGERPRINT_STEP = 64          # sites whose position is a multiple of 64: the same sites in every VCF
FINGERPRINT_MAX_SITES = 5000
FINGERPRINT_MIN_SHARED = 50
FINGERPRINT_SAME_PERSON = limit("identity.same_person")   # same person: 0.97-1.0 across callers; parent-child about 0.8 / 0.75, unrelated about 0.69 / 0.62


def genotype_fingerprint(rows) -> list[str]:
    """Hazard A6: a small, deterministic genotype fingerprint (autosomal PASS SNVs at positions that are multiples of
    64), comparable between any two VCFs of the same build without a separate genotyping assay."""
    sites = []
    for chrom, pos, alt, genotype in rows:
        name = chrom[3:] if chrom.lower().startswith("chr") else chrom
        if not name.isdigit() or int(pos) % FINGERPRINT_STEP:
            continue
        gt = genotype.replace("|", "/")
        if gt in {"0/1", "1/1"}:
            sites.append(f"{name}:{pos}:{alt}:{gt}")
        if len(sites) >= FINGERPRINT_MAX_SITES:
            break
    return sorted(sites)


def compare_fingerprints(mine: list[str], theirs: list[str], *, same_person: float | None = None) -> dict:
    """Same person when, over the stretch of each chromosome both files cover, nearly every sampled variant site of
    the smaller set is also a variant site in the other, with the same genotype. Unrelated people share only the
    common variants; a parent and child share about half."""
    def parse(sites):
        out = {}
        for site in sites:
            chrom, pos, alt, gt = site.split(":")
            out[(chrom, int(pos), alt)] = gt
        return out

    a, b = parse(mine), parse(theirs)
    span: dict[str, tuple[int, int]] = {}
    for chrom in {k[0] for k in a} & {k[0] for k in b}:
        pa = [k[1] for k in a if k[0] == chrom]
        pb = [k[1] for k in b if k[0] == chrom]
        span[chrom] = (max(min(pa), min(pb)), min(max(pa), max(pb)))

    def inside(key):
        lo_hi = span.get(key[0])
        return lo_hi is not None and lo_hi[0] <= key[1] <= lo_hi[1]

    a_in = {k for k in a if inside(k)}
    b_in = {k for k in b if inside(k)}
    smaller = min(len(a_in), len(b_in))
    if smaller < FINGERPRINT_MIN_SHARED:
        return {"status": "INSUFFICIENT_DATA", "comparable_sites": smaller}
    shared = a_in & b_in
    containment = len(shared) / smaller
    agreement = sum(a[k] == b[k] for k in shared) / len(shared) if shared else 0.0
    enough = FINGERPRINT_SAME_PERSON if same_person is None else same_person
    same = containment >= enough and agreement >= enough
    return {"status": "SAME_PERSON" if same else "DIFFERENT", "site_containment": round(containment, 3),
            "genotype_agreement": round(agreement, 3), "comparable_sites": smaller}


def run_fingerprint(bcftools: str, vcf: str, sample: str) -> list[str]:
    text = _run([bcftools, "query", "-s", sample, "-i", 'TYPE="snp" && (FILTER="PASS" || FILTER=".")', "-f", "%CHROM\t%POS\t%ALT[\t%GT]\n", vcf])
    rows = (line.split("\t")[:4] for line in text.splitlines() if line.count("\t") >= 3)
    return genotype_fingerprint(rows)


def fingerprint_matches_in_other_cases(db, analysis, fingerprint: list[str]) -> list[dict]:
    """Other cases of the laboratory whose sample is genetically the same person (or the same file)."""
    from sqlalchemy import select

    from backend.app.infrastructure.db.models import Analysis, Case, TechnicalQCObservation

    case = db.get(Case, analysis.case_id)
    # The agreement at which two files are called one person is the laboratory's, not a standard's.
    enough = value_of(db, case.organization_id if case else None, "identity.same_person")
    rows = db.execute(
        select(TechnicalQCObservation, Case.case_identifier)
        .join(Analysis, Analysis.id == TechnicalQCObservation.analysis_id)
        .join(Case, Case.id == Analysis.case_id)
        .where(TechnicalQCObservation.metric_name == FINGERPRINT_METRIC,
               Case.organization_id == case.organization_id, Case.id != case.id)
        .order_by(TechnicalQCObservation.created_at.desc())
        .limit(2000)
    ).all()
    matches, seen = [], set()
    for observation, case_identifier in rows:
        other = (observation.metadata_json or {}).get("fingerprint") or []
        key = (case_identifier, (observation.metadata_json or {}).get("sample"))
        if key in seen:
            continue
        seen.add(key)
        result = compare_fingerprints(fingerprint, other, same_person=enough)
        if result["status"] == "SAME_PERSON":
            matches.append({"case_identifier": case_identifier, "sample": key[1], **result})
    return matches


def run_allele_balance_screen(bcftools: str, vcf: str, sample: str, *, het_limit: float | None = None,
                              hom_limit: float | None = None, least_sites: int | None = None,
                              least_depth: int | None = None) -> dict:
    text = _run([bcftools, "query", "-s", sample, "-i", 'TYPE="snp" && (FILTER="PASS" || FILTER=".")', "-f", "[%GT\t%AD\n]", vcf])
    rows = (line.split("\t", 1) for line in text.splitlines() if "\t" in line)
    return {"sample": sample, **allele_balance_screen(rows, het_limit=het_limit, hom_limit=hom_limit,
                                                      least_sites=least_sites, least_depth=least_depth)}


def _indexed_vcf(bcftools: str, vcf, temporary: list) -> str:
    """Return a bgzipped, indexed path for ``vcf`` (region-restricted bcftools plugins need an index).

    Uploaded VCFs are stored as delivered, usually without an index (and sometimes plain or
    gzip-compressed). The stored artifact is never modified: an indexed working copy is made in
    a temporary directory when the file has no index beside it.
    """
    import tempfile
    from pathlib import Path

    path = Path(vcf)
    if any(Path(f"{path}{ext}").is_file() for ext in (".tbi", ".csi")):
        return str(path)
    workdir = Path(tempfile.mkdtemp(prefix="siraloom-qc-"))
    copy = workdir / "input.vcf.gz"
    _run([bcftools, "view", "-Oz", "-o", str(copy), str(path)])
    _run([bcftools, "index", "-t", str(copy)])
    temporary.extend([copy, Path(f"{copy}.tbi"), workdir])
    return str(copy)


def run_for_analysis(db, analysis_id, *, max_trio_error_rate: float | None, actor_id: str | None = None,
                     max_het_outlier_rate: float | None = None, max_hom_alt_low_rate: float | None = None) -> dict:
    """Worker-side: run sex and trio checks on the analysis VCF and record them as technical QC observations."""
    from uuid import uuid4

    from sqlalchemy import select

    from backend.app.config import settings
    from backend.app.infrastructure.db.models import (
        Analysis, Artifact, PedigreeMember, Specimen, TechnicalQCObservation,
    )
    from backend.app.domain.homozygosity import METRIC as HOMOZYGOSITY_METRIC, measure as measure_homozygosity
    from backend.app.workflows.variant import _materialize_artifact_for_worker

    analysis = db.get(Analysis, analysis_id)
    # Where the request named no limit, a limit the laboratory has set on the limits page stands. A limit it has NOT
    # set stays None on purpose: a trio with no validated limit must still be read by a person ("REQUIRES_REVIEW"), not
    # called consistent against a default. ACMG 2021 (Rehder 2021, PMID 33927380) puts each of these on the laboratory.
    from backend.app.domain.limit_settings import BY_LABORATORY, effective, source_of
    from backend.app.infrastructure.db.models import Case as _Case

    owner = db.get(_Case, analysis.case_id) if analysis else None
    organization = owner.organization_id if owner else None
    own = effective(db, organization, "identity.trio_error_rate", "identity.heterozygous_outside_band",
                    "identity.homozygous_alt_low", "identity.least_sites", "identity.least_depth")

    def set_here(key: str) -> bool:
        return source_of(db, organization, key) == BY_LABORATORY

    if max_trio_error_rate is None and set_here("identity.trio_error_rate"):
        max_trio_error_rate = own["identity.trio_error_rate"]
    if max_het_outlier_rate is None and set_here("identity.heterozygous_outside_band"):
        max_het_outlier_rate = own["identity.heterozygous_outside_band"]
    if max_hom_alt_low_rate is None and set_here("identity.homozygous_alt_low"):
        max_hom_alt_low_rate = own["identity.homozygous_alt_low"]
    # The analysis records its input VCF in its configuration (Analysis has no input_artifact_id column).
    input_artifact_id = (analysis.configuration or {}).get("input_artifact_id") if analysis else None
    artifact = None
    if input_artifact_id:
        from uuid import UUID as _UUID
        artifact = db.get(Artifact, _UUID(str(input_artifact_id)))
    if artifact is None:
        raise SampleIdentityQCError("The analysis has no input VCF artifact")
    members = db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == analysis.case_id)).all()
    sample_of: dict[str, str] = {}
    recorded: dict[str, str | None] = {}
    roles: dict[str, str] = {}
    for m in members:
        specimen = db.get(Specimen, m.specimen_id) if m.specimen_id else None
        sample = str(((specimen.metadata_json or {}) if specimen else {}).get("vcf_sample_name") or "")
        if not sample:
            continue
        sample_of[str(m.id)] = sample
        recorded[sample] = m.sex
        relation = "proband" if m.is_proband else str(m.relationship_to_proband or "").strip().lower()
        roles[relation] = sample
    if not recorded:
        specimen = db.get(Specimen, artifact.specimen_id) if artifact.specimen_id else None
        sample = str(((specimen.metadata_json or {}) if specimen else {}).get("vcf_sample_name") or "")
        if sample:
            # A single-sample case without a pedigree: compare against the patient's recorded sex.
            from backend.app.infrastructure.db.models import Case
            case = db.get(Case, analysis.case_id)
            patient = ((case.clinical_context or {}).get("patient") or {}) if case else {}
            patient_sex = str(patient.get("sex") or "").strip().upper()
            recorded[sample] = patient_sex if patient_sex in {"MALE", "FEMALE"} else None
    temporary: list = []
    try:
        bcftools = settings.bcftools_executable
        vcf = _indexed_vcf(bcftools, _materialize_artifact_for_worker(db, artifact, temporary), temporary)
        genome_build = str(analysis.reference_build)
        calls = run_sex_check(bcftools, vcf, genome_build=genome_build)
        calls = apply_caller_ploidy(calls, count_x_genotype_ploidy(bcftools, vcf, genome_build=genome_build))
        calls = apply_x_heterozygosity(calls, count_x_variant_genotypes(bcftools, vcf, genome_build=genome_build))
        sex = evaluate_sex(calls, recorded)
        sex = [r for r in sex if r["sample"] in recorded] or sex
        balance = [run_allele_balance_screen(bcftools, vcf, sample, het_limit=max_het_outlier_rate,
                                             hom_limit=max_hom_alt_low_rate,
                                             least_sites=own["identity.least_sites"],
                                             least_depth=own["identity.least_depth"]) for sample in recorded]
        fingerprints = {sample: run_fingerprint(bcftools, vcf, sample) for sample in recorded}
        patient = roles.get("proband") or (next(iter(recorded)) if len(recorded) == 1 else None)
        stretches = [{**measure_homozygosity(_run, bcftools, vcf, sample), "patient": sample == patient} for sample in recorded]
        trio = None
        if {"proband", "father", "mother"} <= set(roles):
            trio = evaluate_trio(
                run_trio_check(bcftools, vcf, child=roles["proband"], father=roles["father"], mother=roles["mother"]),
                max_error_rate=max_trio_error_rate,
            )
    finally:
        for path in temporary:
            try:
                if path.is_dir():
                    path.rmdir()
                else:
                    path.unlink(missing_ok=True)
            except OSError:
                pass
    version = _run([settings.bcftools_executable, "--version"]).splitlines()[0]
    for row in sex:
        db.add(TechnicalQCObservation(
            id=uuid4(), analysis_id=analysis.id, artifact_id=artifact.id, metric_name=SEX_METRIC,
            metric_value=row["score"], metric_unit="log-likelihood ratio per site", status=row["status"],
            source={"CALLER_HAPLOID_X": "bcftools query (caller haploid chrX genotypes)",
                    "X_HETEROZYGOSITY": "bcftools query (share of heterozygous chrX genotypes)"}.get(
                        str(row.get("method")), "bcftools +guess-ploidy"),
            source_version=version, metadata_json=row,
        ))
    identity_matches = []
    for sample, fingerprint in fingerprints.items():
        matches = fingerprint_matches_in_other_cases(db, analysis, fingerprint)
        identity_matches.extend({"sample": sample, **m} for m in matches)
        too_few = len(fingerprint) < FINGERPRINT_MIN_SHARED
        db.add(TechnicalQCObservation(
            id=uuid4(), analysis_id=analysis.id, artifact_id=artifact.id, metric_name=FINGERPRINT_METRIC,
            metric_value=float(len(matches)), metric_unit="other cases with the same genotype",
            status="WARN" if matches else "INSUFFICIENT_DATA" if too_few else "PASS", source="bcftools query (sampled autosomal SNVs)",
            source_version=version,
            metadata_json={"sample": sample, "fingerprint": fingerprint, "sites": len(fingerprint), "matches": matches,
                           "message": (
                               "The genotype matches another case's sample: same person under two cases, or a "
                               "swapped file. Check before reporting." if matches else
                               f"The file has only {len(fingerprint)} comparable sites, fewer than the {FINGERPRINT_MIN_SHARED} needed: "
                               "SIRALOOM cannot tell whether this person is already in another case." if too_few else
                               "No other case of this laboratory has the same genotype.")},
        ))
    for row in balance:
        db.add(TechnicalQCObservation(
            id=uuid4(), analysis_id=analysis.id, artifact_id=artifact.id, metric_name=ALLELE_BALANCE_METRIC,
            metric_value=row.get("heterozygous_outside_0.3_0.7"), metric_unit="fraction of heterozygous SNVs",
            status=row["status"], source="bcftools query (GT, AD)", source_version=version, metadata_json=row,
        ))
    for row in stretches:
        db.add(TechnicalQCObservation(
            id=uuid4(), analysis_id=analysis.id, artifact_id=artifact.id, metric_name=HOMOZYGOSITY_METRIC,
            metric_value=row.get("percent"), metric_unit="percent of the autosomes", status=row["status"],
            source="bcftools roh", source_version=version, metadata_json=row,
        ))
    if trio is not None:
        db.add(TechnicalQCObservation(
            id=uuid4(), analysis_id=analysis.id, artifact_id=artifact.id, metric_name=TRIO_METRIC,
            metric_value=trio["error_rate"], metric_unit="fraction", status=trio["status"],
            source="bcftools +mendelian2", source_version=version, metadata_json=trio,
        ))
    db.commit()
    return {"analysis_id": str(analysis.id), "tool": version, "sex_check": sex, "trio_check": trio,
            "allele_balance": balance, "identity_matches": identity_matches, "homozygosity": stretches,
            "trio_check_skipped_reason": None if trio else "Proband, father and mother samples are not all mapped to the VCF"}
