"""按业务时钟筛选审计事件，保留变更前后的 JSON 快照。"""

import json
from datetime import time

from .core import fail
from .orders import page_query

ACTIONS = ("LOGIN", "QUERY", "INSERT", "UPDATE", "DELETE", "EXPORT")
ANOMALY = "HOUR(created_at) BETWEEN 2 AND 4 AND action_type IN ('UPDATE', 'DELETE')"


def audit_role_directory(ctx, params, body):
    return ctx.all("SELECT role_id,role_name,permissions_desc FROM roles ORDER BY role_id")


def time_filter(params, column="created_at"):
    start, end = params.get("start_time"), params.get("end_time")
    if start and end and end <= start:
        fail(40000, "结束时间必须晚于开始时间")
    clauses, args = [], []
    for value, operator in ((start, ">="), (end, "<")):
        if value is not None:
            clauses.append(f"{column} {operator} %s")
            args.append(value.date() if column == "log_date" else value)
    return clauses, args


def where(clauses):
    return " WHERE " + " AND ".join(clauses) if clauses else ""


def snapshots(records):
    for event in records:
        for key in ("old_data_json", "new_data_json"):
            if event[key] is not None:
                event[key] = json.loads(event[key])
    return records


def audit_log_search(ctx, params, body):
    clauses, args = time_filter(params)
    for field in ("user_id", "action_type", "target_table"):
        if params.get(field) is not None:
            clauses.append(f"{field}=%s")
            args.append(params[field])
    if params.get("only_anomaly"):
        clauses.append(ANOMALY)
    page = page_query(
        ctx, params, "SELECT * FROM audit_logs" + where(clauses), args, "created_at DESC,log_id DESC"
    )
    snapshots(page["items"])
    return page


def audit_log_statistics(ctx, params, body):
    clauses, args = time_filter(params)
    full_days = all(value.time() == time.min for value in args)
    if full_days:
        day_filter, days = time_filter(params, "log_date")
        grouped = ctx.all(
            "SELECT action_type,SUM(event_count) AS n FROM v_security_audit_summary"
            + where(day_filter)
            + " GROUP BY action_type",
            days,
        )
    else:
        grouped = ctx.all(
            "SELECT action_type,COUNT(*) AS n FROM audit_logs" + where(clauses) + " GROUP BY action_type",
            args,
        )
    action_counts = {row["action_type"]: int(row["n"]) for row in grouped}
    hourly = ctx.all(
        "SELECT HOUR(created_at) AS hour,COUNT(*) AS n FROM audit_logs"
        + where(clauses)
        + " GROUP BY HOUR(created_at)",
        args,
    )
    hour_counts = {row["hour"]: row["n"] for row in hourly}
    top = ctx.all(
        "SELECT user_id,COUNT(*) AS log_count FROM audit_logs"
        + where([*clauses, "user_id IS NOT NULL"])
        + " GROUP BY user_id ORDER BY log_count DESC,user_id LIMIT 10",
        args,
    )
    filtered = " FROM audit_logs" + where([*clauses, ANOMALY])
    total = ctx.one("SELECT COUNT(*) AS n" + filtered, args)["n"]
    recent = ctx.all("SELECT *" + filtered + " ORDER BY created_at DESC,log_id DESC LIMIT 20", args)
    return {
        "action_distribution": [
            {"action_type": action, "log_count": action_counts.get(action, 0)} for action in ACTIONS
        ],
        "hourly_activity": [{"hour": hour, "log_count": hour_counts.get(hour, 0)} for hour in range(24)],
        "top_users": top,
        "anomaly_count": total,
        "recent_anomalies": snapshots(recent),
    }


HANDLERS = {f.__name__: f for f in (audit_role_directory, audit_log_search, audit_log_statistics)}
