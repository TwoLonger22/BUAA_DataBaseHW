"""把已有模拟旅拍样本的 15% 按城市分配到国内地标。重复执行保留现有分配。"""

import random
from collections import defaultdict

from common import connect

FIRST = 10_000_000
CITIES = ("重庆市", "大理白族自治州", "上海市", "北京市", "青岛市", "厦门市")
ORDER_COUNT = 12_000
CN_ORDERS = 1_800


def rebalance(db):
    rnd = random.Random(20261203)
    with db.cursor() as cur:
        cur.execute("""WITH RECURSIVE cn AS (
            SELECT region_id,region_name,level,CAST(NULL AS UNSIGNED) city_id
            FROM regions WHERE parent_id IS NULL AND region_code='100000'
            UNION ALL SELECT r.region_id,r.region_name,r.level,
                IF(r.level=3,r.region_id,cn.city_id)
            FROM regions r JOIN cn ON r.parent_id=cn.region_id)
            SELECT c.region_id,c.region_name,s.spot_id
            FROM cn d JOIN cn c ON c.region_id=d.city_id JOIN spots s ON s.region_id=d.region_id
            WHERE s.audit_status='APPROVED' AND s.lng IS NOT NULL AND s.checkin_count>0
            ORDER BY s.spot_id""")
        sites = defaultdict(list)
        city_ids = {}
        for city, name, spot in cur:
            sites[city].append(spot)
            city_ids[name] = city
        targets = [city_ids[name] for name in CITIES]
        cur.execute(
            """SELECT COUNT(*) FROM photographers p WHERE p.photographer_id BETWEEN %s AND %s
                       AND p.base_region_id IN %s""",
            (FIRST, FIRST + 119, targets),
        )
        if cur.fetchone()[0] >= 18:
            return 0

        # 仅迁移无历史交付照片、无人工派工的模拟账号，原有交付文件继续对应其拍摄地。
        cur.execute(
            """SELECT p.photographer_id,p.verify_status
            FROM photographers p JOIN users u USING(user_id)
            LEFT JOIN dispatch_tasks t USING(photographer_id)
            WHERE p.photographer_id BETWEEN %s AND %s
              AND u.username=CONCAT('sim_photographer_',LPAD(CAST(u.user_id AS SIGNED)-%s,4,'0'))
            GROUP BY p.photographer_id,p.verify_status
            HAVING COUNT(t.delivery_url)=0 AND COUNT(CASE WHEN t.task_id NOT BETWEEN %s AND %s THEN 1 END)=0
            ORDER BY p.photographer_id""",
            (FIRST, FIRST + 119, FIRST, FIRST, FIRST + 9499),
        )
        candidates = defaultdict(list)
        for pid, status in cur:
            candidates[status].append(pid)
        selected = rnd.sample(candidates["APPROVED"], 16) + rnd.sample(candidates["PENDING"], 2)
        destination = {pid: targets[i % len(targets)] for i, pid in enumerate(selected)}
        cur.execute(
            """SELECT o.order_id,o.order_status,t.photographer_id
            FROM photo_orders o JOIN users u ON u.user_id=o.customer_id
            LEFT JOIN dispatch_tasks t USING(order_id)
            WHERE o.order_id BETWEEN %s AND %s AND u.username=CONCAT('sim_tourist_',LPAD(CAST(u.user_id AS SIGNED)-%s,4,'0'))
            AND (t.task_id IS NULL OR t.task_id=o.order_id) ORDER BY o.order_id""",
            (FIRST, FIRST + ORDER_COUNT - 1, FIRST),
        )
        updates = []
        open_orders = defaultdict(list)
        for oid, status, pid in cur:
            if pid in destination:
                updates.append((rnd.choice(sites[destination[pid]]), oid))
            elif pid is None:
                open_orders[status].append(oid)
        # 分层抽样让待审、待派、取消和驳回队列均包含国内订单。
        remaining = CN_ORDERS - len(updates)
        pool_size = sum(map(len, open_orders.values()))
        if not 0 <= remaining <= pool_size:
            raise ValueError("模拟订单分布未满足地区调整条件")
        for status, ids in sorted(open_orders.items()):
            count = round(len(ids) * remaining / pool_size)
            for i, oid in enumerate(rnd.sample(ids, count)):
                updates.append((rnd.choice(sites[targets[i % len(targets)]]), oid))
            remaining -= count
            pool_size -= len(ids)
        cur.executemany(
            "UPDATE photographers SET base_region_id=%s WHERE photographer_id=%s",
            [(city, pid) for pid, city in destination.items()],
        )
        cur.executemany("UPDATE photo_orders SET spot_id=%s WHERE order_id=%s", updates)
    return len(updates)


def prepare_dispatch_demo(db):
    """把队首可用的模拟待派单安排到同城一名在岗摄影师的实际档期。"""
    with db.cursor() as cur:
        cur.execute(
            """WITH RECURSIVE cities AS (
                SELECT region_id,region_id AS city_id FROM regions WHERE level=3
                UNION ALL SELECT r.region_id,c.city_id FROM regions r JOIN cities c ON r.parent_id=c.region_id
            ), approved AS (
                SELECT p.photographer_id,p.base_region_id FROM photographers p JOIN users u USING(user_id)
                WHERE p.verify_status='APPROVED' AND u.audit_status='APPROVED'
            )
            SELECT waiting.order_id,s.spot_name,booked.shoot_start_time,booked.shoot_end_time
            FROM photo_orders waiting JOIN spots s ON s.spot_id=waiting.spot_id
            JOIN cities c ON c.region_id=s.region_id JOIN users buyer ON buyer.user_id=waiting.customer_id
            JOIN approved busy ON busy.base_region_id=c.city_id
            JOIN dispatch_tasks t ON t.photographer_id=busy.photographer_id AND t.task_status='ASSIGNED'
            JOIN photo_orders booked ON booked.order_id=t.order_id
            WHERE waiting.order_id BETWEEN %s AND %s AND waiting.order_status='APPROVED_WAIT_DISPATCH'
                AND buyer.username=CONCAT('sim_tourist_',LPAD(CAST(buyer.user_id AS SIGNED)-%s,4,'0'))
                AND booked.order_status='DISPATCHED' AND waiting.created_at<booked.shoot_start_time
                AND EXISTS (SELECT 1 FROM approved other WHERE other.base_region_id=c.city_id
                    AND other.photographer_id<>busy.photographer_id AND NOT EXISTS (
                        SELECT 1 FROM dispatch_tasks other_t JOIN photo_orders other_o USING(order_id)
                        WHERE other_t.photographer_id=other.photographer_id AND other_t.task_status<>'CANCELLED'
                        AND other_o.shoot_start_time<booked.shoot_end_time
                        AND other_o.shoot_end_time>booked.shoot_start_time))
            ORDER BY waiting.created_at,waiting.order_id,
                ABS(TIMESTAMPDIFF(MINUTE,waiting.shoot_start_time,booked.shoot_start_time)),t.task_id
            LIMIT 1""",
            (FIRST, FIRST + ORDER_COUNT - 1, FIRST),
        )
        sample = cur.fetchone()
        if sample:
            order, _, start, end = sample
            cur.execute(
                """UPDATE photo_orders SET shoot_start_time=%s,shoot_end_time=%s WHERE order_id=%s
                   AND order_status='APPROVED_WAIT_DISPATCH' AND (shoot_start_time<>%s OR shoot_end_time<>%s)""",
                (start, end, order, start, end),
            )
        return sample


def main():
    with connect() as db:
        changed = rebalance(db)
        sample = prepare_dispatch_demo(db)
        db.commit()
    print(f"国内旅拍样本分布就绪，本次调整 {changed} 笔订单。")
    if sample:
        order, spot, start, end = sample
        print(f"待派演示单 #{order} · {spot} · {start:%Y-%m-%d %H:%M}–{end:%H:%M}（北京时间）")
    else:
        print("当前没有适合配对的模拟待派单和已派档期。")


if __name__ == "__main__":
    main()
