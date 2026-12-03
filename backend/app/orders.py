"""旅拍预约、审核派单与履约。"""

from .core import fail, media_path, save_upload


def page_query(ctx, params, query, args, sort):
    page, size = params["page"], params["page_size"]
    total = ctx.one(f"SELECT COUNT(*) AS n FROM ({query}) AS filtered", args)["n"]
    items = ctx.all(f"{query} ORDER BY {sort} LIMIT %s OFFSET %s", (*args, size, (page - 1) * size))
    return dict(items=items, total=total, page=page, page_size=size)


def list_photographers(ctx, params, body):
    query = """SELECT p.*, r.region_name AS base_region_name
               FROM v_public_photographers p JOIN regions r ON r.region_id=p.base_region_id"""
    args = ()
    if params.get("base_region_id") is not None:
        query += " WHERE base_region_id=%s"
        args = (params["base_region_id"],)
    return page_query(ctx, params, query, args, "rating_avg DESC,photographer_id")


ORDER_SELECT = """SELECT o.order_id,o.customer_id,o.spot_id,s.spot_name,o.shoot_start_time,o.shoot_end_time,
    o.budget,o.requirements,o.order_status,o.auditor_id,o.created_at,
    t.task_id,t.photographer_id,t.task_status,t.delivery_url,t.customer_rating,t.dispatched_at,t.completed_at
    FROM photo_orders o JOIN spots s ON s.spot_id=o.spot_id LEFT JOIN dispatch_tasks t ON t.order_id=o.order_id"""
TASK_FIELDS = (
    "task_id",
    "photographer_id",
    "task_status",
    "delivery_url",
    "customer_rating",
    "dispatched_at",
    "completed_at",
)


def nest_task(order):
    task = {key: order.pop(key) for key in TASK_FIELDS}
    order["task"] = dict(order_id=order["order_id"], **task) if task["task_id"] is not None else None
    return order


def create_booking(ctx, params, body):
    if body["shoot_end_time"] <= body["shoot_start_time"]:
        fail(40000, "拍摄结束时间必须晚于开始时间")
    if not ctx.one(
        "SELECT spot_id FROM spots WHERE spot_id=%s AND audit_status='APPROVED'", (body["spot_id"],)
    ):
        fail(40400)
    order_id = ctx.run(
        """INSERT INTO photo_orders(customer_id,spot_id,shoot_start_time,shoot_end_time,budget,requirements)
        VALUES (%s,%s,%s,%s,%s,%s)""",
        (
            ctx.user["user_id"],
            body["spot_id"],
            body["shoot_start_time"],
            body["shoot_end_time"],
            body["budget"],
            body.get("requirements"),
        ),
    ).lastrowid
    return nest_task(ctx.one(ORDER_SELECT + " WHERE o.order_id=%s", (order_id,)))


def bookings(ctx, params, *, own):
    clauses, args = [], []
    if own:
        clauses.append("o.customer_id=%s")
        args.append(ctx.user["user_id"])
    if params.get("order_status"):
        clauses.append("o.order_status=%s")
        args.append(params["order_status"])
    query = ORDER_SELECT + (" WHERE " + " AND ".join(clauses) if clauses else "")
    sort = (
        "o.created_at DESC,o.order_id DESC"
        if own
        else "CASE o.order_status WHEN 'PENDING_AUDIT' THEN 0 WHEN 'APPROVED_WAIT_DISPATCH' THEN 1 ELSE 2 END,o.created_at,o.order_id"
    )
    page = page_query(ctx, params, query, args, sort)
    page["items"] = [nest_task(row) for row in page["items"]]
    return page


def my_bookings(ctx, params, body):
    return bookings(ctx, params, own=True)


def review_bookings(ctx, params, body):
    return bookings(ctx, params, own=False)


def cancel_booking(ctx, params, body):
    oid = params["order_id"]
    order = ctx.one(
        "SELECT order_status,customer_id FROM photo_orders WHERE order_id=%s FOR UPDATE", (oid,)
    )
    if not order:
        fail(40400)
    if order["customer_id"] != ctx.user["user_id"]:
        fail(40300)
    if order["order_status"] not in ("PENDING_AUDIT", "APPROVED_WAIT_DISPATCH", "DISPATCHED"):
        fail(40003)
    ctx.run("UPDATE photo_orders SET order_status='CANCELLED' WHERE order_id=%s", (oid,))
    ctx.run("UPDATE dispatch_tasks SET task_status='CANCELLED' WHERE order_id=%s", (oid,))
    return dict(order_id=oid, order_status="CANCELLED")


def audit_booking(ctx, params, body):
    oid = params["order_id"]
    order = ctx.one("SELECT order_status FROM photo_orders WHERE order_id=%s FOR UPDATE", (oid,))
    if not order:
        fail(40400)
    if order["order_status"] != "PENDING_AUDIT":
        fail(40003)
    status = "APPROVED_WAIT_DISPATCH" if body["decision"] == "APPROVED" else "REJECTED"
    ctx.run("SET @app_review_reason=%s", (body.get("reason"),))
    try:
        ctx.run(
            "UPDATE photo_orders SET auditor_id=%s,order_status=%s WHERE order_id=%s",
            (ctx.user["user_id"], status, oid),
        )
    finally:
        ctx.run("SET @app_review_reason=NULL")
    return dict(order_id=oid, order_status=status)


def dispatch_candidates(ctx, params, body):
    oid = params["order_id"]
    order = ctx.one(
        """SELECT o.order_status,o.shoot_start_time,o.shoot_end_time,s.region_id
        FROM photo_orders o JOIN spots s ON s.spot_id=o.spot_id WHERE o.order_id=%s""",
        (oid,),
    )
    if not order:
        fail(40400)
    if order["order_status"] != "APPROVED_WAIT_DISPATCH":
        fail(40003)
    overlap = """t.task_status<>'CANCELLED'
                 AND booked.shoot_start_time < %s AND %s < booked.shoot_end_time"""
    window = (order["shoot_end_time"], order["shoot_start_time"])
    query = f"""SELECT * FROM (SELECT p.*, EXISTS (
        SELECT 1 FROM dispatch_tasks t JOIN photo_orders booked ON t.order_id=booked.order_id
        WHERE t.photographer_id=p.photographer_id AND {overlap}
    ) AS is_conflicted FROM v_public_photographers p WHERE p.base_region_id=(
        WITH RECURSIVE parents AS (
            SELECT region_id,parent_id,level FROM regions WHERE region_id=%s
            UNION ALL SELECT r.region_id,r.parent_id,r.level FROM regions r JOIN parents t ON r.region_id=t.parent_id
        ) SELECT region_id FROM parents WHERE level=3
    )) AS candidates"""
    if not params.get("include_conflicted"):
        query += " WHERE is_conflicted=0"
    page = page_query(
        ctx,
        params,
        query,
        (*window, order["region_id"]),
        "rating_avg DESC,photographer_id",
    )
    conflicts = {row["photographer_id"]: [] for row in page["items"] if row["is_conflicted"]}
    if conflicts:
        for booked in ctx.all(
            f"""SELECT t.photographer_id,booked.shoot_start_time,booked.shoot_end_time
                FROM dispatch_tasks t JOIN photo_orders booked USING(order_id)
                WHERE t.photographer_id IN %s AND {overlap}
                ORDER BY t.photographer_id,booked.shoot_start_time,booked.shoot_end_time""",
            (tuple(conflicts), *window),
        ):
            conflicts[booked.pop("photographer_id")].append(booked)
    for row in page["items"]:
        row["is_conflicted"] = bool(row["is_conflicted"])
        row["conflict_windows"] = conflicts.get(row["photographer_id"], [])
    return page


def dispatch_booking(ctx, params, body):
    oid = params["order_id"]
    cur = ctx.run(
        "CALL sp_dispatch_photo_order(%s,%s,%s,@task_id)",
        (oid, body["photographer_id"], ctx.user["user_id"]),
    )
    while cur.nextset():
        pass
    task = ctx.one("SELECT @task_id AS task_id")
    return dict(order_id=oid, order_status="DISPATCHED", task_id=task["task_id"], task_status="ASSIGNED")


def accept_and_rate_task(ctx, params, body):
    tid = params["task_id"]
    cur = ctx.run("CALL sp_complete_task_and_rate(%s,%s)", (tid, body["customer_rating"]))
    while cur.nextset():
        pass
    return ctx.one(
        """SELECT t.order_id,o.order_status,t.task_id,t.task_status,t.customer_rating,p.rating_avg
        FROM dispatch_tasks t JOIN photo_orders o ON o.order_id=t.order_id
        JOIN photographers p ON p.photographer_id=t.photographer_id WHERE t.task_id=%s""",
        (tid,),
    )


def my_shoot_tasks(ctx, params, body):
    args = [ctx.user["user_id"]]
    query = "SELECT * FROM v_photographer_my_tasks WHERE photographer_user_id=%s"
    if params.get("task_status"):
        query += " AND task_status=%s"
        args.append(params["task_status"])
    page = page_query(ctx, params, query, args, "shoot_start_time,task_id")
    for row in page["items"]:
        row.pop("photographer_user_id")
    return page


def own_task(ctx, tid, required_status):
    task = ctx.one(
        """SELECT task_id,task_status,order_id,order_status FROM v_photographer_my_tasks
        WHERE task_id=%s AND photographer_user_id=%s""",
        (tid, ctx.user["user_id"]),
    )
    if not task:
        if ctx.one("SELECT task_id FROM dispatch_tasks WHERE task_id=%s", (tid,)):
            fail(40300)
        fail(40400)
    if task["task_status"] != required_status or task["order_status"] != "DISPATCHED":
        fail(40003)
    return task


def start_shoot_task(ctx, params, body):
    tid = params["task_id"]
    task = own_task(ctx, tid, "ASSIGNED")
    if not ctx.run(
        "UPDATE dispatch_tasks SET task_status='SHOOTING' WHERE task_id=%s AND task_status='ASSIGNED'",
        (tid,),
    ).rowcount:
        fail(40003)
    task["task_status"] = "SHOOTING"
    return task


def deliver_shoot_task(ctx, params, body):
    tid = params["task_id"]
    own_task(ctx, tid, "SHOOTING")
    if "file" in body:
        url = save_upload(ctx, body["file"])
    else:
        url = body["delivery_url"]
        media_path(url)
    if not ctx.run(
        """UPDATE dispatch_tasks SET task_status='DELIVERED',delivery_url=%s
                   WHERE task_id=%s AND task_status='SHOOTING'""",
        (url, tid),
    ).rowcount:
        fail(40003)
    return dict(task_id=tid, task_status="DELIVERED", delivery_url=url)


HANDLERS = {
    f.__name__: f
    for f in (
        list_photographers,
        create_booking,
        my_bookings,
        cancel_booking,
        accept_and_rate_task,
        my_shoot_tasks,
        start_shoot_task,
        deliver_shoot_task,
        review_bookings,
        audit_booking,
        dispatch_candidates,
        dispatch_booking,
    )
}
