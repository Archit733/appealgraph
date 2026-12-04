"""Human tests for local-LLM safety and label parsing."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("label_with_local_llm", Path(__file__).parents[1] / "scripts" / "label_with_local_llm.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


def test_check_local_allows_loopback_host_and_local_model():
    assert p.check_local("qwen3.5:9b", "http://127.0.0.1:11434") is None
    assert p.check_local("qwen3.5:9b", "http://localhost:11434") is None


def test_check_local_rejects_cloud_model():
    import pytest
    with pytest.raises(ValueError):
        p.check_local("some-cloud-model", "http://127.0.0.1:11434")


def test_check_local_rejects_nonlocal_host():
    import pytest
    with pytest.raises(ValueError):
        p.check_local("qwen3.5:9b", "https://example.com")


def test_reason_prompt_uses_only_pre_decision_text():
    row = {
        "pre_decision_text": "The insurer rejected the claim as pre-existing disease.",
        "post_decision_text": "SECRET RULING: the complaint is allowed.",
    }
    prompts = p.prompts(row)
    assert "pre-existing disease" in prompts["reason"]
    assert "SECRET RULING" not in prompts["reason"]
    assert "SECRET RULING" in prompts["outcome"]


def test_parse_label_accepts_allowed_label_case_insensitively():
    assert p.parse_label('{"label": "allowed"}', p.OUTCOMES) == "ALLOWED"


def test_parse_label_returns_unclear_for_invalid_or_unlisted_reply():
    assert p.parse_label("not JSON", p.OUTCOMES) == "UNCLEAR"
    assert p.parse_label('{"label": "MAYBE"}', p.OUTCOMES) == "UNCLEAR"
    assert p.parse_label('{"wrong_key": "ALLOWED"}', p.OUTCOMES) == "UNCLEAR"
