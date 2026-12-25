"""Seen on screen: a new stop variant with PVS1 and PM2 proposed was nowhere in Review, because no class was recorded."""
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from backend.app.api.v1.review import review_awaiting
from backend.app.infrastructure.db.models import ACMGAssessment, Classification, Variant
from backend.app.review.awaiting import suggested_class
from tests.test_review_queue import seed


def c(criterion, strength, direction="PATHOGENIC", method="STANDARD_ACMG_AMP"):
    return {"criterion": criterion, "strength": strength, "direction": direction, "combination_method": method}


@pytest.mark.parametrize("criteria, expected", [
    ([c("PVS1", "VERY_STRONG"), c("PM2", "SUPPORTING")], "LIKELY_PATHOGENIC"),
    ([c("PM2", "SUPPORTING")], "VUS"),
    ([c("PM2", "SUPPORTING"), c("BP4", "SUPPORTING", "BENIGN")], "CONFLICTING"),
    ([c("PVS1", "VERY_STRONG", method="POINT_BASED")], None),  # an expert panel's own way of combining is not approximated
    ([c("PM2", None)], None),
])
def test_suggestion_follows_the_same_rules_as_a_recorded_class(criteria, expected):
    assert suggested_class(criteria) == expected


def test_unclassified_variants_are_listed_strongest_first_and_nothing_is_stored():
    db, principal, analysis, classified = seed()

    def variant(position, *criteria):
        row = Variant(id=uuid4(), genome_build="GRCh38", chromosome="20", position=position, reference="C", alternate="T",
                      normalization_status="NORMALIZED", canonical_key=f"k{position}", identifiers={})
        db.add(row)
        db.flush()
        for item in criteria:
            add(row, item)
        return row

    def add(row, item):
        db.add(ACMGAssessment(id=uuid4(), variant_id=row.id, analysis_id=analysis.id, framework_name="ACMG/AMP", framework_version="2015",
                              criterion=item["criterion"], automated_assessment=item, state="PROPOSED"))
    variant(1, c("PM2", "SUPPORTING"))
    variant(2, c("PVS1", "VERY_STRONG"), c("PM2", "SUPPORTING"))
    variant(3)  # never assessed and outside the scope: not in this list
    add(classified, c("PM2", "SUPPORTING"))
    db.commit()
    before = db.scalar(select(func.count(Classification.id)))
    result = review_awaiting(analysis.id, db=db, principal=principal)
    assert result["total"] == 2
    assert [(i["position"], i["suggested_class"]) for i in result["items"]] == [(2, "LIKELY_PATHOGENIC"), (1, "VUS")]
    assert db.scalar(select(func.count(Classification.id))) == before
