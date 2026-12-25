"""Save the released ClinGen expert-panel rule sets to a file for a server without internet.

Run it on a computer with internet, then copy the file to the references folder of the laboratory server:
    python -m scripts.resources.fetch_clingen_expert_panels clingen-expert-panels-2026-12.json.gz
"""
import sys
from pathlib import Path

from backend.app.acmg.expert_panels import fetch, write

if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "clingen-expert-panels.json.gz")
    document = fetch()
    write(document, target)
    print(f"{len(document['entities'])} rule sets written to {target}")
    if document["not_read"]:
        print("The registry did not answer for:", ", ".join(document["not_read"]))
