import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError
from backend.app.config import settings
from backend.app.infrastructure.db.deadlock import DeadlockRetryMiddleware
from backend.app.api.storable_text import StorableTextMiddleware
from backend.app.auth.principal import get_current_principal
from backend.app.api.v1 import (
    cases_router, artifacts_router, analyses_router, variants_router,
    populations_router, cnv_router, mito_router, gene_copies_router, repeats_router, rearrangements_router, chromosomes_router, pharmacogenomics_router, review_router, reports_router, audit_router,
    health_router, evidence_router, acmg_router,
    auth_router, resources_router, storage_router, workflow_router, ploidy_router,
)
from backend.app.api.v1.phenotypes import router as phenotypes_router
from backend.app.api.v1.clinical_intake import router as clinical_intake_router
from backend.app.api.v1.evidence_context import router as evidence_context_router
from backend.app.api.v1.literature import router as literature_router
from backend.app.api.v1.clingen import router as clingen_router
from backend.app.api.v1.laboratory_policies import router as laboratory_policies_router
from backend.app.api.v1.validation import router as validation_router
from backend.app.api.v1.integration import admin_router as integration_admin_router
from backend.app.api.v1.integration import machine_router as integration_machine_router
from backend.app.api.v1.large_intake import router as large_intake_router
from backend.app.api.v1.variant_reports import router as variant_reports_router
from backend.app.api.v1.pedigree import router as pedigree_router
from backend.app.api.v1.quality import router as quality_router
from backend.app.api.v1.clinical_followup import router as clinical_followup_router
from backend.app.api.v1.reanalysis import router as reanalysis_router
from backend.app.api.v1.membership import router as membership_router
from backend.app.api.v1.case_access import router as case_access_router
from backend.app.api.v1.local_auth import router as local_auth_router
from backend.app.api.v1.platform import router as platform_router
from backend.app.api.v1.system import router as system_router
from backend.app.api.v1.data_sources import router as data_sources_router
from backend.app.api.v1.metrics import router as metrics_router
from backend.app.api.v1.patient_erasures import router as patient_erasures_router
from backend.app.api.v1.gene_panels import router as gene_panels_router
from backend.app.api.v1.phenotype_prioritisation import router as phenotype_prioritisation_router
from backend.app.platform import PLATFORM_NAME, PLATFORM_VERSION
from backend.app.platform.modules import discover_modules

app = FastAPI(title=f"{settings.app_name} Platform API", version=PLATFORM_VERSION)

# Inside CORS, so that its own answer can be read by the browser too.
app.add_middleware(DeadlockRetryMiddleware)
app.add_middleware(StorableTextMiddleware)


@app.exception_handler(DataError)
async def value_not_storable(_request, exc: DataError):
    """A number or a date outside of what the database holds is a wrong entry, not a fault of the program."""
    logging.getLogger(__name__).warning("A value was refused by the database: %s", type(exc.orig).__name__)
    return JSONResponse(status_code=422, content={"detail": "A number or a date in this request is outside the possible range."})


app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted({
        origin.strip().rstrip("/")
        for origin in settings.frontend_origin.split(",")
        if origin.strip()
    } | ({"https://siraloom.vercel.app"} if settings.normalized_auth_provider == "firebase" else set())),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Siraloom-Session-State"],
)

app.include_router(health_router, prefix="/api/v1")
app.include_router(metrics_router, prefix="/api/v1")      # guarded by its own token
secured = [Depends(get_current_principal)]
app.include_router(cases_router, prefix="/api/v1", dependencies=secured)
app.include_router(case_access_router, prefix="/api/v1", dependencies=secured)
app.include_router(artifacts_router, prefix="/api/v1", dependencies=secured)
app.include_router(large_intake_router, prefix="/api/v1", dependencies=secured)
app.include_router(analyses_router, prefix="/api/v1", dependencies=secured)
app.include_router(variants_router, prefix="/api/v1", dependencies=secured)
app.include_router(populations_router, prefix="/api/v1", dependencies=secured)
app.include_router(review_router, prefix="/api/v1", dependencies=secured)
app.include_router(cnv_router, prefix="/api/v1", dependencies=secured)
app.include_router(mito_router, prefix="/api/v1", dependencies=secured)
app.include_router(gene_copies_router, prefix="/api/v1", dependencies=secured)
app.include_router(repeats_router, prefix="/api/v1", dependencies=secured)
app.include_router(pharmacogenomics_router, prefix="/api/v1", dependencies=secured)
app.include_router(chromosomes_router, prefix="/api/v1", dependencies=secured)
app.include_router(rearrangements_router, prefix="/api/v1", dependencies=secured)
app.include_router(reports_router, prefix="/api/v1", dependencies=secured)
app.include_router(audit_router, prefix="/api/v1", dependencies=secured)
app.include_router(evidence_router, prefix="/api/v1", dependencies=secured)
app.include_router(acmg_router, prefix="/api/v1", dependencies=secured)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(local_auth_router, prefix="/api/v1")
app.include_router(platform_router, prefix="/api/v1")
app.include_router(system_router, prefix="/api/v1", dependencies=secured)
app.include_router(membership_router, prefix="/api/v1")
app.include_router(clingen_router, prefix="/api/v1", dependencies=secured)
app.include_router(laboratory_policies_router, prefix="/api/v1", dependencies=secured)
app.include_router(validation_router, prefix="/api/v1", dependencies=secured)
app.include_router(integration_admin_router, prefix="/api/v1", dependencies=secured)
# Machine endpoints authenticate with the laboratory's integration key, not a user session.
app.include_router(integration_machine_router, prefix="/api/v1")


@app.get("/")
def root():
    return {
        "platform": PLATFORM_NAME,
        "version": PLATFORM_VERSION,
        "modules": [m.id for m in discover_modules()],
        "api": "/api/v1",
    }


app.include_router(variant_reports_router, prefix="/api/v1", dependencies=secured)
app.include_router(phenotypes_router, prefix="/api/v1", dependencies=secured)
app.include_router(clinical_intake_router, prefix="/api/v1", dependencies=secured)
app.include_router(evidence_context_router, prefix="/api/v1", dependencies=secured)
app.include_router(literature_router, prefix="/api/v1", dependencies=secured)

app.include_router(pedigree_router, prefix="/api/v1", dependencies=secured)

app.include_router(quality_router, prefix="/api/v1", dependencies=secured)
app.include_router(clinical_followup_router, prefix="/api/v1", dependencies=secured)

app.include_router(reanalysis_router, prefix="/api/v1", dependencies=secured)
app.include_router(resources_router, prefix="/api/v1", dependencies=secured)
app.include_router(data_sources_router, prefix="/api/v1", dependencies=secured)
app.include_router(patient_erasures_router, prefix="/api/v1", dependencies=secured)

app.include_router(storage_router, prefix="/api/v1", dependencies=secured)
app.include_router(workflow_router, prefix="/api/v1", dependencies=secured)
app.include_router(ploidy_router, prefix="/api/v1", dependencies=secured)
app.include_router(gene_panels_router, prefix="/api/v1", dependencies=secured)
app.include_router(phenotype_prioritisation_router, prefix="/api/v1", dependencies=secured)
