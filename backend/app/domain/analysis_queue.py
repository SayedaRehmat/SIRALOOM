"""Which waiting analysis is handed to the workers next.

Waiting analyses stay in the database; only a few at a time are given to the message queue (which is strictly
first in, first out). So the choice is made when a worker becomes free, not when the case was submitted:
urgent cases first, then the laboratory account with the fewest cases in work, then the person with the fewest,
then the oldest. One department that submits a hundred cases takes turns with the others.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from uuid import UUID

from sqlalchemy import exists, func, select

from backend.app.infrastructure.db.models import Analysis, AnalysisDispatch, Case, WorkflowStep

URGENT, ROUTINE = "URGENT", "ROUTINE"
PRIORITIES = (URGENT, ROUTINE)
# Handed to the message queue but not yet started, per worker pool. Small, so that an urgent case waits behind few;
# more than one, so that workers that become free together do not wait for the next hand-over.
HANDED_OVER_AHEAD = 2


def _only_short_steps_left():
    """The hours of work are done: what follows a person's decision takes a minute.

    Such an analysis does not wait for its turn behind new genomes and exomes. It runs in the places for short jobs;
    otherwise a reviewed case could not be reported until every case behind it had been annotated.
    """
    return exists().where(WorkflowStep.analysis_id == Analysis.id, WorkflowStep.step_id == "build_evidence",
                          WorkflowStep.status == "SUCCEEDED").correlate(Analysis)


def only_short_steps_left(db, analysis_id) -> bool:
    return bool(db.scalar(select(Analysis.id).where(Analysis.id == analysis_id, _only_short_steps_left())))


def _handed_over(db, queue: str) -> int:
    return int(db.scalar(select(func.count(func.distinct(Analysis.id))).join(
        AnalysisDispatch, AnalysisDispatch.analysis_id == Analysis.id).where(
        Analysis.status == "QUEUED", AnalysisDispatch.status == "PUBLISHED",
        Analysis.queue_task_id == AnalysisDispatch.task_id, Analysis.toolchain_queue == queue,
        ~_only_short_steps_left())) or 0)


def must_wait_for_turn(db, analysis) -> bool:
    if only_short_steps_left(db, analysis.id):
        return False
    return _handed_over(db, str(getattr(analysis, "toolchain_queue", None) or "")) >= HANDED_OVER_AHEAD


def waiting_in_order(db) -> list[tuple[UUID, UUID, str]]:
    """(dispatch id, analysis id, worker pool) of every waiting analysis, in the order they will be handed over."""
    waiting = [row for row in db.execute(select(
        AnalysisDispatch.id, Analysis.id, Analysis.toolchain_queue, Case.organization_id, Analysis.created_by,
        Case.priority, AnalysisDispatch.created_at, Analysis.queue_task_id,
    ).join(Analysis, Analysis.id == AnalysisDispatch.analysis_id).join(Case, Case.id == Analysis.case_id).where(
        Analysis.status == "QUEUED", AnalysisDispatch.status == "PENDING")).all() if row[7] == str(row[0])]
    in_work = db.execute(select(Case.organization_id, Analysis.created_by, func.count(func.distinct(Analysis.id))).join(
        Case, Case.id == Analysis.case_id).outerjoin(AnalysisDispatch, AnalysisDispatch.task_id == Analysis.queue_task_id).where(
        (Analysis.status == "RUNNING") | ((Analysis.status == "QUEUED") & (AnalysisDispatch.status == "PUBLISHED"))
    ).group_by(Case.organization_id, Analysis.created_by)).all()
    by_account: Counter = Counter()
    by_person: Counter = Counter()
    for account, person, number in in_work:
        by_account[account] += number
        by_person[account, person] += number
    # Within one person's cases the order is fixed, so only the first of each group is compared.
    groups: dict[tuple, list] = defaultdict(list)
    for row in sorted(waiting, key=lambda r: (r[6], str(r[1])), reverse=True):
        groups[row[5] == URGENT, row[3], row[4]].append(row)
    ordered = []
    while groups:
        key = min(groups, key=lambda k: (not k[0], by_account[k[1]], by_person[k[1], k[2]], groups[k][-1][6]))
        row = groups[key].pop()
        if not groups[key]:
            del groups[key]
        by_account[key[1]] += 1
        by_person[key[1], key[2]] += 1
        ordered.append((row[0], row[1], row[2]))
    return ordered


def next_dispatches(db) -> list[UUID]:
    """Dispatches to hand to the message queue now."""
    room: dict[str, int] = {}
    chosen = []
    for dispatch_id, analysis_id, queue in waiting_in_order(db):
        if only_short_steps_left(db, analysis_id):
            chosen.append(dispatch_id)
            continue
        if queue not in room:
            room[queue] = HANDED_OVER_AHEAD - _handed_over(db, queue)
        if room[queue] > 0:
            room[queue] -= 1
            chosen.append(dispatch_id)
    return chosen
