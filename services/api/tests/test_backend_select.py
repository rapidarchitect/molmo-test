import os

from app.molmo import FakeMolmoClient
from app.worker import build_default_client


def test_fake_env_selects_fake_client(monkeypatch):
    monkeypatch.setenv("MOLMO_FAKE", "1")
    client = build_default_client()
    assert isinstance(client, FakeMolmoClient)


def test_backend_fake(monkeypatch):
    monkeypatch.delenv("MOLMO_FAKE", raising=False)
    monkeypatch.setenv("MOLMO_BACKEND", "fake")
    client = build_default_client()
    assert isinstance(client, FakeMolmoClient)
