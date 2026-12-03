"""生成巡礼、预约、派工与审计样本。每张业务表的模拟记录使用固定编号区间。"""

import json
import math
import random
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from time import perf_counter

from faker import Faker

from common import ROOT, connect, demo_hash

FIRST = 10_000_000
BATCH = 3000
SEED = 20261202
ONE_DAY = timedelta(days=1)


def insert_rows(db, table, columns, rows):
    """只在本脚本拥有的主键上续写；保留答辩期间新增的记录。"""
    fields = columns.split()
    marks = ",".join(["%s"] * len(fields))
    names = ",".join(f"`{field}`" for field in fields)
    sql = f"INSERT INTO `{table}` ({names}) VALUES ({marks})"
    batch = []
    with db.cursor() as cur:
        for row in rows:
            batch.append(row)
            if len(batch) == BATCH:
                cur.executemany(sql, batch)
                db.commit()
                batch.clear()
        if batch:
            cur.executemany(sql, batch)
            db.commit()


def remaining_rows(db, table, pk, rows, owner_sql):
    """编号相交时先判断记录归属，避免把已有业务数据误认为样本。"""
    if not rows:
        return []
    low, high = min(r[0] for r in rows), max(r[0] for r in rows)
    with db.cursor() as cur:
        cur.execute(f"SELECT {pk}, ({owner_sql}) FROM {table} WHERE {pk} BETWEEN {low} AND {high}")
        occupied = set()
        for row_id, ours in cur:
            if not ours:
                raise RuntimeError(f"{table} 的模拟编号 {row_id} 已被其他业务记录占用")
            occupied.add(row_id)
    return [r for r in rows if r[0] not in occupied]


def write_owned(db, table, pk, columns, rows, owner):
    insert_rows(db, table, columns, remaining_rows(db, table, pk, rows, owner))


def fetch(db, query):
    with db.cursor() as cur:
        cur.execute(query)
        return cur.fetchall()


def load_sites(db):
    regions = {
        rid: (parent, level, name)
        for rid, parent, level, name in fetch(
            db, "SELECT region_id,parent_id,`level`,region_name FROM regions"
        )
    }
    sites = {}
    city_spots = defaultdict(list)
    frames_by_spot = defaultdict(list)
    frames_by_work = defaultdict(list)
    featured = []
    rows = fetch(
        db,
        """
        SELECT s.spot_id,s.region_id,s.spot_name,s.cover_img_url,w.ws_id,w.work_id,w.is_featured
        FROM spots s JOIN work_spots w ON w.spot_id=s.spot_id
        WHERE s.audit_status='APPROVED' ORDER BY s.spot_id,w.ws_id""",
    )
    for spot, region, name, image, frame, work, flag in rows:
        if spot not in sites:
            while regions[region][1] > 3:
                region = regions[region][0]
            city = region if regions[region][1] == 3 else None
            photo = None
            if (image and image.startswith("/media/real_photos/") and "placeholder" not in image
                    and not Path(image).name.startswith(("cn-satellite-", "gsi-air-"))):
                if (Path(ROOT) / image.lstrip("/")).is_file():
                    photo = image
            sites[spot] = (city, name, photo)
            if city is not None:
                city_spots[city].append(spot)
        frames_by_work[work].append((spot, frame))
        frames_by_spot[spot].append((work, frame))
        if flag:
            featured.append((spot, frame))
    if not any(len(v) >= 5 for v in city_spots.values()):
        raise ValueError("同城路线需要至少五个已审核、有关联场景的独立地标，请先导入国内样本")
    return regions, sites, city_spots, frames_by_work, frames_by_spot, featured


def accounts(db, rng, ref, people, roles, cities):
    fake = Faker("zh_CN")
    fake.seed_instance(SEED)
    registered = datetime.combine(ref - timedelta(days=380), time(9))
    tourists = [people["demo_tourist"]]
    shooters = [people["demo_photographer"]]
    password = demo_hash()
    users = []
    profiles = []
    active = defaultdict(list)
    for i in range(1, 1319):
        uid = FIRST + i
        role = "tourist" if i < 1200 else "photographer"
        users.append(
            (
                uid,
                f"sim_{role}_{i:04d}",
                password,
                fake.name(),
                None,
                f"sim{i}@example.test",
                roles[role],
                "APPROVED",
                registered,
            )
        )
        (tourists if role == "tourist" else shooters).append(uid)
    write_owned(
        db,
        "users",
        "user_id",
        "user_id username password_hash nickname phone email role_id audit_status created_at",
        users,
        "username=CONCAT('sim_',IF(user_id<10001200,'tourist','photographer'),'_',"
        "LPAD(user_id-10000000,4,'0'))",
    )
    styles = ["人像", "场景复刻", "街拍", "夜景", "旅拍纪实"]
    for i, uid in enumerate(shooters):
        city = cities[i % len(cities)]
        pid = FIRST + i
        approved = i < 110
        if approved:
            active[city].append(pid)
        profiles.append(
            (
                pid,
                uid,
                city,
                fake.name(),
                f"000000{i:012d}",
                rng.choice([200, 280, 350, 480]),
                rng.choice(styles),
                "APPROVED" if approved else "PENDING",
                registered,
            )
        )
    write_owned(
        db,
        "photographers",
        "photographer_id",
        "photographer_id user_id base_region_id real_name id_card_no base_price style_tags verify_status created_at",
        profiles,
        f'user_id={people["demo_photographer"]} OR user_id BETWEEN {FIRST+1200} AND {FIRST+1318}',
    )
    return tourists, active


def seed_routes(db, rng, ref, tourists, regions, city_spots, sites):
    cities = sorted(city for city, spots in city_spots.items() if len(spots) >= 5)
    routes, stops = [], []
    for i in range(40):
        city = cities[i % len(cities)]
        spot_ids = rng.sample(city_spots[city], 5)
        title = f"{regions[city][2]} · {sites[spot_ids[0]][1]}取景巡礼 {i+1:02d}"
        routes.append(
            (
                FIRST + i,
                title,
                city,
                tourists[1 + i],
                1,
                100 + 10 * (i % 7),
                f"从{sites[spot_ids[0]][1]}出发，依次到访" + "、".join(sites[s][1] for s in spot_ids[1:]),
                "APPROVED",
                datetime.combine(ref - timedelta(days=365), time(9)),
            )
        )
        for step, spot in enumerate(spot_ids, 1):
            stops.append(
                (
                    FIRST + i,
                    spot,
                    step,
                    rng.choice([25, 30, 45, 60]),
                    "路线起点" if step == 1 else "按现场交通选择步行或公共交通",
                )
            )
    write_owned(
        db,
        "routes",
        "route_id",
        "route_id route_name region_id creator_id est_days est_cost description audit_status created_at",
        routes,
        "creator_id=route_id+1",
    )
    existing = set(
        fetch(
            db, f"SELECT route_id,step_order FROM route_spots WHERE route_id BETWEEN {FIRST} AND {FIRST+39}"
        )
    )
    insert_rows(
        db,
        "route_spots",
        "route_id spot_id step_order stay_minutes transport_note",
        (r for r in stops if (r[0], r[2]) not in existing),
    )


def weighted_frames(by_work, by_spot, work_count):
    """作品的抽样权重与作品内地标的条件权重分开计算，避免场景多的作品重复加权。"""
    ranked_works = sorted(by_work, key=lambda work: (-len(by_work[work]), work))
    work_cutoff = min(len(ranked_works), math.ceil(work_count * 0.2))
    spot_cutoff = max(1, math.ceil(len(by_spot) * 0.2))

    def exponent_for(target_share):
        low, high = 0.0, 6.0
        for _ in range(24):
            mid = (low + high) / 2
            if target_share(mid) < 0.70:
                low = mid
            else:
                high = mid
        return (low + high) / 2

    def zipf(count, exponent):
        ranks = [(i + 1) ** (-exponent) for i in range(count)]
        total = sum(ranks)
        return [w / total for w in ranks]

    exponent = exponent_for(lambda a: sum(zipf(len(ranked_works), a)[:work_cutoff]))
    work_weights = dict(zip(ranked_works, zipf(len(ranked_works), exponent)))
    scenes = {}
    for work in ranked_works:
        mapping = defaultdict(list)
        for spot, frame in by_work[work]:
            mapping[spot].append(frame)
        scenes[work] = sorted(mapping.items())

    def distribution(exponent):
        for work, spots in scenes.items():
            for (spot, frames), share in zip(spots, zipf(len(spots), exponent)):
                yield spot, frames, work_weights[work] * share

    def top_spot_share(exponent):
        sums = defaultdict(float)
        for spot, _, share in distribution(exponent):
            sums[spot] += share
        return sum(sorted(sums.values(), reverse=True)[:spot_cutoff])

    spot_exponent = exponent_for(top_spot_share)
    pairs, weights = [], []
    for spot, frames, share in distribution(spot_exponent):
        for frame in frames:
            pairs.append((spot, frame))
            weights.append(share / len(frames))
    return pairs, weights


def seed_checkins(db, rng, ref, tourists, auditor, sites, by_work, by_spot, featured):
    frames, weights = weighted_frames(by_work, by_spot, fetch(db, "SELECT COUNT(*) FROM works")[0][0])
    picks = rng.choices(frames, weights=weights, k=15000)
    curated = [pair for pair in featured for _ in range(5)]
    picks[: len(curated)] = curated
    comments = (
        "沿着片中的街角重新走了一遍。",
        "晴天下午的取景笔记。",
        "给下一位巡礼者留个参考。",
        "现场光线和动画里的角度很接近。",
    )
    rows = []
    for i, (spot, frame) in enumerate(picks):
        shot = ref - timedelta(days=rng.randint(1, 362))
        status = "APPROVED" if i < 14800 else ("PENDING" if i < 14900 else "REJECTED")
        posted = datetime.combine(shot, time(rng.randint(8, 21), rng.randrange(60)))
        likes = rng.randint(200, 550) if i < len(curated) else min(180, int(rng.expovariate(0.12)))
        uid = tourists[rng.randrange(1, len(tourists))]
        rows.append(
            (
                FIRST + i,
                uid,
                frame,
                sites[spot][2],
                shot,
                rng.choice(comments),
                likes if status == "APPROVED" else 0,
                status,
                None if status == "PENDING" else auditor,
                posted,
            )
        )
    write_owned(
        db,
        "checkins",
        "checkin_id",
        "checkin_id user_id ws_id real_photo_url shoot_date comment like_count audit_status auditor_id created_at",
        rows,
        f"user_id BETWEEN {FIRST+1} AND {FIRST+1199}",
    )
    return rows


def seed_orders(db, rng, ref, tourists, active, city_spots, sites, admin):
    cities = list(active)
    days = [ref - timedelta(days=i) for i in range(2, 365)]
    day_weights = [2.8 if d.month in (4, 7, 8, 10) else 1 for d in days]
    weighted_days = rng.choices(days, weights=day_weights, k=12000)
    hours = (8, 10, 13, 15, 17)
    # 答辩现场手工派给模拟摄影师的订单也占用其实际档期。
    blocks = defaultdict(list)
    for pid, start, end in fetch(
        db,
        f"""
        SELECT t.photographer_id,o.shoot_start_time,o.shoot_end_time FROM dispatch_tasks t
        JOIN photo_orders o ON t.order_id=o.order_id WHERE t.photographer_id BETWEEN {FIRST} AND {FIRST+119}
        AND t.task_id NOT BETWEEN {FIRST} AND {FIRST+9499} AND t.task_status<>'CANCELLED'""",
    ):
        blocks[pid].append((start, end))
    occupied = set()
    orders, tasks = [], []
    for i in range(12000):
        oid = FIRST + i
        city = rng.choice(cities)
        spot = rng.choice(city_spots[city])
        day = weighted_days[i]
        if 9460 <= i < 9600:
            day = ref + timedelta(days=rng.randint(1, 10))
        hour = rng.choice(hours)
        pid = None
        if i < 9500:
            # 固定两小时以内的互不重叠时段，再在该城的已认证摄影师中分配。
            for _ in range(200):
                candidate = rng.choice(active[city])
                start = datetime.combine(day, time(hour))
                end = start + timedelta(minutes=90)
                if (candidate, day, hour) not in occupied and not any(
                    a < end and b > start for a, b in blocks[candidate]
                ):
                    pid = candidate
                    occupied.add((pid, day, hour))
                    break
                day = rng.choice(days) if i < 9460 else ref + timedelta(days=rng.randint(1, 10))
                hour = rng.choice(hours)
            if pid is None:
                raise RuntimeError("指定城市没有可用于演示的摄影师档期")
        start = datetime.combine(day, time(hour))
        end = start + timedelta(minutes=90)
        created = min(start - timedelta(days=rng.randint(2, 6)), datetime.combine(ref - ONE_DAY, time(9)))
        if i < 9400:
            status, task = "COMPLETED", "ACCEPTED"
        elif i < 9460:
            status, task = "DISPATCHED", "DELIVERED"
        elif i < 9500:
            status, task = "DISPATCHED", "ASSIGNED"
        elif i < 9550:
            status, task = "PENDING_AUDIT", None
        elif i < 9600:
            status, task = "APPROVED_WAIT_DISPATCH", None
        else:
            status, task = ("REJECTED" if i % 3 == 0 else "CANCELLED"), None
        budget = rng.choice([260, 320, 400, 550, 680, 890])
        uid = tourists[rng.randrange(1, len(tourists))]
        orders.append(
            (
                oid,
                uid,
                spot,
                start,
                end,
                budget,
                "预约地标实景人像，参考作品同款构图。",
                status,
                None if status == "PENDING_AUDIT" else admin,
                created,
            )
        )
        if task:
            tasks.append(
                (
                    FIRST + i,
                    oid,
                    pid,
                    admin,
                    task,
                    sites[spot][2] if task != "ASSIGNED" else None,
                    rng.choice([3, 4, 4, 5, 5, 5, 5]) if task == "ACCEPTED" else None,
                    created + timedelta(minutes=90),
                    end + timedelta(hours=6) if task == "ACCEPTED" else None,
                )
            )
    write_owned(
        db,
        "photo_orders",
        "order_id",
        "order_id customer_id spot_id shoot_start_time shoot_end_time budget requirements order_status auditor_id created_at",
        orders,
        f"customer_id BETWEEN {FIRST+1} AND {FIRST+1199}",
    )
    write_owned(
        db,
        "dispatch_tasks",
        "task_id",
        "task_id order_id photographer_id dispatcher_id task_status delivery_url customer_rating dispatched_at completed_at",
        tasks,
        "order_id=task_id",
    )
    return orders, tasks


def seed_logs(db, rng, ref, orders, tasks, checkins, auditor, admin):
    # 日志直接取模拟订单与派工的主体、主键、金额和实际业务时间。
    logs = []
    estimated_ip = {uid: f"192.0.2.{1+uid%253}" for uid in {r[1] for r in orders} | {admin, auditor}}

    def event(uid, action, table, record, old, new, at):
        logs.append(
            (
                FIRST + len(logs),
                uid,
                action,
                table,
                record,
                old,
                new,
                estimated_ip.get(uid, "192.0.2.254"),
                at,
            )
        )

    def js(**values):
        return json.dumps(values, ensure_ascii=False, separators=(",", ":"))

    order_pending = js(status="PENDING_AUDIT")
    for o in orders:
        oid, uid, _, _, _, budget, _, status, _, created = o
        event(uid, "INSERT", "photo_orders", oid, None, js(status="PENDING_AUDIT", budget=budget), created)
        if status != "PENDING_AUDIT":
            reviewer_status = status if status in ("REJECTED", "CANCELLED") else "APPROVED_WAIT_DISPATCH"
            event(
                uid if status == "CANCELLED" else admin,
                "UPDATE",
                "photo_orders",
                oid,
                order_pending,
                js(status=reviewer_status),
                created + timedelta(minutes=45),
            )
    for t in tasks:
        tid, oid, pid, _, status, _, _, at, completed = t
        event(admin, "INSERT", "dispatch_tasks", tid, None, js(photographer_id=pid, status="ASSIGNED"), at)
        if status == "ACCEPTED":
            event(
                orders[oid - FIRST][1],
                "UPDATE",
                "photo_orders",
                oid,
                js(status="DISPATCHED"),
                js(status="COMPLETED"),
                completed,
            )
    for c in checkins:
        event(c[1], "INSERT", "checkins", c[0], None, js(ws_id=c[2], audit_status="PENDING"), c[-1])
    # 40次凌晨价格修改，最后一次恢复模拟订单的实际预算。整组操作由同一审核账号发起。
    sample = orders[9400]
    at = datetime.combine(sample[-1].date() + ONE_DAY, time(2, 10))
    for i in range(40):
        budget = sample[5]
        old, new = (budget, budget + 60) if i % 2 == 0 else (budget + 60, budget)
        event(
            admin,
            "UPDATE",
            "photo_orders",
            sample[0],
            js(budget=old),
            js(budget=new),
            at + timedelta(seconds=i * 2),
        )
    index = 0
    while len(logs) < 60000:
        o = rng.choice(orders)
        at = o[-1] + timedelta(minutes=1 + index % 20)
        event_type = ("LOGIN", "QUERY", "QUERY", "EXPORT", "DELETE")[index % 5]
        if event_type == "LOGIN":
            event(o[1], "LOGIN", "users", o[1], None, js(result="ok"), at)
        elif event_type == "EXPORT":
            event(auditor, "EXPORT", "photo_orders", None, None, js(format="PDF", scope="daily"), at)
        elif event_type == "DELETE":
            # 被删除的未发布草稿独立编号，不会指向仍留在档案库的路线。
            event(o[1], "DELETE", "routes", FIRST + 100000 + index, js(audit_status="PENDING"), None, at)
        else:
            event(o[1], "QUERY", "photo_orders", o[0], None, js(view="my_order"), at)
        index += 1
    write_owned(
        db,
        "audit_logs",
        "log_id",
        "log_id user_id action_type target_table record_id old_data_json new_data_json client_ip created_at",
        logs,
        "client_ip LIKE '192.0.2.%'",
    )


def refresh_totals(db):
    with db.cursor() as cur:
        cur.execute("""
            UPDATE spots s LEFT JOIN (
                SELECT ws.spot_id,COUNT(*) total FROM checkins c
                JOIN work_spots ws ON ws.ws_id=c.ws_id WHERE c.audit_status='APPROVED'
                GROUP BY ws.spot_id) t ON t.spot_id=s.spot_id
            SET s.checkin_count=COALESCE(t.total,0)""")
        cur.execute("""
            UPDATE works w LEFT JOIN (
                SELECT ws.work_id,COUNT(*) total FROM checkins c
                JOIN work_spots ws ON ws.ws_id=c.ws_id WHERE c.audit_status='APPROVED'
                GROUP BY ws.work_id) t ON t.work_id=w.work_id
            SET w.heat_score=COALESCE(t.total,0)""")
        cur.execute("""
            UPDATE photographers p LEFT JOIN (
                SELECT photographer_id,AVG(customer_rating) rating FROM dispatch_tasks
                WHERE task_status='ACCEPTED' GROUP BY photographer_id) r
                ON p.photographer_id=r.photographer_id SET p.rating_avg=COALESCE(r.rating,5.00)""")
    db.commit()


def run():
    started = perf_counter()
    with connect() as db:
        db.autocommit(False)
        regions, sites, city_spots, by_work, by_spot, featured = load_sites(db)
        roles = dict(fetch(db, "SELECT role_name,role_id FROM roles"))
        people = dict(fetch(db, "SELECT username,user_id FROM users WHERE username LIKE 'demo_%'"))
        # 历史时间锚随首次灌库固定，分批任务在次日续跑仍能生成相同档期。
        prior = fetch(db, "SELECT DATE(created_at) FROM users WHERE username='sim_tourist_0001'")
        ref = prior[0][0] + timedelta(days=380) if prior else date.today()
        cities = sorted(city_spots, key=lambda c: (-len(city_spots[c]), c))[:18]
        tourists, active = accounts(db, random.Random(SEED), ref, people, roles, cities)
        seed_routes(db, random.Random(SEED + 1), ref, tourists, regions, city_spots, sites)
        checkins = seed_checkins(
            db,
            random.Random(SEED + 2),
            ref,
            tourists,
            people["demo_admin"],
            sites,
            by_work,
            by_spot,
            featured,
        )
        orders, tasks = seed_orders(
            db, random.Random(SEED + 3), ref, tourists, active, city_spots, sites, people["demo_admin"]
        )
        seed_logs(
            db,
            random.Random(SEED + 4),
            ref,
            orders,
            tasks,
            checkins,
            people["demo_auditor"],
            people["demo_admin"],
        )
        refresh_totals(db)
        print(
            f"业务样本：{len(tourists)} 位游客，120 位摄影师，40 条路线，{len(checkins)} 条打卡，"
            f"{len(orders)} 笔订单，{len(tasks)} 笔派工，60,000 条审计日志"
        )
        print(f"业务样本生成与灌库耗时 {perf_counter()-started:.2f} 秒（每批 {BATCH} 行）")


if __name__ == "__main__":
    run()
