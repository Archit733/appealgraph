import importlib.util
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[1]
SRC = ROOT / "src" / "appealgraph"


def load(name):
    path = SRC / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"appealgraph_test_{name}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


s = load("service")
a = load("assistant")
search = load("search")


def test_loopback_host_is_allowed(monkeypatch):
    monkeypatch.delenv("APPEALGRAPH_IN_CONTAINER", raising=False)
    s.check_host("127.0.0.1")


def test_wildcard_host_is_refused_outside_container(monkeypatch):
    monkeypatch.delenv("APPEALGRAPH_IN_CONTAINER", raising=False)
    with pytest.raises(ValueError, match="local"):
        s.check_host("0.0.0.0")


def test_wildcard_host_is_allowed_inside_container(monkeypatch):
    monkeypatch.setenv("APPEALGRAPH_IN_CONTAINER", "1")
    s.check_host("0.0.0.0")


def test_host_docker_internal_is_refused_outside_container(monkeypatch):
    monkeypatch.delenv("APPEALGRAPH_IN_CONTAINER", raising=False)
    with pytest.raises(ValueError):
        a.ollama_llm(
            "qwen3.5:9b",
            "http://host.docker.internal:11434",
        )


def test_host_docker_internal_is_allowed_inside_container(monkeypatch):
    monkeypatch.setenv("APPEALGRAPH_IN_CONTAINER", "1")
    a.ollama_llm(
        "qwen3.5:9b",
        "http://host.docker.internal:11434",
    )


def test_other_remote_address_is_refused_inside_container(monkeypatch):
    monkeypatch.setenv("APPEALGRAPH_IN_CONTAINER", "1")
    with pytest.raises(ValueError):
        a.ollama_llm(
            "qwen3.5:9b",
            "http://example.com:11434",
        )


def test_compose_exposes_only_loopback_and_mounts_data_read_only():
    compose_path = ROOT / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text())
    service = compose["services"]["assistant"]

    ports = service["ports"]
    assert ports, "assistant service must declare a host port mapping"
    assert all(str(port).startswith("127.0.0.1:") for port in ports)

    volumes = service["volumes"]
    assert any(str(volume).endswith(":ro") and str(volume).split(":")[0].endswith("data")
               for volume in volumes), "data volume must be mounted read-only (:ro)"
