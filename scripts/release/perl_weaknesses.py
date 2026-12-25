"""Known weaknesses in the Perl that Ensembl VEP brings along: perl_weaknesses.py IMAGE_OR_PERL.

The general scan does not see single Perl modules inside a Conda folder. This reads them with the Perl of the image and compares
them with the public list of the CPAN Security Group. It informs and never stops a release: VEP runs with --offline, fixed
options and on files that SIRALOOM has rewritten itself; only what VEP really loads could matter (column "used by VEP").
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

FEED = "https://cpan-security.github.io/cpansa-feed/cpansa.json"
LIST = r"""use File::Find; use Module::Metadata; my %v; $v{perl}=sprintf("%vd",$^V);
find({no_chdir=>1,wanted=>sub{return unless /\.pm$/; my $m=eval{Module::Metadata->new_from_file($_)} or return; my $n=$m->name or return;
for my $d (@INC){ (my $f="$n.pm")=~s{::}{/}g; if(-e "$d/$f"){ return unless "$d/$f" eq $_; last } } $v{$n}=$m->version ? $m->version->numify : 0}}, grep {-d} @INC);
print "$_\t$v{$_}\n" for sort keys %v"""
USED = "Module::Load File::Path DBI LWP HTTP::Message IO::Socket::SSL Socket Storable JSON::XS JSON perl Encode Bio::DB::HTS".split()


def number(text: str) -> tuple[int, ...]:
    """Perl counts 1.5 as 1.500: versions with one point are compared in groups of three digits."""
    text = text.lstrip("v").split("_")[0].split("-")[0]
    parts = text.split(".")
    if len(parts) == 2 and not parts[0].startswith("5_"):
        digits = parts[1].ljust(-(-len(parts[1]) // 3) * 3, "0")
        parts = [parts[0], *(digits[i:i + 3] for i in range(0, len(digits), 3))]
    return tuple(int(p) for p in parts if p.isdigit()) + (0,) * (6 - len(parts))


def affected(version: str, ranges: list[str]) -> bool:
    have = number(version)
    test = {"<": have.__lt__, "<=": have.__le__, ">": have.__gt__, ">=": have.__ge__, "=": have.__eq__, "==": have.__eq__}
    for one in ranges:
        rules = re.findall(r"(<=|>=|==|=|<|>)\s*v?([\d._]+)", one)
        if rules and all(test[sign](number(limit)) for sign, limit in rules):
            return True
    return False


def main() -> int:
    target = sys.argv[1]
    command = [target] if Path(target).exists() else ["docker", "run", "--rm", "--network", "none", "--entrypoint", "/opt/vep/bin/perl", target]
    env = {"PATH": f"{Path(target).parent}:/usr/bin:/bin"} if len(command) == 1 else None
    done = subprocess.run([*command, "-e", LIST], capture_output=True, text=True, env=env)
    modules = dict(line.split("\t") for line in done.stdout.splitlines() if "\t" in line)
    if len(modules) < 100:
        raise SystemExit(f"The Perl modules could not be read: {done.stderr[-400:]}")
    with urllib.request.urlopen(FEED, timeout=60) as answer:
        feed = json.load(answer)
    print(f"\n## Perl modules of Ensembl VEP ({len(modules)} compared with the list of the CPAN Security Group)\n\n| Number | Module | Version | Used by VEP | What |\n|---|---|---|---|---|")
    count = 0
    for name, version in sorted(modules.items(), key=lambda m: (m[0] not in USED, m[0])):
        entries = feed.get(name.replace("::", "-")) or []
        for entry in entries if isinstance(entries, list) else entries.get("advisories", []):
            if affected(version, entry.get("affected_versions") or []):
                count += 1
                what = " ".join((entry.get("description") or "").split())[:140].replace("|", "/")
                print(f"| {', '.join(entry.get('cves') or []) or entry.get('cpansa_id', '')} | {name} | {version} | {'yes' if name in USED else 'no'} | {what} |")
    print(f"\n{count} entries. For information; see SECURITY_PRIVACY_EVIDENCE.md, section 6.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
