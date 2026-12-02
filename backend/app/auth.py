import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Request

from .core import BusinessError, fail, session


USER = """SELECT u.user_id,u.username,u.nickname,u.audit_status,r.role_name
          FROM users u JOIN roles r ON r.role_id=u.role_id"""


def hash_password(password, salt=None, rounds=260000):
    salt = os.urandom(16) if salt is None else salt
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    return f"pbkdf2_sha256${rounds}${salt.hex()}${digest.hex()}"


def valid_password(password, encoded):
    try:
        algorithm, rounds, salt, _ = encoded.split("$")
        return algorithm == "pbkdf2_sha256" and hmac.compare_digest(
            encoded, hash_password(password, bytes.fromhex(salt), int(rounds))
        )
    except (ValueError, TypeError):
        return False


def current_identity(request: Request):
    value = request.headers.get("authorization")
    if not value:
        return None
    scheme, _, token = value.partition(" ")
    if scheme.lower() != "bearer":
        fail(40100)
    try:
        claims = jwt.decode(
            token, os.environ["JWT_SECRET"], algorithms=["HS256"], options={"require": ["exp", "sub"]}
        )
        uid = int(claims["sub"])
    except (ValueError, TypeError, jwt.InvalidTokenError):
        fail(40100)
    with session("auth", None, request.client.host if request.client else None) as ctx:
        user = ctx.one(USER + " WHERE u.user_id=%s", (uid,))
    if not user or user["audit_status"] != "APPROVED":
        fail(40100)
    return user


def public_identity(request: Request):
    """公开接口可记录有效身份，失效凭证按匿名访问处理。"""
    try:
        return current_identity(request)
    except BusinessError as exc:
        if exc.code == 40100:
            return None
        raise


def register(ctx, params, body):
    name = body["role_name"]
    pending = name == "photographer"
    if pending and not ctx.one(
        "SELECT region_id FROM regions WHERE region_id=%s AND level=3", (body["base_region_id"],)
    ):
        fail(40000, "请提供摄影师常驻的市级区划。")
    role = ctx.one("SELECT role_id FROM roles WHERE role_name=%s", (name,))
    uid = ctx.run(
        """INSERT INTO users(username,password_hash,nickname,phone,email,role_id,audit_status)
        VALUES(%s,%s,%s,%s,%s,%s,%s)""",
        (
            body["username"],
            hash_password(body["password"]),
            body["nickname"],
            body.get("phone"),
            body.get("email"),
            role["role_id"],
            "PENDING" if pending else "APPROVED",
        ),
    ).lastrowid
    if pending:
        ctx.run(
            """INSERT INTO photographers(user_id,base_region_id,real_name,id_card_no,base_price,style_tags,portfolio_url)
                   VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            (
                uid,
                body["base_region_id"],
                body["real_name"],
                body["id_card_no"],
                body["base_price"],
                body.get("style_tags"),
                body.get("portfolio_url"),
            ),
        )
    return ctx.one(USER + " WHERE u.user_id=%s", (uid,))


def login(ctx, params, body):
    row = ctx.one("SELECT user_id,password_hash FROM users WHERE username=%s", (body["username"],))
    if not row or not valid_password(body["password"], row["password_hash"]):
        fail(40100, "用户名或密码有误。")
    user = ctx.one(USER + " WHERE u.user_id=%s", (row["user_id"],))
    if user["audit_status"] != "APPROVED":
        fail(40300, "该账号尚未通过审核。")
    ctx.bind(user)
    ctx.log("LOGIN", "users", user["user_id"], new={"result": "ok"})
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user["user_id"]), "iat": now, "exp": now + timedelta(hours=8)},
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )
    return {"access_token": token, "token_type": "bearer", "user": user}


def demo_accounts(ctx, params, body):
    return ctx.all("""SELECT u.username,u.nickname,r.role_name FROM users u JOIN roles r ON r.role_id=u.role_id
                      WHERE u.username=CONCAT('demo_',r.role_name) ORDER BY r.role_id""")


HANDLERS = {
    "login": login,
    "register_account": register,
    "get_current_account": lambda ctx, p, b: ctx.user,
    "list_demo_accounts": demo_accounts,
}
