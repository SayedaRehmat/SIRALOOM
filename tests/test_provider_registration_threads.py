"""Two requests right after a start must both see every built-in provider."""
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from backend.app.domain import provider_registry


def test_parallel_first_use_registers_once(monkeypatch):
    expected = len(provider_registry.register_builtin_providers().list())
    before = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        for _ in range(30):
            monkeypatch.setattr(provider_registry, "registry", provider_registry.ProviderRegistry())
            gate = threading.Barrier(8)

            def first_use(_):
                gate.wait()
                return len(provider_registry.register_builtin_providers().list())

            with ThreadPoolExecutor(8) as pool:
                assert set(pool.map(first_use, range(8))) == {expected}
    finally:
        sys.setswitchinterval(before)
