"""从离线区划快照建立地区树，并初始化四种角色及演示账号。"""
import csv
from collections import defaultdict

from common import DATA, connect, demo_hash

ROLES = {
    "tourist": ("游客", "浏览影视地标、发布打卡、预约旅拍和验收交付"),
    "photographer": ("摄影师", "维护作品集、接收派工、交付旅拍作品"),
    "admin": ("管理员", "审核注册与档案、维护路线、审核及派发旅拍订单"),
    "auditor": ("审计员", "查询访问记录、审阅操作日志及异常统计"),
}


def seed_regions(cur):
    levels = defaultdict(list)
    with (DATA / "regions.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            levels[int(row["level"])].append(row)
    parents = {}
    for level in range(1, 5):
        values = [
            (r["region_code"], parents[r["parent_code"]] if r["parent_code"] else None,
             r["region_name"], level, r["center_lng"], r["center_lat"])
            for r in levels[level]
        ]
        for start in range(0, len(values), 2500):
            cur.executemany("""
                INSERT INTO regions(region_code,parent_id,region_name,level,center_lng,center_lat)
                VALUES (%s,%s,%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE parent_id=VALUES(parent_id), region_name=VALUES(region_name),
                    level=VALUES(level), center_lng=VALUES(center_lng), center_lat=VALUES(center_lat)
            """, values[start:start + 2500])
        cur.execute("SELECT region_code,region_id FROM regions WHERE level=%s", (level,))
        parents.update(cur.fetchall())
    return sum(map(len, levels.values()))


def main():
    with connect() as conn:
        with conn.cursor() as cur:
            cur.executemany("""
                INSERT INTO roles(role_name,permissions_desc) VALUES(%s,%s)
                ON DUPLICATE KEY UPDATE permissions_desc=VALUES(permissions_desc)
            """, [(name, label[1]) for name, label in ROLES.items()])
            cur.execute("SELECT role_name,role_id FROM roles")
            role_ids = dict(cur.fetchall())
            # 四个演示账号初始口令均为 DemoSeichi2026!，重跑时保留已有口令。
            for name, (label, _) in ROLES.items():
                cur.execute("""
                    INSERT INTO users(username,password_hash,nickname,role_id,audit_status,created_at)
                    VALUES (%s,%s,%s,%s,'APPROVED','2024-01-01')
                    ON DUPLICATE KEY UPDATE username=VALUES(username)
                """, ("demo_" + name, demo_hash(), "演示" + label, role_ids[name]))
            total = seed_regions(cur)
        conn.commit()
    print(f"区划 {total} 个；角色与演示账号各 4 个")


if __name__ == "__main__":
    main()
