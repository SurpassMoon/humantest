import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
import yaml

from humantest.cli import main
from test_humantest import ROOT, demo_url, run_case


def test_generation_requires_configuration(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("HUMANTEST_API_KEY", raising=False)
    output = tmp_path / "case.yaml"
    assert main(["gen", "Log in", "-o", str(output)]) == 2
    assert "HUMANTEST_API_KEY" in capsys.readouterr().err
    assert not output.exists()


@pytest.fixture
def model_endpoint():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/v1/chat/completions"
            assert self.headers["Authorization"] == "Bearer local-test"
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert request["model"] == "fixture-model"
            payload = json.loads(request["messages"][-1]["content"])
            if "request" in payload:
                content = """name: Generated login
steps:
  - use: login
    with: {user: '${QA_USER}', password: '${QA_PASS}'}
"""
            else:
                assert payload["target"]["name"] == "Previous login button"
                assert "demo123" not in payload["snapshot"]
                content = json.dumps({"role": "button", "name": "登录"}, ensure_ascii=False)
            data = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        thread = Thread(target=httpd.serve_forever)
        thread.start()
        try:
            yield {
                "HUMANTEST_API_KEY": "local-test",
                "HUMANTEST_MODEL": "fixture-model",
                "HUMANTEST_BASE_URL": f"http://127.0.0.1:{httpd.server_port}/v1",
            }
        finally:
            httpd.shutdown()
            thread.join()


def test_generate_case(tmp_path, monkeypatch, model_endpoint):
    for name, value in model_endpoint.items():
        monkeypatch.setenv(name, value)
    output = tmp_path / "generated.yaml"
    assert main(["gen", "Log in", "-o", str(output)]) == 0
    assert yaml.safe_load(output.read_text(encoding="utf-8"))["steps"][0]["use"] == "login"


def test_repair_before_click(tmp_path, monkeypatch, model_endpoint, demo_url):
    actions = tmp_path / "actions"
    actions.mkdir()
    action = yaml.safe_load((ROOT / "actions/login.yaml").read_text(encoding="utf-8"))
    action["steps"][3]["target"]["name"] = "Previous login button"
    (actions / "login.yaml").write_text(yaml.safe_dump(action), encoding="utf-8")
    result, report = run_case("login", demo_url, tmp_path, monkeypatch, actions, env=model_endpoint)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Selector repair" in (report / "report.html").read_text(encoding="utf-8")
