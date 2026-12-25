"""Analyses and short jobs have separate places, so that a genome never holds up uploads, reports or result delivery."""
import os
import signal
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/start_worker.sh"


def _start(tmp_path, body, **env):
    fake = tmp_path / "celery"
    fake.write_text(f'#!/bin/sh\necho "$@" >> {tmp_path}/calls\n{body}\n')
    fake.chmod(0o755)
    return subprocess.Popen(["sh", str(SCRIPT)], env={"PATH": f"{tmp_path}:{os.environ['PATH']}", **env})


def _calls(tmp_path, number):
    for _ in range(100):
        lines = (tmp_path / "calls").read_text().splitlines() if (tmp_path / "calls").exists() else []
        if len(lines) >= number:
            return {line.split("--hostname=")[1].split("@")[0]: line for line in lines}
        time.sleep(0.05)
    raise AssertionError(lines)


@pytest.mark.parametrize("env,analyses,jobs", [
    ({}, "--concurrency=2 --queues=bioinformatics.bcftools.1_25", "--concurrency=2 --queues=celery,bioinformatics.bcftools.1_25.files"),
    ({"CELERY_CONCURRENCY": "8", "CELERY_SHORT_JOBS": "3", "CELERY_QUEUES": "bioinformatics.bcftools.1_24"},
     "--concurrency=8 --queues=bioinformatics.bcftools.1_24", "--concurrency=3 --queues=bioinformatics.bcftools.1_24.files"),
])
def test_two_groups_and_a_clean_stop(tmp_path, env, analyses, jobs):
    process = _start(tmp_path, f"trap 'echo stopped >> {tmp_path}/ended; exit 0' TERM\nwhile :; do sleep 0.1; done", **env)
    calls = _calls(tmp_path, 2)
    assert calls["analyses"].endswith(analyses) and calls["jobs"].endswith(jobs)
    process.send_signal(signal.SIGTERM)
    assert process.wait(10) == 0
    assert (tmp_path / "ended").read_text().splitlines() == ["stopped", "stopped"]


def test_the_service_ends_when_one_group_ends(tmp_path):
    process = _start(tmp_path, 'case "$*" in *jobs@*) exit 3;; esac\nwhile :; do sleep 0.1; done')
    assert process.wait(15) == 1   # the container is started again


def test_checks_of_uploads_go_to_the_short_places():
    from backend.app.infrastructure.queue.celery_app import files_queue

    assert files_queue("bioinformatics.bcftools.1_25") == "bioinformatics.bcftools.1_25.files"
