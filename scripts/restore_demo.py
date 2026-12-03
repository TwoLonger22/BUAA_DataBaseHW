"""从仓库随附的演示快照安装数据库与本地媒体。"""
import gzip
import os
from zipfile import ZipFile

from backend import setup_db


def main():
    root = setup_db.ROOT
    if not (root / ".env").is_file():
        raise SystemExit("请先复制 .env.example 为 .env，并填写本机 MySQL 连接信息。")
    bundle = root / "handoff"
    archive = bundle / "seichi-demo.sql.gz"
    media = [bundle / "catalog-media.zip", bundle / "location-media.zip"]
    for path in (archive, *media):
        if not path.is_file():
            raise SystemExit(f"缺少交接文件 {path.name}，请完整下载或更新仓库。")

    database = os.environ["DB_NAME"]
    name = setup_db.identifier(database)
    with setup_db.owner_connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS n FROM information_schema.tables WHERE table_schema=%s",
            (database,),
        )
        if cur.fetchone()["n"]:
            raise SystemExit(f"{database} 已有数据表。已安装的演示库可直接启动网站。")
        cur.execute(f"CREATE DATABASE IF NOT EXISTS {name} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        cur.execute(f"USE {name}")
        with gzip.open(archive, "rt", encoding="utf-8") as dump:
            setup_db.execute_script(cur, dump.read())
    setup_db.main()

    for path in media:
        with ZipFile(path) as files:
            files.extractall(root)
    print(f"{database} 演示库与本地媒体已就绪，可启动 FastAPI 和前端。")


if __name__ == "__main__":
    main()
