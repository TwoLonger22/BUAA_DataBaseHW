"""安装服务端对象，并为六个应用连接池配置数据库账号。"""

import configparser
import os
import re
import secrets
from pathlib import Path

import pymysql
from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
ROLES = ("catalog", "auth", "tourist", "photographer", "admin", "audit")


def owner_connection():
    options = configparser.ConfigParser(interpolation=None)
    options.read(os.getenv("DB_ADMIN_CONFIG", ROOT / ".mysql-local/root.cnf"))
    cfg = options["client"] if options.has_section("client") else {}
    return pymysql.connect(
        host=cfg.get("host", os.getenv("DB_HOST", "127.0.0.1")),
        port=int(cfg.get("port", os.getenv("DB_PORT", "3306"))),
        user=cfg.get("user", os.getenv("DB_ADMIN_USER", os.getenv("DB_USER"))),
        password=cfg.get("password", os.getenv("DB_ADMIN_PASSWORD", os.getenv("DB_PASSWORD", ""))),
        unix_socket=cfg.get("socket"),
        autocommit=True,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


def identifier(name):
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise ValueError("数据库名应由字母、数字、下划线组成")
    return "`" + name + "`"


def execute_script(cur, text):
    delimiter, lines = ";", []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        if stripped.startswith("DELIMITER "):
            delimiter = stripped.split()[1]
            continue
        lines.append(line)
        if stripped.endswith(delimiter):
            sql = "\n".join(lines).rstrip()[: -len(delimiter)]
            cur.execute(sql)
            lines.clear()
    if lines:
        raise ValueError("SQL 脚本缺少结束符")


def install(cur, database, role_prefix="seichi", *, objects=True):
    cur.execute("USE " + identifier(database))
    if objects:
        for filename in ("02_views.sql", "03_routines.sql"):
            execute_script(cur, (ROOT / "db" / filename).read_text())
    grants = (ROOT / "db/02_grants.sql").read_text().replace("seichi_db.", identifier(database) + ".")
    execute_script(cur, grants.replace("'seichi_", "'" + role_prefix + "_"))


def credentials(prefix, previous):
    values = {"JWT_SECRET": previous.get("JWT_SECRET") or secrets.token_urlsafe(48)}
    for role in ROLES:
        key = "DB_" + role.upper()
        values[key + "_USER"] = previous.get(key + "_USER") or (prefix + "_" + role)
        values[key + "_PASSWORD"] = previous.get(key + "_PASSWORD") or secrets.token_urlsafe(36)
    return values


def grant_accounts(cur, values, role_prefix, host="localhost", *, new_passwords=()):
    for role in ROLES:
        key = "DB_" + role.upper()
        user = values[key + "_USER"]
        cur.execute(
            "CREATE USER IF NOT EXISTS %s@%s IDENTIFIED BY %s", (user, host, values[key + "_PASSWORD"])
        )
        if key + "_PASSWORD" in new_passwords:
            cur.execute("ALTER USER %s@%s IDENTIFIED BY %s", (user, host, values[key + "_PASSWORD"]))
        cur.execute("GRANT %s TO %s@%s", (role_prefix + "_" + role, user, host))
        cur.execute("SET DEFAULT ROLE %s TO %s@%s", (role_prefix + "_" + role, user, host))


def main():
    path = ROOT / ".env.backend"
    previous = dotenv_values(path) if path.exists() else {}
    values = credentials("seichi_api", previous)
    missing = {k: v for k, v in values.items() if not previous.get(k)}
    with owner_connection() as conn, conn.cursor() as cur:
        install(cur, os.getenv("DB_NAME", "seichi_db"))
        grant_accounts(
            cur, values, "seichi", os.getenv("DB_SERVICE_HOST", "localhost"), new_passwords=missing
        )
    if missing:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a") as stream:
            stream.write("\n")
            stream.writelines(f"{key}={value}\n" for key, value in missing.items())
    print("数据库对象与 6 个服务账号已就绪。")


if __name__ == "__main__":
    main()
