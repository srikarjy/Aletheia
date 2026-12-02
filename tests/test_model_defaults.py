"""Default model and pricing table after the claude-sonnet-4-5 retirement (2026-11-30)."""

import importlib

import pytest

from app import llm

CURRENT_MODELS = ("claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5")
AGENT_MODULES = (
    "app.agents.advocate",
    "app.agents.skeptic",
    "app.agents.synthesizer",
    "app.agents.single_call",
)


def test_runtime_default_is_sonnet_5_5(monkeypatch):
    monkeypatch.delenv("ALETHEIA_MODEL", raising=False)
    assert llm.get_runtime_config()["model"] == "claude-sonnet-5-5"
    assert llm.provenance_payload({})["_runtime"]["model"] == "claude-sonnet-5-5"


@pytest.mark.parametrize("module_name", AGENT_MODULES)
def test_agent_module_default_model(module_name, monkeypatch):
    monkeypatch.delenv("ALETHEIA_MODEL", raising=False)
    module = importlib.reload(importlib.import_module(module_name))
    assert module.MODEL == "claude-sonnet-5-5"


@pytest.mark.parametrize("model", CURRENT_MODELS)
def test_current_models_are_priced(model):
    rates = llm.PRICING_PER_MILLION_TOKENS[model]
    assert rates["input"] > 0 and rates["output"] > rates["input"]


def test_historical_sonnet_4_5_rate_is_kept():
    # Retired model, kept so the August n=10 eval cost stays reproducible.
    assert llm.PRICING_PER_MILLION_TOKENS["claude-sonnet-4-5"] == {"input": 3.00, "output": 15.00}
