"""初始化课设库，导入公开数据和演示数据，并核对本次数据库。"""
import argparse
import os
import re
import subprocess
import sys
import time

from common import MEDIA, ROOT, connect

TABLES = (
    "roles", "users", "photographers", "regions", "studios", "works", "spots",
    "work_spots", "routes", "route_spots", "checkins", "photo_orders",
    "dispatch_tasks", "audit_logs",
)


def create_schema():
    name = os.getenv("DB_NAME", "seichi_db")
    if not re.fullmatch(r"[a-zA-Z0-9_]+", name):
        raise ValueError("DB_NAME 只能包含英文字母、数字和下划线")
    sql = (ROOT / "db/01_schema.sql").read_text(encoding="utf-8")
    statements = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    with connect(use_database=False) as db, db.cursor() as cur:
        cur.execute("SELECT VERSION()")
        version = cur.fetchone()[0]
        version_tuple = tuple(map(int, version.split("-")[0].split(".")[:3]))
        if "MariaDB" in version or version_tuple < (8, 0, 16):
            raise RuntimeError(f"需要 MySQL 8.0.16 或更新版本，当前 {version}")
        print(f"MySQL {version}，数据库 {name}", flush=True)
        for stmt in statements.split(";"):
            if stmt.strip():
                cur.execute(stmt.replace("seichi_db", f"`{name}`"))


def run_script(name, *args):
    print(f"\n▶ {name}", flush=True)
    start = time.monotonic()
    subprocess.run([sys.executable, str(ROOT / "scripts" / name), *args], cwd=ROOT, check=True)
    print(f"  {time.monotonic() - start:.2f} 秒", flush=True)


def verify():
    with connect() as db, db.cursor() as cur:
        cur.execute("""SELECT TABLE_NAME FROM information_schema.tables
            WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE'""")
        tables = {name for name, in cur}
        if tables != set(TABLES):
            raise RuntimeError(f"验收库表集合不符：{tables.symmetric_difference(TABLES)}")
        counts = {}
        for table in TABLES:
            cur.execute(f"SELECT COUNT(*) FROM `{table}`")
            counts[table] = cur.fetchone()[0]
            print(f"{table:17} {counts[table]:>8,}")
        total = sum(counts.values())
        print(f"{'合计':17} {total:>8,}")
        cur.execute("""SELECT TABLE_NAME,COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME
            FROM information_schema.key_column_usage
            WHERE TABLE_SCHEMA=DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL""")
        constraints = cur.fetchall()
        orphan_counts = {}
        for child, fk, parent, pk in constraints:
            cur.execute(f"""SELECT COUNT(*) FROM `{child}` c LEFT JOIN `{parent}` p ON c.`{fk}`=p.`{pk}`
                WHERE c.`{fk}` IS NOT NULL AND p.`{pk}` IS NULL""")
            if (n := cur.fetchone()[0]):
                orphan_counts[f"{child}.{fk}"] = n
        print(f"外键 {len(constraints)} 项，孤立记录 {sum(orphan_counts.values())}")
        if orphan_counts:
            raise RuntimeError(str(orphan_counts))
        cur.execute("""WITH bookings AS (
            SELECT t.photographer_id,o.shoot_start_time,
                   MAX(o.shoot_end_time) OVER (PARTITION BY t.photographer_id ORDER BY o.shoot_start_time,o.order_id
                     ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS previous_end
            FROM dispatch_tasks t JOIN photo_orders o USING (order_id)
            WHERE t.task_status <> 'CANCELLED')
            SELECT COUNT(*) FROM bookings WHERE shoot_start_time < previous_end""")
        conflicts = cur.fetchone()[0]
        print(f"有效派工档期冲突 {conflicts}")
        if conflicts:
            raise RuntimeError("摄影师档期冲突")
        cur.execute("""SELECT
            (SELECT COUNT(*) FROM works WHERE external_bgm_id IS NOT NULL),
            COUNT(DISTINCT ws.spot_id),COUNT(*),COUNT(DISTINCT IF(s.lng IS NOT NULL,ws.spot_id,NULL))
            FROM work_spots ws JOIN works w USING(work_id) JOIN spots s USING(spot_id)
            WHERE w.external_bgm_id IS NOT NULL""")
        print("已入库 Bangumi 作品、地标、场景、带坐标地标：", *cur.fetchone())
        cur.execute("""SELECT COUNT(DISTINCT work_id),COUNT(DISTINCT spot_id),COUNT(*)
            FROM work_spots WHERE source_key LIKE 'cn:%'""")
        print("已入库国内样本作品、地标、场景：", *cur.fetchone())
        cur.execute("""SELECT cover_url FROM works WHERE cover_url IS NOT NULL
            UNION SELECT anime_frame_url FROM work_spots WHERE anime_frame_url IS NOT NULL
            UNION SELECT cover_img_url FROM spots WHERE cover_img_url IS NOT NULL
            UNION SELECT DISTINCT real_photo_url FROM checkins WHERE real_photo_url IS NOT NULL""")
        paths = [url for url, in cur]
        missing = [url for url in paths if not url.startswith("/media/") or not
                   (MEDIA / url.removeprefix("/media/")).is_file()]
        print(f"数据库引用的唯一媒体文件 {len(paths)} 个，失效路径 {len(missing)}")
        if missing:
            raise RuntimeError(f"无法读取的媒体：{missing[:5]}")
        for folder in ("covers", "frames", "real_photos"):
            images = [f for f in (MEDIA / folder).rglob("*") if f.suffix.lower() in
                      (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")]
            print(f"media/{folder} 图像文件 {len(images)}")
        # 读取现有的时间及用户，使 EXPLAIN 使用演示时确实存在的过滤条件。
        cur.execute("""SELECT target_table,user_id,created_at FROM audit_logs
            WHERE user_id IS NOT NULL ORDER BY log_id DESC LIMIT 1""")
        sample = cur.fetchone()
        if not sample:
            raise RuntimeError("缺少日志样本")
        target, actor, date = sample
        queries = [
            ("操作审计", """SELECT log_id FROM audit_logs WHERE target_table=%s AND user_id=%s
                AND created_at >= %s - INTERVAL 7 DAY ORDER BY created_at DESC""", (target, actor, date)),
            ("待派订单", """SELECT order_id FROM photo_orders
                WHERE order_status='APPROVED_WAIT_DISPATCH' ORDER BY shoot_start_time LIMIT 20""", ()),
            ("作品全文", """SELECT work_id,title FROM works
                WHERE MATCH(title,original_title,synopsis) AGAINST (%s IN BOOLEAN MODE)""", ("取景",)),
        ]
        for title, query, params in queries:
            cur.execute("EXPLAIN " + query, params)
            keys = [f[0] for f in cur.description]
            for row in cur.fetchall():
                line = dict(zip(keys, row))
                print(f"EXPLAIN {title} | {line['table']} | {line['type']} | {line['key']} | rows={line['rows']} | {line['Extra']}")
        if not 90000 <= total <= 120000:
            raise RuntimeError(f"演示库共 {total} 行，目标 90000–120000")


def sync_catalog_images():
    for script in ("backfill_work_covers.py", "backfill_cn_spot_photos.py", "backfill_cn_frames.py", "backfill_jp_photos.py"):
        run_script(script)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-crawl", action="store_true", help="保留上次采集的作品，只执行样本及业务导入")
    parser.add_argument("--crawl-limit", type=int, default=80, help="要采集的作品上限")
    parser.add_argument("--verify-only", action="store_true", help="仅对现有数据库执行验收")
    parser.add_argument("--images-only", action="store_true", help="只为已有作品、地标和机位补图，保留原有业务数据")
    args = parser.parse_args()
    if args.images_only:
        sync_catalog_images()
        return
    if args.verify_only:
        verify()
        return
    if args.crawl_limit < 0:
        parser.error("--crawl-limit 必须为非负整数")
    for folder in ("covers", "frames", "real_photos", "videos", "audios"):
        (MEDIA / folder).mkdir(parents=True, exist_ok=True)
    create_schema()
    run_script("01_seed_roles_and_regions.py")
    if not args.skip_crawl:
        run_script("02_crawl_anitabi_bangumi.py", "--limit", str(args.crawl_limit), "--download-images")
    run_script("03_build_cn_samples_and_import.py")
    run_script("04_prepare_featured_media.py")
    run_script("05_generate_mock_business_data.py")
    run_script("06_balance_cn_bookings.py")
    sync_catalog_images()
    verify()


if __name__ == "__main__":
    main()
