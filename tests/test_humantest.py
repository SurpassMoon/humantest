import os
import subprocess
import sys
from pathlib import Path
from threading import Thread
from zipfile import is_zipfile

import pytest
import yaml

from humantest.demo import server
from humantest.spec import Case, SpecError, bind, load_actions, load_case

ROOT = Path(__file__).resolve().parents[1]


def test_case_parse_and_output_binding(tmp_path):
    path = tmp_path / "case.yaml"
    path.write_text("steps:\n  - use: add_to_cart\n    with: {product: '${outputs.search.product}'}\n", encoding="utf-8")
    actions = load_actions(ROOT / "actions")
    case = load_case(path, actions)
    assert isinstance(case, Case)
    assert bind(actions["add_to_cart"], case.steps[0]["with"],
                {"search": {"product": "keyboard"}}) == {"product": "keyboard"}


def test_secret_binding_requires_environment(monkeypatch):
    action = load_actions(ROOT / "actions")["login"]
    monkeypatch.setenv("QA_USER", "demo")
    monkeypatch.delenv("QA_PASS", raising=False)
    with pytest.raises(SpecError, match="QA_PASS"):
        bind(action, {"user": "${QA_USER}", "password": "${QA_PASS}"}, {})
    with pytest.raises(SpecError, match="environment reference"):
        bind(action, {"user": "${QA_USER}", "password": "literal"}, {})


@pytest.fixture(scope="module")
def demo_url():
    with server(0) as httpd:
        thread = Thread(target=httpd.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{httpd.server_port}"
        finally:
            httpd.shutdown()
            thread.join()


def run_case(name, demo_url, tmp_path, monkeypatch, actions=ROOT / "actions", *, env=None, strategy="--fast"):
    monkeypatch.setenv("QA_USER", "demo")
    monkeypatch.setenv("QA_PASS", "demo123")
    monkeypatch.delenv("HUMANTEST_API_KEY", raising=False)
    result = subprocess.run(
        [sys.executable, "-m", "humantest", "run", str(ROOT / "cases" / f"{name}.yaml"),
         "--url", demo_url, strategy, "--actions-dir", str(actions),
         "--reports-dir", str(tmp_path / "reports"), "--timeout-ms", "900"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8", **(env or {})},
        timeout=30,
    )
    reports = list((tmp_path / "reports").glob("*/report.html"))
    assert len(reports) == 1, result.stdout + result.stderr
    return result, reports[0].parent


@pytest.mark.parametrize("name", ["login", "search-and-cart", "checkout"])
def test_demo_cases(name, demo_url, tmp_path, monkeypatch):
    result, report = run_case(name, demo_url, tmp_path, monkeypatch)
    assert result.returncode == 0, result.stdout + result.stderr
    assert is_zipfile(report / "trace.zip")
    assert list(report.glob("*.png"))
    assert "PASS" in (report / "report.html").read_text(encoding="utf-8")


@pytest.mark.parametrize(("section", "message"), [("steps", "login step 2"),
                                                    ("success", "login success 1")])
def test_failed_locator_has_evidence(section, message, demo_url, tmp_path, monkeypatch):
    actions = tmp_path / "actions"
    actions.mkdir()
    action = yaml.safe_load((ROOT / "actions/login.yaml").read_text(encoding="utf-8"))
    if section == "steps":
        action["steps"][1]["target"] = {"label": "Missing control"}
    else:
        action["success"][0]["target"]["name"] = "Missing control"
    (actions / "login.yaml").write_text(yaml.safe_dump(action), encoding="utf-8")
    result, report = run_case("login", demo_url, tmp_path, monkeypatch, actions)
    assert result.returncode == 1
    assert message in result.stdout
    assert "Missing control" in result.stdout
    assert list(report.glob("*.png"))
    assert is_zipfile(report / "trace.zip")
    assert "FAIL" in (report / "report.html").read_text(encoding="utf-8")


def test_human_checkout(demo_url, tmp_path, monkeypatch):
    result, _ = run_case("checkout", demo_url, tmp_path, monkeypatch, strategy="--human")
    assert result.returncode == 0, result.stdout + result.stderr
