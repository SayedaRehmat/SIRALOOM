"""A very small file with three variants, for the test of a new installation."""
print("##fileformat=VCFv4.2\n##contig=<ID=chr20,length=64444167>")
print('##FILTER=<ID=PASS,Description="All filters passed">')
for key, kind in (("GT", "String"), ("DP", "Integer"), ("GQ", "Integer")):
    print(f'##FORMAT=<ID={key},Number=1,Type={kind},Description="{key}">')
print("\t".join("#CHROM POS ID REF ALT QUAL FILTER INFO FORMAT SMOKE".split()))
for position in (1000000, 1000500, 1001000):
    print(f"chr20\t{position}\t.\tA\tG\t60\tPASS\t.\tGT:DP:GQ\t0/1:30:99")
