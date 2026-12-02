"""完整复制已灌入的课程库。测试连接使用独立角色，结束时回收整个副本。"""

import os
import re
import shutil
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from openapi_schema_validator import OAS30Validator
from starlette.routing import Match

from backend import setup_db as setup


@pytest.fixture(scope="session")
def db(tmp_path_factory):
    original = os.environ.get("DB_NAME", "seichi_db")
    suffix = uuid4().hex[:10]
    target, roles = "seichi_test_" + suffix, "st_" + suffix
    keys = setup.credentials("su_" + suffix, {})
    schema = (setup.ROOT / "db/01_schema.sql").read_text()
    tables = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", schema)
    owner = setup.owner_connection()

    def counts(cur):
        stmt = " UNION ALL ".join(
            f"SELECT COUNT(*) AS n FROM {setup.identifier(original)}.{t}" for t in tables
        )
        cur.execute(stmt)
        return [r["n"] for r in cur.fetchall()]

    with owner, owner.cursor() as cur, pytest.MonkeyPatch.context() as env:
        before = counts(cur)
        media = tmp_path_factory.mktemp("phase3_media")
        cur.execute(
            "CREATE DATABASE "
            + setup.identifier(target)
            + " CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        try:
            setup.execute_script(cur, schema.replace("seichi_db", target))
            for table in tables:
                order = " ORDER BY level,region_id" if table == "regions" else ""
                cur.execute(
                    f"INSERT INTO {table} SELECT * FROM {setup.identifier(original)}.{table}{order}"
                )
            setup.install(cur, target, roles)
            setup.grant_accounts(cur, keys, roles)
            for k, v in dict(keys, DB_NAME=target).items():
                env.setenv(k, v)
            shutil.copytree(setup.ROOT / "media", media, dirs_exist_ok=True)
            from backend.app import core

            env.setattr(core, "MEDIA", media)
            yield owner
        finally:
            from backend.app.core import close_pools

            close_pools()
            shutil.rmtree(media)
            cur.execute("DROP DATABASE " + setup.identifier(target))
            for role in setup.ROLES:
                cur.execute("DROP USER IF EXISTS %s@'localhost'", (keys["DB_" + role.upper() + "_USER"],))
                cur.execute("DROP ROLE IF EXISTS %s", (roles + "_" + role,))
            assert before == counts(cur), "原库各表行数发生变化"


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
