"""Annotation must iterate the normalization manifest's partitions, whatever the provider's batch limit.

Regression for the live AWS run: 1,250 variants were normalized into 500-record partitions while VEP
iterated in 250-record batches, so the workflow looked up partition '0:250' and failed with
'Annotation execution partition missing'.
"""
from backend.app.workflows import variant as workflow


def _vcf(path, n):
    lines = ["##fileformat=VCFv4.2", "##contig=<ID=chr1,length=248956422>",
             '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
             "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1"]
    lines += [f"chr1\t{1000 + i * 10}\t.\tA\tG\t50\tPASS\t.\tGT\t0/1" for i in range(n)]
    path.write_text("\n".join(lines) + "\n")
    return path


def test_annotation_keys_match_normalization_partitions_with_smaller_provider_limit(tmp_path):
    vcf = _vcf(tmp_path / "n.vcf", 1250)
    partition_size = 500
    normalize_keys = [workflow._batch_key(s, s + len(b)) for s, b in workflow._iter_variant_batches(vcf, "GRCh38", partition_size)]
    assert normalize_keys == ["0:500", "500:1000", "1000:1250"]
    calls = []

    class Provider:
        def annotate(self, batch, context):
            calls.append(len(batch))
            return [{"pos": v.position} for v in batch]

    annotated = 0
    for start, batch in workflow._iter_variant_batches(vcf, "GRCh38", partition_size):
        assert workflow._batch_key(start, start + len(batch)) in normalize_keys
        annotated += len(workflow._annotate_in_provider_batches(Provider(), batch, "hg38", 250))
    assert annotated == 1250
    assert calls == [250, 250, 250, 250, 250]


def test_partition_within_provider_limit_is_one_request():
    seen = []

    class Provider:
        def annotate(self, batch, context):
            seen.append(len(batch))
            return list(batch)

    assert workflow._annotate_in_provider_batches(Provider(), list(range(120)), "hg38", 250) == list(range(120))
    assert seen == [120]


def test_split_partition_gets_one_composite_response_identity():
    """Regression for the AWS rc11 run: a 500-record partition annotated in two VEP requests
    failed with 'Annotation response records do not share one provider response fingerprint'."""
    import hashlib

    class Provider:
        def __init__(self):
            self.n = 0

        def annotate(self, batch, context):
            self.n += 1
            digest = hashlib.sha256(f"response-{self.n}".encode()).hexdigest()
            return [{"pos": v, "_siraloom_annotation_provenance": {
                "provider": "VEP", "provider_version": "116", "response_sha256": digest,
                "tool_execution_record_id": f"exec-{self.n}"}} for v in batch]

    payloads = workflow._annotate_in_provider_batches(Provider(), list(range(500)), "hg38", 250)
    provenances = [p["_siraloom_annotation_provenance"] for p in payloads]
    assert len({p["response_sha256"] for p in provenances}) == 1
    assert len({p["provider_response_sha256"] for p in provenances}) == 2
    parts = provenances[0]["response_parts"]
    assert [(x["offset"], x["variant_count"], x["tool_execution_record_id"]) for x in parts] == [
        (0, 250, "exec-1"), (250, 250, "exec-2")]

    class Analysis:
        id = "a"
        reference_build = "GRCh38"

    class Resource:
        id = "r"
        version = "116"
        checksum = "c"

    # The workflow's own integrity check now accepts the partition.
    fingerprint = workflow._ensure_annotation_request_fingerprint(
        payloads, analysis=Analysis(), start=0, end=500, resource=Resource(),
        provider_id="VEP", provider_version="116")
    assert all(p["_siraloom_annotation_provenance"]["request_fingerprint"] == fingerprint for p in payloads)


def test_split_partition_without_a_response_digest_fails_closed():
    import pytest

    class Provider:
        def annotate(self, batch, context):
            return [{"pos": v, "_siraloom_annotation_provenance": {"provider": "VEP"}} for v in batch]

    with pytest.raises(ValueError, match="sub-request is missing its response fingerprint"):
        workflow._annotate_in_provider_batches(Provider(), list(range(300)), "hg38", 250)
