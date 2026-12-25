"""Run heavy Python work in helper processes, so an analysis uses more than one processor.

Python runs one thread at a time per process. Reading annotation output and building rows for five million
variants in the workflow's own process kept a 16-processor server at about 10 % (validation laboratory,
17 December 2026). Helpers do that work; the workflow process keeps everything that must stay in one place and
in order: leases, checkpoints and database writes.

A Celery task may not start ``multiprocessing`` children, and a forked child would inherit database
connections, so each helper is a fresh interpreter that receives pickled calls on a pipe. A helper lost to the
operating system (for example out of memory) is replaced and its call repeated once.
"""
from __future__ import annotations

import contextlib
import importlib
import os
import pickle
import signal
import struct
import subprocess
import sys
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
_LENGTH = struct.Struct("<Q")


class HelperLost(RuntimeError):
    """The helper process ended without answering."""


def _send(stream, value: Any) -> None:
    data = pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)
    stream.write(_LENGTH.pack(len(data)))
    stream.write(data)
    stream.flush()


def _receive(stream) -> Any:
    head = stream.read(_LENGTH.size)
    if len(head) < _LENGTH.size:
        raise EOFError
    size = _LENGTH.unpack(head)[0]
    data = stream.read(size)
    if len(data) < size:
        raise EOFError
    return pickle.loads(data)  # noqa: S301 - private pipe between this process and its own child


def _descendants(pid: int) -> list[int]:
    children: dict[int, list[int]] = {}
    for entry in Path("/proc").glob("[0-9]*/stat"):
        with contextlib.suppress(OSError, ValueError, IndexError):
            children.setdefault(int(entry.read_text().rsplit(")", 1)[1].split()[1]), []).append(int(entry.parent.name))
    found, todo = [], [pid]
    while todo:
        for child in children.get(todo.pop(), []):
            found.append(child)
            todo.append(child)
    return found


class _Helper:
    def __init__(self, shared: Any):
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(ROOT), os.environ.get("PYTHONPATH")]))}
        self.process = subprocess.Popen([sys.executable, "-m", "backend.app.infrastructure.helper_pool"],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, cwd=str(ROOT))
        _send(self.process.stdin, shared)

    def call(self, function: str, args: tuple) -> Any:
        try:
            _send(self.process.stdin, (function, args))
            ok, value = _receive(self.process.stdout)
        except (EOFError, OSError) as exc:
            code = self.process.poll()
            self.stop()
            raise HelperLost(f"A helper process ended unexpectedly (exit {code})") from exc
        if not ok:
            raise value
        return value

    def stop(self) -> None:
        for pid in [*reversed(_descendants(self.process.pid)), self.process.pid]:
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGKILL)
        for stream in (self.process.stdin, self.process.stdout):
            with contextlib.suppress(OSError):
                stream.close()
        self.process.wait()


class HelperPool:
    """``submit("package.module:function", *args)`` calls ``function(shared, *args)`` in a helper."""

    def __init__(self, size: int, shared: Any = None):
        self._shared = shared
        self._local = threading.local()
        self._helpers: list[_Helper] = []
        self._lock = threading.Lock()
        self._closed = False
        self._threads = ThreadPoolExecutor(max_workers=max(1, size), thread_name_prefix="siraloom-helper")

    def _helper(self) -> _Helper:
        helper = getattr(self._local, "helper", None)
        if helper is None or helper.process.poll() is not None:
            helper = _Helper(self._shared)
            with self._lock:
                if self._closed:
                    helper.stop()
                    raise HelperLost("The helper pool is closed")
                self._helpers.append(helper)
            self._local.helper = helper
        return helper

    def _run(self, function: str, args: tuple) -> Any:
        try:
            return self._helper().call(function, args)
        except HelperLost:
            if self._closed:
                raise
            return self._helper().call(function, args)

    def submit(self, function: str, *args: Any) -> Future:
        return self._threads.submit(self._run, function, args)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            helpers = list(self._helpers)
        self._threads.shutdown(wait=False, cancel_futures=True)
        for helper in helpers:
            helper.stop()
        # Python may close an abandoned pool from one of its own threads: a thread cannot wait for itself.
        self._threads.shutdown(wait=not threading.current_thread().name.startswith("siraloom-helper"))

    def __enter__(self) -> HelperPool:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def _serve() -> None:
    requests, answers = sys.stdin.buffer, os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # anything printed goes to the log, never into the answers
    try:
        shared = _receive(requests)
        while True:
            function, args = _receive(requests)
            try:
                module, name = function.split(":")
                answer = (True, getattr(importlib.import_module(module), name)(shared, *args))
            except Exception as exc:  # noqa: BLE001 - raised again in the workflow process
                try:
                    pickle.loads(pickle.dumps(exc))  # noqa: S301
                    answer = (False, exc)
                except Exception:  # noqa: BLE001 - an exception that cannot travel keeps its text
                    answer = (False, RuntimeError(f"{type(exc).__name__}: {exc}"))
            _send(answers, answer)
    except (EOFError, BrokenPipeError):
        return  # the workflow process is gone or finished


if __name__ == "__main__":
    _serve()
