"""Shared test setup: never touch the real state, cache or trace folders."""

import pytest


@pytest.fixture(autouse=True)
def private_dirs(tmp_path_factory, monkeypatch):
    root = tmp_path_factory.mktemp("xdg")
    monkeypatch.setenv("XDG_STATE_HOME", str(root / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(root / "cache"))
    monkeypatch.setenv("QA_HARNESS_CACHE_DIR", str(root / "cache" / "qa_harness" / "cache"))
    monkeypatch.delenv("QA_HARNESS_DOCS_PREWARM", raising=False)
    monkeypatch.delenv("QA_HARNESS_CACHE", raising=False)
