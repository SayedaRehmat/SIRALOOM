import re
from types import SimpleNamespace

import pytest

from backend.app.adapters.population.gnomad import (
    LocalGnomADTabixProvider,
    _array_float,
    _array_value,
    _parse_info,
)
from backend.app.domain.schemas import CanonicalVariant


def test_gnomad_info_array_parsing():
    info = _parse_info("AC=2,5;AF=0.1,0.2;AC_mid=1,3;AN_mid=100;nhomalt_mid=0,1")
    assert _array_value(info["AC"], 1) == 5
    assert _array_float(info["AF"], 1) == 0.2
    assert _array_value(info["AC_mid"], 0) == 1
    assert _array_value(info["nhomalt_mid"], 1) == 1


def test_local_gnomad_no_exact_record_has_provenance_and_no_frequency(monkeypatch):
    import backend.app.adapters.population.gnomad as gnomad

    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            pid=123, returncode=0,
            communicate=lambda timeout: ("1\t555\t.\tT\tA\t.\tPASS\tAC=4;AN=100\n", ""),
        ),
    )
    provider = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz")
    observations = provider.query_variant(CanonicalVariant(
        genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
    ))

    assert {item.availability for item in observations} == {"NOT_FOUND"}
    assert {item.quality_status for item in observations} == {"NO_MATCH"}
    assert all(item.allele_count is None and item.allele_number is None and item.allele_frequency is None for item in observations)
    assert all(len(item.request_fingerprint) == 64 and len(item.response_sha256) == 64 for item in observations)
    assert all(item.request_metadata["resource_location"] == "/qualified/gnomad.vcf.gz" for item in observations)


@pytest.mark.parametrize(
    ("stdout", "message"),
    [
        ("1\t555\t.\tT\tC\t.\tPASS\n", "fewer than 8 fixed fields"),
        ("1\tbad\t.\tT\tC\t.\tPASS\tAC=1;AN=10\n", "non-integer POS"),
        ("1\t-1\t.\tT\tC\t.\tPASS\tAC=1;AN=10\n", "negative POS"),
    ],
)
def test_local_gnomad_rejects_malformed_tabix_records(monkeypatch, stdout, message):
    import backend.app.adapters.population.gnomad as gnomad

    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            pid=123, returncode=0, communicate=lambda timeout: (stdout, "")
        ),
    )
    provider = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz")

    # A record SIRALOOM cannot read is set aside for this variant (SOURCE_ERROR, reviewed), not fatal.
    observations = provider.query_variant(CanonicalVariant(
            genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
        ))
    assert [o.availability for o in observations] == ["SOURCE_ERROR"]
    assert re.search(message, observations[0].request_metadata["error"])


def test_local_gnomad_rejects_duplicate_records_for_same_normalized_allele(monkeypatch):
    import backend.app.adapters.population.gnomad as gnomad

    record = "1\t555\t.\tT\tC\t.\tPASS\tAC=1;AN=100;AF=0.01;nhomalt=0"
    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            pid=123,
            returncode=0,
            communicate=lambda timeout: (f"{record}\n{record}\n", ""),
        ),
    )
    provider = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz")

    # A record SIRALOOM cannot read is set aside for this variant (SOURCE_ERROR, reviewed), not fatal.
    observations = provider.query_variant(CanonicalVariant(
            genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
        ))
    assert [o.availability for o in observations] == ["SOURCE_ERROR"]
    assert re.search("multiple records matching", observations[0].request_metadata["error"])


@pytest.mark.parametrize(
    ("allele_count", "denominator", "source_frequency", "expected_count"),
    [
        ("0", ".", "0", 0),
        ("0", "0", "0", 0),
        (".", "100", "0.25", None),
    ],
)
def test_local_gnomad_does_not_expose_source_af_without_usable_counts(
    monkeypatch, allele_count, denominator, source_frequency, expected_count
):
    import backend.app.adapters.population.gnomad as gnomad

    info = (
        f"AC={allele_count};AN={denominator};AF={source_frequency};nhomalt=0;"
        f"AC_mid={allele_count};AN_mid={denominator};AF_mid={source_frequency};nhomalt_mid=0"
    )
    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            pid=123,
            returncode=0,
            communicate=lambda timeout: (f"1\t555\t.\tT\tC\t.\tPASS\t{info}\n", ""),
        ),
    )
    provider = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz")
    observations = provider.query_variant(CanonicalVariant(
        genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
    ))

    assert len(observations) == 2
    assert all(item.allele_count == expected_count for item in observations)
    expected_number = None if denominator == "." else int(denominator)
    assert all(item.allele_number == expected_number for item in observations)
    assert all(item.allele_frequency is None for item in observations)
    assert all(item.availability == "NOT_AVAILABLE" for item in observations)


@pytest.mark.parametrize(
    "info",
    [
        "AC=-1;AN=100;AF=0;nhomalt=0;AC_mid=0;AN_mid=100;AF_mid=0;nhomalt_mid=0",
        "AC=0;AN=-1;AF=0;nhomalt=0;AC_mid=0;AN_mid=100;AF_mid=0;nhomalt_mid=0",
        "AC=101;AN=100;AF=1;nhomalt=0;AC_mid=0;AN_mid=100;AF_mid=0;nhomalt_mid=0",
        "AC=0;AN=100;AF=0;nhomalt=-1;AC_mid=0;AN_mid=100;AF_mid=0;nhomalt_mid=0",
        "AC=not-an-integer;AN=100;AF=0;nhomalt=0;AC_mid=0;AN_mid=100;AF_mid=0;nhomalt_mid=0",
    ],
)
def test_local_gnomad_rejects_invalid_count_fields(monkeypatch, info):
    import backend.app.adapters.population.gnomad as gnomad

    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            pid=123,
            returncode=0,
            communicate=lambda timeout: (f"1\t555\t.\tT\tC\t.\tPASS\t{info}\n", ""),
        ),
    )
    provider = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz")

    # A record SIRALOOM cannot read is set aside for this variant (SOURCE_ERROR, reviewed), not fatal.
    observations = provider.query_variant(CanonicalVariant(
            genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
        ))
    assert [o.availability for o in observations] == ["SOURCE_ERROR"]
    assert re.search("Local gnomAD", observations[0].request_metadata["error"])


@pytest.mark.parametrize("frequency", ["-0.01", "1.01", "nan", "inf", "not-a-float"])
def test_local_gnomad_rejects_invalid_source_allele_frequency(monkeypatch, frequency):
    import backend.app.adapters.population.gnomad as gnomad

    info = (
        f"AC=1;AN=100;AF={frequency};nhomalt=0;"
        "AC_mid=1;AN_mid=100;AF_mid=0.01;nhomalt_mid=0"
    )
    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            pid=123,
            returncode=0,
            communicate=lambda timeout: (f"1\t555\t.\tT\tC\t.\tPASS\t{info}\n", ""),
        ),
    )
    provider = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz")

    # A record SIRALOOM cannot read is set aside for this variant (SOURCE_ERROR, reviewed), not fatal.
    observations = provider.query_variant(CanonicalVariant(
            genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
        ))
    assert [o.availability for o in observations] == ["SOURCE_ERROR"]
    assert re.search("Local gnomAD AF", observations[0].request_metadata["error"])


@pytest.mark.parametrize(
    ("ac", "an", "af"),
    [
        ("0", "100", "0.01"),
        ("1", "100", "0.02"),
        ("10", "100", "0.11"),
        ("1", "100", "0"),
    ],
)
def test_local_gnomad_rejects_source_af_inconsistent_with_counts(monkeypatch, ac, an, af):
    import backend.app.adapters.population.gnomad as gnomad

    info = (
        f"AC={ac};AN={an};AF={af};nhomalt=0;"
        f"AC_mid={ac};AN_mid={an};AF_mid={af};nhomalt_mid=0"
    )
    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            pid=123, returncode=0,
            communicate=lambda timeout: (f"1\t555\t.\tT\tC\t.\tPASS\t{info}\n", ""),
        ),
    )
    provider = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz")

    # A record SIRALOOM cannot read is set aside for this variant (SOURCE_ERROR, reviewed), not fatal.
    observations = provider.query_variant(CanonicalVariant(
            genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
        ))
    assert [o.availability for o in observations] == ["SOURCE_ERROR"]
    assert re.search("inconsistent with AC/AN", observations[0].request_metadata["error"])


def test_local_gnomad_uses_count_derived_frequency_after_validating_source_rounding(monkeypatch):
    import backend.app.adapters.population.gnomad as gnomad

    info = "AC=1;AN=300;AF=0.0033;nhomalt=0;AC_mid=1;AN_mid=300;AF_mid=0.0033;nhomalt_mid=0"
    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            pid=123, returncode=0,
            communicate=lambda timeout: (f"1\t555\t.\tT\tC\t.\tPASS\t{info}\n", ""),
        ),
    )
    observations = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz").query_variant(
        CanonicalVariant(
            genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
        )
    )

    assert len(observations) == 2
    assert all(item.allele_frequency == 1 / 300 for item in observations)


def test_local_gnomad_does_not_expose_source_af_without_allele_count(monkeypatch):
    import backend.app.adapters.population.gnomad as gnomad

    info = "AC=.;AN=100;AF=0.25;nhomalt=0;AC_mid=.;AN_mid=100;AF_mid=0.25;nhomalt_mid=0"
    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            pid=123,
            returncode=0,
            communicate=lambda timeout: (f"1\t555\t.\tT\tC\t.\tPASS\t{info}\n", ""),
        ),
    )
    provider = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz")
    observations = provider.query_variant(CanonicalVariant(
        genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
    ))

    assert len(observations) == 2
    assert all(item.allele_count is None for item in observations)
    assert all(item.allele_number == 100 for item in observations)
    assert all(item.allele_frequency is None for item in observations)
    assert all(item.availability == "NOT_AVAILABLE" for item in observations)


def test_local_gnomad_zero_allele_count_with_missing_number_has_no_frequency(monkeypatch):
    import backend.app.adapters.population.gnomad as gnomad

    info = "AC=0;AN=.;AF=0;nhomalt=0;AC_mid=0;AN_mid=.;AF_mid=0;nhomalt_mid=0"
    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(
            pid=123,
            returncode=0,
            communicate=lambda timeout: (f"1\t555\t.\tT\tC\t.\tPASS\t{info}\n", ""),
        ),
    )
    observations = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz").query_variant(
        CanonicalVariant(
            genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
        )
    )

    assert len(observations) == 2
    assert all(item.allele_count == 0 for item in observations)
    assert all(item.allele_number is None for item in observations)
    assert all(item.allele_frequency is None for item in observations)
    assert all(item.availability == "NOT_AVAILABLE" for item in observations)


def _stub_tabix(monkeypatch, stdout):
    import backend.app.adapters.population.gnomad as gnomad

    monkeypatch.setattr(
        gnomad.subprocess,
        "Popen",
        lambda *args, **kwargs: SimpleNamespace(pid=1, returncode=0, communicate=lambda timeout: (stdout, "")),
    )


JOINT_RECORD = (
    "chr7\t117559590\t.\tG\tA\t.\tPASS\t"
    "AC_joint=30;AN_joint=1500000;AF_joint=2.00000e-05;nhomalt_joint=0;"
    "AC_joint_mid=3;AN_joint_mid=10000;AF_joint_mid=3.00000e-04;nhomalt_joint_mid=0;"
    "grpmax_joint=mid;AC_grpmax_joint=3;AN_grpmax_joint=10000;AF_grpmax_joint=3.00000e-04;nhomalt_grpmax_joint=0;"
    "fafmax_faf95_max_joint=8.17000e-05;fafmax_faf95_max_gen_anc_joint=mid\n"
)


def test_local_gnomad_joint_release_reports_grpmax_and_faf95(monkeypatch):
    _stub_tabix(monkeypatch, JOINT_RECORD)
    provider = LocalGnomADTabixProvider("/qualified/gnomad.joint.vcf.gz", field_suffix="_joint")
    observations = {o.population_code: o for o in provider.query_variant(CanonicalVariant(
        genome_build="GRCh38", chromosome="chr7", position=117559590, reference="G", alternate="A"
    ))}
    assert set(observations) == {"GLOBAL", "MID", "GRPMAX", "FAF95_MAX"}
    assert observations["GLOBAL"].allele_frequency == 30 / 1500000
    assert observations["MID"].allele_number == 10000
    assert observations["GRPMAX"].population_label == "Group maximum (mid)"
    assert observations["GRPMAX"].allele_frequency == 3 / 10000
    faf = observations["FAF95_MAX"]
    # Reported verbatim from gnomAD, never recomputed; denominator is the FAF group's AN.
    assert faf.allele_frequency == 8.17e-05
    assert faf.allele_number == 10000
    assert faf.allele_count is None
    assert faf.population_level == "FILTERING_AF"


def test_local_gnomad_without_summary_fields_emits_only_global_and_mid(monkeypatch):
    _stub_tabix(monkeypatch, "1\t555\t.\tT\tC\t.\tPASS\tAC=4;AN=100;AF=0.04;AC_mid=0;AN_mid=10;AF_mid=0\n")
    provider = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz")
    codes = [o.population_code for o in provider.query_variant(CanonicalVariant(
        genome_build="GRCh38", chromosome="1", position=555, reference="T", alternate="C"
    ))]
    assert codes == ["GLOBAL", "MID"]


def test_local_gnomad_rejects_unknown_field_suffix():
    with pytest.raises(Exception):
        LocalGnomADTabixProvider("/x.vcf.gz", field_suffix="_bad")


@pytest.mark.parametrize("site_filter", ["AC0", "AS_VQSR", "AC0;AS_VQSR", "InbreedingCoeff"])
def test_local_gnomad_site_failing_gnomad_qc_cannot_support_frequency_criteria(monkeypatch, site_filter):
    """gnomAD flags sites that failed its own QC in FILTER; a lab never uses their frequency as BA1/BS1/PM2 evidence."""
    import backend.app.adapters.population.gnomad as gnomad
    from backend.app.acmg.evaluators import evaluate_ba1_bs1

    record = (f"chr1\t555\t.\tT\tC\t.\t{site_filter}\tAC=4000;AN=100000;AF=0.04;"
              "AC_grpmax=900;AN_grpmax=10000;AF_grpmax=0.09;grpmax=afr\n")
    monkeypatch.setattr(gnomad.subprocess, "Popen", lambda *a, **k: SimpleNamespace(
        pid=123, returncode=0, communicate=lambda timeout: (record, "")))
    observations = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz").query_variant(CanonicalVariant(
        genome_build="GRCh38", chromosome="chr1", position=555, reference="T", alternate="C"))
    assert {o.availability for o in observations} == {"SOURCE_QC_FAILED"}
    assert {o.quality_status for o in observations} == {f"SOURCE_FILTERED:{site_filter}"}
    assert any(o.allele_frequency == 0.04 for o in observations)  # kept for the reviewer
    result = evaluate_ba1_bs1([{**o.__dict__, "observation_id": "x"} for o in observations], criterion="BA1",
                              profile={"BA1": {"minimum_allele_frequency": 0.01, "minimum_allele_number": 2000}})
    assert result.status == "REQUIRES_REVIEW"


def test_local_gnomad_pass_site_is_available(monkeypatch):
    import backend.app.adapters.population.gnomad as gnomad

    monkeypatch.setattr(gnomad.subprocess, "Popen", lambda *a, **k: SimpleNamespace(
        pid=123, returncode=0, communicate=lambda timeout: ("chr1\t555\t.\tT\tC\t.\tPASS\tAC=4;AN=100000\n", "")))
    observations = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz").query_variant(CanonicalVariant(
        genome_build="GRCh38", chromosome="chr1", position=555, reference="T", alternate="C"))
    assert {o.quality_status for o in observations} == {"PASS"}


def test_local_gnomad_batched_query_matches_single_region_queries(tmp_path):
    """One ``tabix -R`` pass must give each variant exactly what its own region query gives."""
    import shutil
    import subprocess
    from dataclasses import replace

    if not (shutil.which("tabix") and shutil.which("bgzip")):
        pytest.skip("htslib tabix/bgzip not installed")
    info = "AC={ac};AN=1000;AF={af};AC_mid={z};AN_mid=10;AF_mid={z};nhomalt={z};nhomalt_mid={z}"
    rows = [
        ("chr1", 100, "ACGTA", "A", 1), ("chr1", 102, "G", "T", 2), ("chr1", 102, "G", "C,A", 3),
        ("chr1", 104, "A", "AT", 4), ("chr1", 200, "A", "G", 5), ("chr2", 102, "G", "T", 6),
    ]
    lines = ["##fileformat=VCFv4.2", "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO"]
    for chrom, pos, ref, alt, ac in rows:
        n_alt = len(alt.split(","))
        lines.append(f"{chrom}\t{pos}\t.\t{ref}\t{alt}\t.\tPASS\t" + info.format(
            ac=",".join([str(ac)] * n_alt), af=",".join([str(ac / 1000)] * n_alt), z=",".join(["0"] * n_alt)))
    plain = tmp_path / "g.vcf"
    plain.write_text("\n".join(lines) + "\n")
    subprocess.run(["bgzip", "-f", str(plain)], check=True)
    subprocess.run(["tabix", "-p", "vcf", f"{plain}.gz"], check=True)
    provider = LocalGnomADTabixProvider(f"{plain}.gz")
    variants = [
        CanonicalVariant(genome_build="GRCh38", chromosome=c, position=p, reference=r, alternate=a)
        for c, p, r, a in (("chr1", 102, "G", "T"), ("chr1", 101, "C", "G"), ("chr1", 102, "G", "A"),
                           ("chr1", 104, "A", "AT"), ("chr1", 200, "A", "G"), ("chr1", 300, "C", "T"),
                           ("chr2", 102, "G", "T"), ("chr1", 100, "ACGTA", "A"))
    ]

    def comparable(observations):
        return [replace(o, observed_at=None) for o in observations]

    batched = provider.query_variants(variants)
    assert [comparable(b) for b in batched] == [comparable(provider.query_variant(v)) for v in variants]
    found = {(v.chromosome, v.position, v.alternate): b[0].allele_count for v, b in zip(variants, batched)}
    assert found[("chr1", 102, "A")] == 3 and found[("chr2", 102, "T")] == 6 and found[("chr1", 300, "T")] is None


def _an_fixture(tmp_path):
    import shutil
    import subprocess

    if not (shutil.which("tabix") and shutil.which("bgzip")):
        pytest.skip("htslib tabix/bgzip not installed")
    vcf = tmp_path / "g.vcf"
    vcf.write_text("##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
                   "chr1\t100\t.\tA\tG\t.\tPASS\tAC=5;AN=1000;AF=0.005;AC_mid=0;AN_mid=10;AF_mid=0;nhomalt=0;nhomalt_mid=0\n")
    an = tmp_path / "an.tsv"
    # Converted from gnomad.<dataset>.v4.1.allele_number_all_sites.tsv.bgz (locus, AN): chrom, pos, AN.
    an.write_text("chr1\t100\t1000\nchr1\t150\t152000\nchr1\t160\t0\n")
    for path, preset in ((vcf, ["-p", "vcf"]), (an, ["-s1", "-b2", "-e2"])):
        subprocess.run(["bgzip", "-f", str(path)], check=True)
        subprocess.run(["tabix", "-f", *preset, f"{path}.gz"], check=True)
    return LocalGnomADTabixProvider(f"{vcf}.gz", allele_number_sites_path=f"{an}.gz")


def _v(pos, ref="C", alt="T"):
    return CanonicalVariant(genome_build="GRCh38", chromosome="chr1", position=pos, reference=ref, alternate=alt)


def test_absent_variant_at_called_site_has_zero_frequency_with_gnomad_allele_number(tmp_path):
    provider = _an_fixture(tmp_path)
    glob = next(o for o in provider.query_variant(_v(150)) if o.population_code == "GLOBAL")
    assert (glob.allele_count, glob.allele_number, glob.allele_frequency) == (0, 152000, 0.0)
    assert glob.availability == "AVAILABLE" and glob.quality_status == "ABSENT_AT_CALLED_SITE"


@pytest.mark.parametrize("pos", [160, 170])  # AN 0, or no row: gnomAD did not call the site
def test_absent_variant_at_uncalled_site_is_not_evidence_of_rarity(tmp_path, pos):
    provider = _an_fixture(tmp_path)
    glob = next(o for o in provider.query_variant(_v(pos)) if o.population_code == "GLOBAL")
    assert glob.allele_frequency is None and glob.availability == "NOT_COVERED"
    assert glob.quality_status == "SITE_NOT_CALLED_IN_SOURCE"


def test_a_frequency_file_for_one_part_never_makes_other_variants_absent(tmp_path):
    """Seen with a file for 30-36 Mb and the table of called sites for the whole chromosome: PM2 for every variant outside."""
    import subprocess

    provider = _an_fixture(tmp_path)
    table = tmp_path / "wide.tsv"
    table.write_text("chr1\t150\t152000\nchr1\t5000000\t152000\nchr2\t100\t152000\n")
    subprocess.run(["bgzip", "-f", str(table)], check=True)
    subprocess.run(["tabix", "-f", "-s1", "-b2", "-e2", f"{table}.gz"], check=True)
    provider.allele_number_sites_path = f"{table}.gz"
    other = CanonicalVariant(genome_build="GRCh38", chromosome="chr2", position=100, reference="C", alternate="T")
    for variant in (_v(5_000_000), other):
        glob = next(o for o in provider.query_variant(variant) if o.population_code == "GLOBAL")
        assert (glob.allele_frequency, glob.availability) == (None, "NOT_COVERED")
        assert glob.quality_status == "FREQUENCY_FILE_DOES_NOT_REACH_HERE"
    assert next(o for o in provider.query_variant(_v(150)) if o.population_code == "GLOBAL").allele_frequency == 0.0


def test_present_variant_unchanged_and_batch_matches_single_with_allele_numbers(tmp_path):
    from dataclasses import replace

    provider = _an_fixture(tmp_path)
    variants = [_v(100, "A", "G"), _v(150), _v(160), _v(170)]
    batched = provider.query_variants(variants)
    single = [provider.query_variant(v) for v in variants]
    strip = lambda obs: [replace(o, observed_at=None) for o in obs]  # noqa: E731
    assert [strip(b) for b in batched] == [strip(s) for s in single]
    present = next(o for o in batched[0] if o.population_code == "GLOBAL")
    assert (present.allele_count, present.allele_number) == (5, 1000)


def test_pm2_is_proposed_for_absent_variant_with_adequate_allele_number(tmp_path):
    from backend.app.acmg.evaluators import evaluate_pm2

    provider = _an_fixture(tmp_path)
    obs = [{**o.__dict__, "observation_id": "o1"} for o in provider.query_variant(_v(150)) if o.population_code == "GLOBAL"]
    result = evaluate_pm2(obs, profile={"PM2": {"max_allele_frequency": 0.0001, "minimum_allele_number": 2000,
                                                              "population_level": "GLOBAL"}})
    assert result.status == "PROPOSED"
    uncalled = [{**o.__dict__, "observation_id": "o2"} for o in provider.query_variant(_v(170)) if o.population_code == "GLOBAL"]
    assert evaluate_pm2(uncalled, profile={"PM2": {"max_allele_frequency": 0.0001, "minimum_allele_number": 2000,
                                                                 "population_level": "GLOBAL"}}).status == "REQUIRES_REVIEW"


@pytest.mark.parametrize(("extra", "ok"), [
    ({"allele_number_sites_dataset": "gnomAD v4.1 exomes", "frequency_vcf_scope": "COMPLETE_RELEASE"}, True),
    ({"allele_number_sites_dataset": "gnomAD v4.1 genomes", "frequency_vcf_scope": "COMPLETE_RELEASE"}, False),
    ({"allele_number_sites_dataset": "gnomAD v4.1 exomes", "frequency_vcf_scope": "LABORATORY_SUBSET"}, False),
])
def test_allele_number_sites_require_the_complete_vcf_of_the_same_dataset(extra, ok):
    from backend.app.adapters.population.gnomad import GnomADProviderError
    from backend.app.domain.resource_source_contract import ResourceExecutionContract

    contract = ResourceExecutionContract(
        provider_id="gnomad-local-tabix", provider_version="vcf-tabix", access_method="LOCAL", endpoint=None,
        location="/r/gnomad.exomes.vcf.bgz", dataset="gnomAD v4.1 exomes",
        toolchain={"allele_number_sites": "/r/an.tsv.gz", **extra},
    )
    if ok:
        assert LocalGnomADTabixProvider.from_execution_contract(contract).allele_number_sites_path == "/r/an.tsv.gz"
    else:
        with pytest.raises(GnomADProviderError):
            LocalGnomADTabixProvider.from_execution_contract(contract)


def test_allele_number_table_is_pinned_at_qualification(tmp_path):
    from types import SimpleNamespace

    from backend.app.domain.resource_qualification import _qualify_gnomad_allele_number_sites

    table = tmp_path / "an.tsv.gz"
    table.write_bytes(b"table")
    (tmp_path / "an.tsv.gz.tbi").write_bytes(b"index")
    import hashlib
    digest = hashlib.sha256(b"table").hexdigest()
    execution = SimpleNamespace(toolchain={"allele_number_sites": str(table)})
    resource = SimpleNamespace(metadata_json={"source_contract": {"derivation": {"allele_number_sites_sha256": digest}}})
    blockers, checks = [], {}
    _qualify_gnomad_allele_number_sites(resource, execution, blockers, checks)
    assert blockers == [] and checks["allele_number_sites"]["status"] == "VERIFIED"
    resource.metadata_json["source_contract"]["derivation"]["allele_number_sites_sha256"] = "0" * 64
    blockers, checks = [], {}
    _qualify_gnomad_allele_number_sites(resource, execution, blockers, checks)
    assert blockers == ["ALLELE_NUMBER_SITES_CHECKSUM_MISMATCH"]


def test_listed_variant_without_a_confident_carrier_counts_as_absent(monkeypatch):
    """gnomAD lists sites whose every carrier failed genotype quality (AC0). AC 0 of a large AN is absence, not missing data."""
    import backend.app.adapters.population.gnomad as gnomad
    from backend.app.acmg.evaluators import evaluate_pm2

    monkeypatch.setattr(gnomad.subprocess, "Popen", lambda *a, **k: SimpleNamespace(
        pid=123, returncode=0, communicate=lambda timeout: ("chr1\t555\t.\tT\tC\t.\tAC0\tAC=0;AN=1460000;AF=0\n", "")))
    rows = LocalGnomADTabixProvider("/qualified/gnomad.vcf.gz").query_variant(CanonicalVariant(
        genome_build="GRCh38", chromosome="chr1", position=555, reference="T", alternate="C"))
    total = next(o for o in rows if o.population_level == "GLOBAL")
    assert (total.availability, total.quality_status) == ("AVAILABLE", "NO_CONFIDENT_CARRIER:AC0")
    result = evaluate_pm2([{"population_level": o.population_level, "population_code": o.population_code,
                            "allele_frequency": o.allele_frequency, "allele_number": o.allele_number,
                            "allele_count": o.allele_count, "availability": o.availability} for o in rows],
                          profile={"PM2": {"max_allele_frequency": 0.0001, "minimum_allele_number": 2000, "population_level": "GLOBAL"}})
    assert result.status == "PROPOSED"
