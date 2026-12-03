"""下载按作品版本核对的国内影视海报，补全作品库本地封面。"""

import csv

from PIL import Image

from common import DATA, MEDIA, connect
from public_media import save_image


def ensure_image(url, dest):
    if dest.is_file():
        try:
            with Image.open(dest) as im:
                im.load()
            return True
        except OSError:
            pass
    download = dest.with_suffix(".download")
    if not save_image(url, download):
        return False
    download.replace(dest)
    return True


def main():
    updated, failures = 0, []
    with (DATA / "cn_work_posters.csv").open(encoding="utf-8", newline="") as catalog, connect() as db:
        with db.cursor() as cur:
            for item in csv.DictReader(catalog):
                cur.execute(
                    """SELECT work_id,cover_url FROM works
                       WHERE title=%s AND release_date=%s AND work_type=%s AND external_bgm_id IS NULL""",
                    (item["title"], item["release_date"], item["work_type"]),
                )
                for work_id, current in cur.fetchall():
                    path = MEDIA / "covers" / f"cn-work-{work_id}.jpg"
                    local_url = "/media/covers/" + path.name
                    if current and current != local_url:
                        continue
                    if not ensure_image(item["image_url"], path):
                        failures.append(item["title"])
                        continue
                    if not current:
                        cur.execute(
                            """UPDATE works SET cover_url=%s WHERE work_id=%s AND
                               (cover_url IS NULL OR cover_url='')""",
                            (local_url, work_id),
                        )
                        updated += cur.rowcount
        db.commit()
    print(f"国内影视封面已同步，本次补入 {updated} 部。")
    if failures:
        raise SystemExit("海报下载失败：" + "、".join(failures))


if __name__ == "__main__":
    main()
