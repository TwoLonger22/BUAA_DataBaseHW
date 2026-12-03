"""验证 FastAPI 成功响应的契约与操作覆盖。"""

import pytest
from fastapi.testclient import TestClient
from openapi_schema_validator import OAS30Validator
from starlette.routing import Match

COVERAGE = pytest.StashKey()


@pytest.fixture(scope="session")
def client(db, pytestconfig):
    from backend.app.main import SPEC, app, expanded

    expected = {op["operationId"] for methods in SPEC["paths"].values() for op in methods.values()}
    covered = set()
    pytestconfig.stash[COVERAGE] = expected, covered

    def validate_success(response):
        req = response.request
        if not response.is_success or req.method == "OPTIONS" or not req.url.path.startswith("/api/v1/"):
            return
        scope = {"type": "http", "path": req.url.path, "method": req.method}
        route = next(route for route in app.routes if route.matches(scope)[0] == Match.FULL)
        operation = SPEC["paths"][route.path][req.method.lower()]
        contract = operation["responses"][str(response.status_code)]
        mime = response.headers["Content-Type"].split(";")[0]
        schema = expanded(contract["content"][mime]["schema"])
        response.read()
        if mime == "application/json":
            OAS30Validator(schema, format_checker=OAS30Validator.FORMAT_CHECKER).validate(response.json())
        else:
            assert schema["format"] == "binary" and response.content
            assert response.headers["Content-Disposition"].startswith("attachment")
        covered.add(operation["operationId"])

    with TestClient(app) as api:
        api.event_hooks["response"].append(validate_success)
        yield api


def pytest_terminal_summary(terminalreporter, config):
    if COVERAGE in config.stash:
        expected, covered = config.stash[COVERAGE]
        terminalreporter.write_line(f"MySQL API 2xx 契约覆盖 {len(covered)}/{len(expected)}")
        missing = expected - covered
        if missing:
            terminalreporter.write_line("本次未覆盖：" + ", ".join(sorted(missing)))


@pytest.fixture(scope="session")
def headers(client):
    tokens = {}
    for role in ("tourist", "photographer", "admin", "auditor"):
        response = client.post(
            "/api/v1/auth/login", json={"username": "demo_" + role, "password": "DemoSeichi2026!"}
        )
        assert response.status_code == 200, response.text
        tokens[role] = {"Authorization": "Bearer " + response.json()["data"]["access_token"]}
    return tokens
