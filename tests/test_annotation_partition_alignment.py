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
