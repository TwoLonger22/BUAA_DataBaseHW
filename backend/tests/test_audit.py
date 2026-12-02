"""审计员权限、精确时间段与整日报表口径。"""

import pytest


@pytest.mark.parametrize("role", ["tourist", "photographer"])
def test_audit_rbac(client, headers, role):
    for url in ("security/logs", "security/stats", "security/roles", "admin/audit-queue"):
        response = client.get("/api/v1/" + url, headers=headers[role])
        assert response.status_code == 403 and response.json()["code"] == 40300


def test_audit_time_window(client, headers, db):
    with db.cursor() as cur:
        cur.execute("SELECT user_id FROM users WHERE username='demo_admin'")
        user_id = cur.fetchone()["user_id"]
        cur.executemany(
            """INSERT INTO audit_logs(user_id,action_type,target_table,old_data_json,new_data_json,created_at)
           VALUES (%s,%s,'audit_demo',JSON_OBJECT('budget',100),JSON_OBJECT('budget',200),%s)""",
            [
                (user_id, action, "2095-04-06 " + stamp)
                for action, stamp in [
                    ("UPDATE", "01:59:59"),
                    ("UPDATE", "02:00:00"),
                    ("DELETE", "04:59:59"),
                    ("UPDATE", "05:00:00"),
                    ("QUERY", "02:55:00"),
                ]
            ],
        )

    def fetch(path, **params):
        response = client.get("/api/v1/security/" + path, headers=headers["auditor"], params=params)
        assert response.status_code == 200, response.text
        return response.json()["data"]

    assert len(fetch("roles")) == 4
    window = {"start_time": "2095-04-06T00:00:00+08:00", "end_time": "2095-04-07T00:00:00+08:00"}
    logs = fetch("logs", **window, user_id=user_id, target_table="audit_demo", only_anomaly="true")
    assert logs["total"] == 2
    assert [event["action_type"] for event in logs["items"]] == ["DELETE", "UPDATE"]
    assert logs["items"][0]["old_data_json"] == {"budget": 100}
    assert logs["items"][0]["new_data_json"] == {"budget": 200}
    stats = fetch("stats", **window)
    assert stats["anomaly_count"] == 2
    assert [event["log_id"] for event in stats["recent_anomalies"]] == [
        event["log_id"] for event in logs["items"]
    ]
    assert stats["top_users"] == [{"user_id": user_id, "log_count": 5}]
    assert len(stats["hourly_activity"]) == 24 and stats["hourly_activity"][2]["log_count"] == 2
    assert [row["log_count"] for row in stats["action_distribution"]] == [0, 1, 0, 3, 1, 0]
    window.update(start_time="2095-04-06T02:00:00+08:00", end_time="2095-04-06T04:59:59+08:00")
    bounded = fetch("stats", **window)
    assert (
        bounded["anomaly_count"] == 1 and sum(r["log_count"] for r in bounded["action_distribution"]) == 2
    )
