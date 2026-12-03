"""按原刊图注补全可定位到具体地标的国内影视截图。"""

import csv
from io import BytesIO

from pypdf import PdfReader

from backfill_work_covers import ensure_image
from common import DATA, MEDIA, connect
from public_media import fetch


def extract_frame(url, image_name, dest, papers):
    if dest.is_file():
        return True
    if url not in papers:
        response = fetch(url)
        if response is None:
            return False
        papers[url] = PdfReader(BytesIO(response.content))
    image = papers[url].pages[0].images["/" + image_name].image
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_suffix(".tmp")
    image.convert("RGB").save(temp, format="JPEG", quality=91)
    temp.replace(dest)
    return True


def main():
    papers = {}
    updated, failures = 0, []
    with (DATA / "cn_scene_frames.csv").open(encoding="utf-8", newline="") as catalog, connect() as db:
        with db.cursor() as cur:
            for row in csv.DictReader(catalog):
                cur.execute("SELECT ws_id,anime_frame_url,source_url FROM work_spots WHERE source_key=%s", (row["source_key"],))
                match = cur.fetchone()
                if not match:
                    continue
                scene_id, current, current_source = match
                dest = MEDIA / "frames" / f"cn-scene-{scene_id}.jpg"
                local_url = "/media/frames/" + dest.name
                if current and current != local_url:
                    continue
                if row["pdf_image"]:
                    ready = extract_frame(row["download_url"], row["pdf_image"], dest, papers)
                else:
                    ready = ensure_image(row["download_url"], dest)
                if not ready:
                    failures.append(row["source_key"])
                    continue
                if not current or current_source != row["source_url"]:
                    cur.execute(
                        """UPDATE work_spots SET anime_frame_url=%s,source_url=%s WHERE ws_id=%s
                           AND (anime_frame_url IS NULL OR anime_frame_url='' OR anime_frame_url=%s)""",
                        (local_url, row["source_url"], scene_id, local_url),
                    )
                    updated += cur.rowcount
        db.commit()
    print(f"国内影视分镜已同步，本次更新 {updated} 个机位。")
    if failures:
        raise SystemExit("分镜下载失败：" + "、".join(failures))


if __name__ == "__main__":
    main()
