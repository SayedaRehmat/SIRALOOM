# Release qualification — packaged installation on clean infrastructure

**Release:** 1.0.0-rc1 (branch `claude/festive-brown-tmtnqy`, commit `51a1927`)
**Date:** 2026-12-04
**Harness:** `scripts/release/aws_release_qualification.py`
**Host:** fresh AWS EC2 `m7i-flex.large` (2 vCPU, 8 GiB RAM, 80 GB encrypted gp3), Ubuntu 24.04 LTS, Docker Engine 29.10.1, region `ap-southeast-2`. The host was terminated after the run.

## Procedure

1. Build the API, scientific worker and web images, plus the customer bundle, from source (`deploy/build-release.sh`).
2. Remove all images from the host, then load them only from the bundle's offline archive (`siraloomctl load`). This simulates an air-gapped site.
3. Run an unattended install (`SIRALOOM_NONINTERACTIVE=1 siraloomctl install`) with built-in accounts, the installation's own TLS CA and license enforcement on.
4. Run the post-install acceptance test (`smoke-test.sh`) through the TLS reverse proxy.
5. Activate a license: generate a vendor key, issue a license for the generated Installation ID, install it, and re-check enforcement.
6. Do a full stop/start and check data and sessions; back up and verify checksums; check the security posture.

## Results: 24 / 24 PASS

```
PASS  release images and bundle built in 302s
PASS  offline image bundle loaded
PASS  unattended install reached readiness in 19s
PASS  platform descriptor served through TLS proxy
PASS  fresh installation requires setup
PASS  web setup page served
PASS  first laboratory and administrator created
PASS  setup closes after first use
PASS  built-in account sign-in
PASS  unauthenticated API access rejected
PASS  session resolves organization role
PASS  case created
PASS  specimen accessioned with VCF sample mapping (NA12878)
PASS  VCF uploaded with integrity hash 8108fa847c8d
PASS  scientific worker validated VCF with pinned BCFtools
PASS  unlicensed installation refuses new analyses (HTTP 402)
PASS  signed license installed and verified offline
PASS  licensed installation accepts analysis request (HTTP 201: {"analysis_id":"14c1f2af-9869-4f17-976f-e44270222b47","case_id":"608260a0-d0ef-4f63-b96b-4dae39e1a2e2","status":"CREATED","analysis_version":1,"parent_analysis_id":null,"workflow_id":"variant-v1","wor)
PASS  doctor fully green after licensing
PASS  data and sessions survive full restart
PASS  checksummed backup created and verified
PASS  only the TLS proxy publishes ports
PASS  generated secrets file is mode 600
PASS  API runs as non-root
```

## Scope and limits

- **What this establishes.** The packaged installation, identity, licensing, accessioning, VCF integrity and worker validation, persistence and backup work on clean infrastructure from the offline bundle.
- **What it does not establish.** It does not cover interpretation results. No annotation, population or ACMG resources were installed, so the created analysis stops at resource preflight by design. It does not cover performance at exome or genome scale, restore onto a second host, OIDC against a real identity provider, or clinical validity.
- **Synthetic data only.** The input was the synthetic DeepVariant-format fixture `tests/fixtures/vcf/callers/deepvariant_1_10_0_golden.vcf` (SHA-256 prefix `8108fa847c8d`).
- **Defects found by earlier runs on the same day, all fixed before this run:**
  - presigned URLs used the global S3 endpoint;
  - the bundle omitted `smoke-test.sh`;
  - the smoke test skipped specimen sample-name accessioning. The platform correctly rejected that upload with `VCF_SAMPLE_MAPPING_REQUIRED`.
