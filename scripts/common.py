"""数据库连接及演示账号口令。"""
import hashlib
import os
from pathlib import Path

import pymysql
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "media"
CACHE = ROOT / "scripts" / "cache"
DATA = ROOT / "scripts" / "data"
load_dotenv(ROOT / ".env")


def connect(*, use_database=True):
    return pymysql.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "seichi"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "seichi_db") if use_database else None,
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=8,
    )


def demo_hash():
    """仅供课程演示账号，初始密码 DemoSeichi2026!。"""
    salt = os.urandom(16)
    rounds = 260000
    digest = hashlib.pbkdf2_hmac("sha256", b"DemoSeichi2026!", salt, rounds)
    return f"pbkdf2_sha256${rounds}${salt.hex()}${digest.hex()}"
