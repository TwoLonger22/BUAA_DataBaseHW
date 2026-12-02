"""每个请求独占一个带角色和审计身份的 PyMySQL 连接。"""

import json
import os
import shutil
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from queue import Empty, Full, LifoQueue
from uuid import uuid4

import pymysql
from dotenv import load_dotenv
from fastapi.encoders import jsonable_encoder
from PIL import Image, UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[2]
MEDIA = ROOT / "media"
sys.path.insert(0, str(ROOT / "scripts"))
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / ".env.backend")
BEIJING = timezone(timedelta(hours=8))
POOLS = {
    key: LifoQueue(maxsize=5) for key in ("catalog", "auth", "tourist", "photographer", "admin", "audit")
}
ERRORS = {
    40000: (400, "参数校验失败，请检查输入。"),
    40001: (409, "摄影师在该时段已有拍摄任务，请重新选择。"),
    40002: (409, "目标摄影师尚未通过资质审核，无法派单。"),
    40003: (409, "当前状态不允许该操作，请刷新后查看。"),
    40004: (400, "文件导入格式错误，请按模板修正。"),
    40100: (401, "请登录或重新登录。"),
    40300: (403, "当前账号无权访问该功能或记录。"),
    40400: (404, "所请求的资源不存在。"),
    40900: (409, "记录已存在。"),
    40901: (409, "记录仍被其他数据引用，无法删除。"),
    50001: (502, "外部采集源请求失败或超时，请稍后重试。"),
}


class BusinessError(Exception):
    def __init__(self, code, message=None, data=None):
        self.code = code
        self.status, default = ERRORS[code]
        self.message = message or default
        self.data = data
        super().__init__(self.message)


def fail(code, message=None, data=None):
    raise BusinessError(code, message, data)


def as_json(value):
    return jsonable_encoder(
        value,
        custom_encoder={
            datetime: lambda t: (
                t.replace(tzinfo=BEIJING) if t.tzinfo is None else t.astimezone(BEIJING)
            ).isoformat(timespec="seconds"),
            Decimal: lambda n: int(n) if n == n.to_integral_value() else float(n),
        },
    )


def open_connection(pool):
    prefix = "DB_" + pool.upper()
    return pymysql.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.environ["DB_NAME"],
        user=os.environ[prefix + "_USER"],
        password=os.environ[prefix + "_PASSWORD"],
        charset="utf8mb4",
        autocommit=False,
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=8,
    )


class Context:
    def __init__(self, conn, user, ip):
        self.conn, self.ip = conn, ip
        self.uploads = []
        self.bind(user)

    def bind(self, user):
        self.user = user
        self.run(
            "SET @app_user_id=%s, @app_client_ip=%s, @app_review_reason=NULL",
            (user["user_id"] if user else None, self.ip),
        )

    def run(self, sql, args=()):
        cur = self.conn.cursor()
        cur.execute(sql, args or None)
        return cur

    def one(self, sql, args=()):
        with self.run(sql, args) as cur:
            return cur.fetchone()

    def all(self, sql, args=()):
        with self.run(sql, args) as cur:
            return cur.fetchall()

    def log(self, action, table, record_id=None, old=None, new=None):
        def snapshot(obj):
            return json.dumps(as_json(obj), ensure_ascii=False) if obj is not None else None

        self.run(
            """INSERT INTO audit_logs(user_id,client_ip,action_type,target_table,record_id,old_data_json,new_data_json)
                    VALUES (@app_user_id,@app_client_ip,%s,%s,%s,%s,%s)""",
            (action, table, record_id, snapshot(old), snapshot(new)),
        )


@contextmanager
def session(pool, user, ip):
    idle = POOLS[pool]
    try:
        conn = idle.get_nowait()
        conn.ping(reconnect=False)
    except Empty:
        conn = open_connection(pool)
    except pymysql.MySQLError:
        if conn.open:
            conn.close()
        conn = open_connection(pool)
    ctx = None
    try:
        with conn.cursor() as cur:
            cur.execute("SET SESSION time_zone='+08:00', SESSION transaction_isolation='READ-COMMITTED'")
        ctx = Context(conn, user, ip)
        yield ctx
        conn.commit()
    except BaseException:
        if ctx:
            for path in ctx.uploads:
                path.unlink(missing_ok=True)
        conn.rollback()
        raise
    finally:
        try:
            with conn.cursor() as cur:
                cur.execute("SET @app_user_id=NULL,@app_client_ip=NULL,@app_review_reason=NULL")
            idle.put_nowait(conn)
        except (Full, pymysql.MySQLError):
            conn.close()


def close_pools():
    for idle in POOLS.values():
        while not idle.empty():
            idle.get_nowait().close()


def media_path(url):
    if not isinstance(url, str) or not url.startswith("/media/"):
        fail(40000, "请提供站内媒体路径。")
    path = (MEDIA / url[len("/media/") :]).resolve()
    if not path.is_relative_to(MEDIA.resolve()) or not path.is_file():
        fail(40400, "媒体文件不存在。")
    return path


def save_upload(ctx, upload, *, image_only=False):
    stream = upload.file
    if image_only:
        try:
            with Image.open(stream) as img:
                ext = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif"}.get(img.format)
                img.verify()
            if not ext:
                fail(40000, "请上传 JPEG、PNG、WebP 或 GIF 图片。")
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
            fail(40000, "图片无法读取。")
        stream.seek(0)
    else:
        ext = Path(upload.filename or "").suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".zip", ".pdf"}:
            fail(40000, "请上传图片、视频、PDF 或 ZIP 成片。")
    folder = MEDIA / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (uuid4().hex + ext)
    ctx.uploads.append(path)
    with path.open("wb") as target:
        shutil.copyfileobj(stream, target)
    if not path.stat().st_size:
        fail(40000, "文件为空。")
    return "/media/uploads/" + path.name
