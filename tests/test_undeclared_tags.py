"""Files whose header does not describe every tag."""


def test_tags_that_the_header_does_not_describe_are_described(tmp_path):
    """The VCF standard allows them; "INFO tag id is too large" ended the whole analysis (N428)."""
    from backend.app.domain.vcf_tools import _missing_header_lines, _write_original_record_info_header

    complaints = "\n".join((
        "[W::vcf_parse_info] INFO 'Func.refGene' at chr20:5 is not defined in the header, assuming Type=String",
        "[W::vcf_parse_format_dict2] FORMAT 'AD' at chr20:5 is not defined in the header, assuming Type=String",
        "[W::vcf_parse_filter] FILTER 'q10' is not defined in the header",
        "[W::vcf_parse] Contig 'chr20' is not defined in the header. (Quick workaround: index the file with tabix.)",
        "[W::vcf_parse_info] INFO 'Func.refGene' at chr20:9 is not defined in the header, assuming Type=String"))
    lines = _missing_header_lines(complaints)
    assert lines.count("\n") == 4 and "##INFO=<ID=Func.refGene,Number=.,Type=String" in lines and "##FORMAT=<ID=AD,Number=R,Type=Integer" in lines
    assert "##FILTER=<ID=q10," in lines and "##contig=<ID=chr20>" in lines and _missing_header_lines("") == ""
    source, target = tmp_path / "a.vcf", tmp_path / "b.vcf"
    source.write_text("##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\nchr20\t5\t.\tA\tC\t.\tq10\tFunc.refGene=x\n")
    _write_original_record_info_header(source, target, lines)
    text = target.read_text()
    assert text.index("##FILTER=<ID=q10") < text.index("#CHROM") < text.index("\nchr20\t5")
