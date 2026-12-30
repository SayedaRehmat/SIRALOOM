from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "SIRALOOM"
    app_env: str = "development"
    api_version: str = "v1"
    log_level: str = "INFO"

    database_url: str
    redis_url: str

    artifact_root: str = "/data/siraloom/artifacts"
    # Deployment-owned allowlist of per-organization artifact targets. Profiles
    # may reference target IDs but can never supply filesystem paths or buckets.
    artifact_storage_targets_json: str = "{}"
    # Hard application-level upper bound; labs can raise it per deployment via MAX_ARTIFACT_UPLOAD_BYTES.
    max_artifact_upload_bytes: int = Field(default=512 * 1024 * 1024, gt=0)
    # Laboratory storage the instrument/secondary-analysis pipeline writes VCFs to (NAS mount,
    # sequencer output share). Comma-separated absolute paths; VCFs under them can be imported
    # into a case without a browser upload. Empty disables import.
    lab_import_roots: str = ""
    # Limit for files imported from laboratory storage or uploaded in resumable chunks (gVCFs
    # and multi-sample genome VCFs reach tens of GB). Bounded by the capacity preflight.
    max_large_artifact_bytes: int = Field(default=200 * 1024 * 1024 * 1024, gt=0)
    # Bytes per chunk of a resumable browser upload (each request stays under proxy limits).
    upload_chunk_bytes: int = Field(default=32 * 1024 * 1024, gt=0)
    resource_cache_root: str = "/data/siraloom/resource-cache"
    resource_staging_allowed_hosts: str = ""
    resource_staging_local_source_roots: str = "/data/references"
    # Files the laboratory already has on another disk (SIRALOOM_EXISTING_REFERENCES_DIR of the installation), read only.
    existing_references_root: str = "/data/existing-references"
    # Standard resources exceed 5 GB (ClinVar VCV XML ~6 GB, Ensembl VEP cache ~28 GB).
    resource_staging_max_bytes: int = Field(default=64 * 1024 * 1024 * 1024, gt=0)
    resource_staging_timeout_seconds: float = Field(default=30.0, gt=0)
    worker_scratch_root: str = "/data/siraloom/scratch"
    # Hosts the laboratory's result-delivery policy may send signed reports to (LIMS / interface engine).
    integration_result_allowed_hosts: str = ""
    # Direct line for HL7 v2 orders (MLLP), served by backend.app.integration.mllp_listener. Empty port: switched off.
    lims_mllp_port: str = ""
    lims_mllp_key: str = ""                 # an integration key made in Settings; it names the laboratory
    lims_mllp_allowed_sources: str = ""     # addresses or networks of the LIMS, separated by commas
    lims_mllp_tls_cert: str = ""
    lims_mllp_tls_key: str = ""
    lims_mllp_tls_client_ca: str = ""       # when set, the LIMS must show a certificate of this authority
    lims_mllp_host: str = "127.0.0.1"       # where the API finds the listener, to show whether it answers
    storage_capacity_preflight_enabled: bool = False
    analysis_artifact_output_multiplier: float = Field(default=1.0, gt=0)
    analysis_scratch_multiplier: float = Field(default=2.0, gt=0)
    # Database and stored responses written per variant of the file (annotation, frequencies, evidence, indexes).
    # Measured 6-8 KB; a whole genome of 4.7 million variants therefore needs about 45 GB. 0 leaves this part out,
    # for an installation whose database is on another disk.
    analysis_bytes_per_variant: int = Field(default=10_000, ge=0)
    # Size of the disk that holds the database when it is NOT the disk of the data folder (another server, a managed
    # database, its own volume). 0 = same disk. Used space is measured; only the size must be told.
    database_disk_total_gb: float = Field(default=0, ge=0)
    # Finished analyses are archived automatically after this many days (domain.analysis_archive). 0 = only by hand.
    archive_after_days: int = Field(default=0, ge=0)
    analysis_storage_headroom_bytes: int = Field(default=1024 * 1024 * 1024, ge=0)
    # One immutable scientific execution profile per process/container. Different
    # profiles run in separate worker images; never rely on PATH selecting a random tool.
    bcftools_profile_id: str = "bcftools-1.25-htslib-1.25-linux-64"
    # Additional immutable scientific worker profiles enabled by the operator.
    bcftools_enabled_profile_ids: str = ""
    bcftools_executable: str = "bcftools"
    # Before an analysis or reanalysis is queued, confirm the worker answers and the selected resources' files exist.
    analysis_runtime_gate: bool = True
    bcftools_version: str = "1.25"
    htslib_version: str = "1.25"

    genebe_enabled: bool = False
    genebe_email: str | None = None
    genebe_api_key: str | None = None
    genebe_base_url: str = (
        "https://api.genebe.net/cloud/api-public/v1"
    )
    genebe_timeout_seconds: float = 60.0
    genebe_max_batch: int = 1000
    # Variants per local VEP run. VEP has a fixed start-up cost (Perl, cache and plugin
    # initialisation) per invocation; Ensembl advises running it over large inputs (its own
    # internal buffer is 5,000 variants). One run per workflow partition, at most this many.
    vep_max_batch: int = 5000
    # VEP --fork: parallel processes inside one VEP run (Ensembl's documented way to use several
    # cores; output order and content are unchanged). 0 = available CPUs divided by the worker's
    # concurrent analyses (CELERY_CONCURRENCY), capped at 8.
    vep_fork: int = 0
    # Build the ClinVar derived query index during resource qualification (one-time cost at
    # onboarding) instead of inside the first analysis that uses the release.
    clinvar_index_at_qualification: bool = True
    # VEP's answers are kept for the next patient with the same variant (adapters/annotation/vep_reuse.py). 0 = off.
    annotation_reuse_max_gb: float = 40
    genebe_retry_attempts: int = 3
    genebe_retry_backoff_seconds: float = 2.0
    genebe_retry_max_backoff_seconds: float = 30.0
    genebe_gnomad_resource_version: str = (
        "4.1-provider-aggregate"
    )

    gnomad_enabled: bool = False
    gnomad_graphql_endpoint: str = (
        "https://gnomad.broadinstitute.org/api"
    )
    gnomad_dataset_id: str = "gnomad_r4"
    gnomad_graphql_delay_seconds: float = 0.0

    # The cytogenetic band file of GRCh38 (`cytoBand.txt` or `cytoBand.txt.gz`), which the laboratory installs. With it,
    # SIRALOOM writes the ISCN 2020 name of a copy number and of a rearrangement beside the HGVS name. Without it, it writes
    # no band and no `arr` name: a band cannot be guessed.
    # The MITOMAP table of mitochondrial disease variants, which the laboratory downloads under its own MITOMAP license
    # (free for academic use; a commercial license is the laboratory's decision). Without it SIRALOOM shows no MITOMAP
    # status and the mitochondrial lane works as before. A status is never turned into a class.
    # Public catalogs of copy numbers the laboratory installs: the DGV variants table (free, with attribution) and
    # DECIPHER's population file (a license agreement for commercial use). They are shown to the reviewer beside
    # gnomAD-SV and never score: the ACMG/ClinGen point system stays on ClinGen's curated regions and on a frequency the
    # laboratory can defend.
    dgv_variants_file: str | None = None
    decipher_population_file: str | None = None

    mitomap_disease_file: str | None = None

    cytogenetic_bands_file: str | None = None

    reference_fasta: str | None = None
    reference_fai: str | None = None
    reference_remote_enabled: bool = False
    reference_remote_grch38_endpoint: str = "https://rest.ensembl.org"
    reference_remote_grch37_endpoint: str = "https://grch37.rest.ensembl.org"
    reference_remote_timeout_seconds: float = 20.0
    reference_remote_window_flank: int = 1000
    reference_remote_retry_attempts: int = 3
    reference_remote_retry_backoff_seconds: float = 1.5

    public_base_url: str = "http://localhost:8000"
    frontend_origin: str = "http://localhost:3000"

    # Identity provider for this installation. SIRALOOM is infrastructure
    # independent: laboratories choose built-in accounts (``local``), their own
    # enterprise identity provider (``oidc``: Keycloak, Microsoft Entra ID,
    # ADFS, Okta, ...), or the hosted SIRALOOM Firebase project (``firebase``).
    # Unset: existing hosted configurations (Firebase project configured) keep
    # Firebase; every other installation defaults to built-in accounts.
    auth_provider: str | None = None
    # Require bearer authentication even in development/test environments.
    auth_required: bool = False

    # Email to the laboratory's own mail server; empty: no email is sent. Emails never contain patient data.
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: str = "starttls"          # starttls | tls | none
    smtp_username: str | None = None
    smtp_password: str | None = Field(default=None, repr=False)
    smtp_ca_file: str | None = None
    # Certificate of the hospital's own authority, trusted in addition to the public ones. Used when the file exists.
    trusted_ca_file: str = "/etc/siraloom/license/trusted-ca.pem"
    mail_from: str | None = None
    # Monitoring (GET /api/v1/metrics) answers only to a program that shows this token; empty: switched off.
    metrics_token: str | None = Field(default=None, repr=False)
    local_auth_secret: str | None = None
    local_auth_token_ttl_minutes: int = Field(default=480, ge=5, le=7 * 24 * 60)
    local_auth_min_password_length: int = Field(default=12, ge=8, le=256)
    local_auth_max_failed_attempts: int = Field(default=5, ge=1, le=100)
    local_auth_lockout_minutes: int = Field(default=15, ge=1, le=24 * 60)

    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_client_id: str | None = None
    oidc_jwks_url: str | None = None
    oidc_algorithms: str = "RS256,ES256,PS256"
    oidc_scopes: str = "openid email profile"
    oidc_email_claim: str = "email"
    oidc_name_claim: str = "name"
    oidc_require_verified_email: bool = True
    oidc_http_timeout_seconds: float = Field(default=10.0, gt=0)

    # Commercial installation identity and signed license (see `siraloom license`).
    installation_id: str | None = None
    license_file: str | None = None
    siraloom_machine: str | None = None   # Kubernetes: the machine code of the cluster, from the chart (platform/license_place.py)
    license_public_key: str | None = None
    # off: no checks (development); warn: report status only; enforce: block new
    # analyses without a valid license. Existing records are never license-gated.
    license_enforcement: str = "off"
    # Laboratory policy: the report signatory must differ from the person who prepared the draft.
    report_independent_signout_required: bool = False
    # Clinical reports require two patient identifiers and the ordering clinician.
    report_patient_identification_required: bool = True
    # Installation edition presented to users: self_hosted | hosted.
    deployment_mode: str = "self_hosted"

    firebase_project_id: str | None = None
    firebase_credentials_path: str | None = None
    firebase_auth_required: bool = False
    firebase_issuer: str | None = None
    firebase_storage_enabled: bool = False
    firebase_storage_bucket: str | None = None

    organization_self_signup_enabled: bool = False
    organization_first_bootstrap_enabled: bool = False
    organization_require_storage_profile: bool = False

    celery_concurrency: int = 2
    celery_worker_max_tasks_per_child: int = 20
    # A RUNNING or CANCEL_REQUESTED analysis that no worker holds and that shows no
    # progress for this long is resumed (or its cancellation finalized).
    analysis_execution_stale_minutes: int = 15
    celery_worker_prefetch_multiplier: int = 1

    partition_default_resource_class: str = "LIGHT"
    partition_scheduler_cpu_capacity: float = 2.0
    partition_scheduler_memory_mb: int = 4096
    partition_lease_seconds: int = 900
    partition_max_attempts: int = 3

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    @property
    def authentication_required(self) -> bool:
        return bool(self.auth_required or self.firebase_auth_required)

    @property
    def normalized_auth_provider(self) -> str:
        if self.auth_provider and self.auth_provider.strip():
            return self.auth_provider.strip().lower()
        if self.firebase_project_id or self.firebase_auth_required:
            return "firebase"
        return "local"

    @model_validator(mode="after")
    def validate_production_and_scientific_toolchain(self) -> "Settings":
        provider = self.normalized_auth_provider
        if self.license_enforcement.strip().lower() not in {"off", "warn", "enforce"}:
            raise ValueError("LICENSE_ENFORCEMENT must be one of: off, warn, enforce")
        if self.smtp_security.strip().lower() not in {"starttls", "tls", "none"}:
            raise ValueError("SMTP_SECURITY must be one of: starttls, tls, none")
        if self.smtp_host and not self.mail_from:
            raise ValueError("SMTP_HOST needs MAIL_FROM, the sender address of the messages")
        if self.metrics_token and len(self.metrics_token) < 16:
            raise ValueError("METRICS_TOKEN must contain at least 16 characters")
        if provider not in {"firebase", "oidc", "local"}:
            raise ValueError("AUTH_PROVIDER must be one of: firebase, oidc, local")
        if provider == "local" and self.app_env.strip().lower() == "production":
            if not self.local_auth_secret or len(self.local_auth_secret) < 32:
                raise ValueError("Production LOCAL_AUTH_SECRET must contain at least 32 characters")
        if provider == "oidc" and (not self.oidc_issuer or not self.oidc_audience):
            raise ValueError("AUTH_PROVIDER=oidc requires OIDC_ISSUER and OIDC_AUDIENCE")
        if self.app_env.strip().lower() == "production":
            try:
                parsed = urlsplit(self.redis_url)
                authenticated = (
                    parsed.scheme in {"redis", "rediss"}
                    and bool(parsed.hostname)
                    and bool(parsed.password)
                    and len(parsed.password) >= 32
                )
            except ValueError:
                authenticated = False
            if not authenticated:
                raise ValueError(
                    "Production REDIS_URL must use redis/rediss with an AUTH secret of at least 32 characters"
                )

        # Never allow an unregistered, mismatched, or security-unreviewed native
        # toolchain to silently become the executable used for VCF parsing.
        from backend.app.domain.toolchain_profiles import (
            ToolchainProfileError,
            resolve_toolchain_profile,
        )
        try:
            resolve_toolchain_profile(
                self.bcftools_profile_id,
                bcftools_version=self.bcftools_version,
                htslib_version=self.htslib_version,
            )
        except ToolchainProfileError as exc:
            raise ValueError(f"Invalid configured BCFtools/HTSlib profile: {exc}") from exc
        from backend.app.domain.toolchain_profiles import enabled_toolchain_profile_ids
        try:
            enabled_toolchain_profile_ids(
                self.bcftools_profile_id,
                self.bcftools_enabled_profile_ids,
            )
        except ToolchainProfileError as exc:
            raise ValueError(f"Invalid enabled BCFtools/HTSlib profiles: {exc}") from exc
        return self


settings = Settings()
