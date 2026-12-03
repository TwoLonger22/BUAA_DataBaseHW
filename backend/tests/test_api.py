from io import BytesIO
from zipfile import ZipFile

from docx import Document
from openapi_schema_validator import OAS30Validator
from pypdf import PdfReader

API = "/api/v1"


def validated(response, schema_name):
    from backend.app.main import SPEC, expanded

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    schema = expanded(SPEC["components"]["schemas"][schema_name])
    OAS30Validator(schema, format_checker=OAS30Validator.FORMAT_CHECKER).validate(data)
    return data


def test_contract_and_static(client):
    from backend.app.main import SPEC, app

    actual = {
        (method, r.path)
        for r in app.routes
        if r.path.startswith(API)
        for method in getattr(r, "methods", set())
    }
    expected = {(method.upper(), path) for path, item in SPEC["paths"].items() for method in item}
    assert len(actual) == 53 and actual == expected
    assert client.get("/openapi.json").json() == SPEC
    assert client.get("/docs").status_code == 200
    img = client.get("/media/covers/bgm-1608.jpg")
    assert img.status_code == 200 and img.content[:2] == bytes.fromhex("ffd8")
    preflight = client.options(
        API + "/orders",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
    )
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_login_registration_roles(client, headers, db):
    accounts = client.get(API + "/auth/demo-accounts").json()["data"]
    assert {a["role_name"] for a in accounts} == set(headers)
    for role, header in headers.items():
        account = validated(client.get(API + "/auth/me", headers=header), "SessionAccount")
        assert account["username"] == "demo_" + role and account["role_name"] == role
    for path in ("/admin/orders", "/security/logs"):
        for role in ("tourist", "photographer"):
            r = client.get(API + path, headers=headers[role])
            assert (r.status_code, r.json()["code"]) == (403, 40300)
    assert client.get(API + "/auth/me").json()["code"] == 40100
    assert client.get(API + "/auth/me", headers={"Authorization": "Bearer invalid"}).json()["code"] == 40100
    assert (
        client.get(API + "/auth/demo-accounts", headers={"Authorization": "Bearer invalid"}).status_code
        == 200
    )
    public = client.get(API + "/photographers").json()["data"]["items"]
    assert public and all(row["base_region_name"] for row in public)
    assert all(not ({"id_card_no", "phone", "real_name", "email"} & set(row)) for row in public)
    form = {
        "role_name": "tourist",
        "username": "phase3_test_guest",
        "nickname": "集成测试",
        "password": "test-studio-123",
    }
    assert client.post(API + "/auth/register", json=form).status_code == 201
    assert client.post(API + "/auth/register", json=form).json()["code"] == 40900
    auth = {"username": form["username"], "password": form["password"]}
    assert client.post(API + "/auth/login", json=auth).status_code == 200
    assert client.post(API + "/auth/login", json={**auth, "password": "wrong"}).json()["code"] == 40100
    with db.cursor() as cur:
        cur.execute("SELECT region_id FROM regions WHERE level=3 LIMIT 1")
        city = cur.fetchone()["region_id"]
    application = {
        **form,
        "role_name": "photographer",
        "username": "phase3_applicant",
        "real_name": "测试申请人",
        "id_card_no": "DEMO-TEST-123",
        "base_region_id": city,
        "base_price": 300,
    }
    account = client.post(API + "/auth/register", json=application).json()["data"]
    assert account["audit_status"] == "PENDING"
    credentials = {"username": application["username"], "password": application["password"]}
    assert client.post(API + "/auth/login", json=credentials).json()["code"] == 40300
    with db.cursor() as cur:
        cur.execute("SELECT photographer_id FROM photographers WHERE user_id=%s", (account["user_id"],))
        pid = cur.fetchone()["photographer_id"]
    assert (
        client.post(
            f"{API}/admin/audit/photographers/{pid}",
            headers=headers["admin"],
            json={"decision": "APPROVED"},
        ).status_code
        == 200
    )
    assert client.post(API + "/auth/login", json=credentials).status_code == 200


def test_stats_drilldown_and_associations(client, headers):
    h = headers["auditor"]
    response = client.get(API + "/analytics/overview", headers=h)
    result = validated(response, "AnalyticsOverview")
    assert "DISPATCHED" in response.headers["X-Revenue-Basis"]
    assert sum(row["order_count"] for row in result["price_distribution"]) == result["order_count"]
    root = validated(client.get(API + "/analytics/drilldown", headers=h), "AnalyticsDrilldown")
    assert not root["breadcrumb"]
    assert sum(r["total_revenue"] for r in root["items"]) == result["total_revenue"]
    assert {r["region_name"] for r in root["items"]} == {"中华人民共和国", "日本"}
    for country in root["items"]:
        node = country
        for depth in range(1, 5):
            part = validated(
                client.get(
                    API + "/analytics/drilldown", headers=h, params={"parent_region_id": node["region_id"]}
                ),
                "AnalyticsDrilldown",
            )
            assert part["breadcrumb"][-1]["region_id"] == node["region_id"]
            assert len(part["breadcrumb"]) == depth
            assert sum(i["spot_count"] for i in part["items"]) == node["spot_count"]
            child = next((i for i in part["items"] if i["kind"] == "region" and i["spot_count"] > 0), None)
            if not child:
                break
            node = child
    graph = validated(client.get(API + "/analytics/associations", headers=h), "AnalyticsAssociations")
    ids = {v["id"] for v in graph["nodes"]}
    assert graph["ranking"] and graph["links"]
    assert all(e["source"] in ids and e["target"] in ids for e in graph["links"])
    assert (
        abs(
            sum(e["value"] for e in graph["links"] if e["source"].startswith("studio:"))
            - result["total_revenue"]
        )
        < 1
    )

    visits = validated(client.get(API + "/analytics/associations", headers=h,
                                 params={"metric": "checkins"}), "AnalyticsAssociations")
    total_visits = sum(r["checkin_count"] for r in root["items"])
    assert total_visits > 0
    for kind in ("studio:", "work:"):
        assert sum(edge["value"] for edge in visits["links"] if edge["source"].startswith(kind)) == total_visits
    counts = [r["checkin_count"] for r in visits["ranking"]]
    assert counts == sorted(counts, reverse=True)


def test_reports(client, headers):
    for fmt in ("pdf", "docx"):
        r = client.get(API + "/analytics/export", headers=headers["auditor"], params={"format": fmt})
        assert r.status_code == 200 and "attachment;" in r.headers["content-disposition"]
        stream = BytesIO(r.content)
        if fmt == "pdf":
            assert r.content.startswith(b"%PDF")
            pdf = PdfReader(stream)
            assert any(page.images for page in pdf.pages)
            text = "".join(page.extract_text() for page in pdf.pages)
        else:
            assert r.content.startswith(b"PK")
            with ZipFile(stream) as archive:
                assert any(n.startswith("word/media/") for n in archive.namelist())
            stream.seek(0)
            doc = Document(stream)
            assert doc.tables
            text = "".join(p.text for p in doc.paragraphs)
        assert "旅拍订单统计分析报告" in text
        assert "预算" in text
