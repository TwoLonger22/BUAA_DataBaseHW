"""以发布的 OpenAPI 定义注册路由、校验入参，并将请求交给对应的 SQL 业务函数。"""

from contextlib import asynccontextmanager
from datetime import date, datetime
from json import JSONDecodeError

import pymysql
import yaml
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from openapi_schema_validator import OAS30Validator
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response
from starlette.staticfiles import StaticFiles

from . import admin, analytics, audit, auth, catalog, orders
from .core import BEIJING, ERRORS, MEDIA, ROOT, BusinessError, as_json, close_pools, fail, session

SPEC = yaml.safe_load((ROOT / "docs/openapi.yaml").read_text())
HANDLERS = {
    **auth.HANDLERS,
    **catalog.HANDLERS,
    **orders.HANDLERS,
    **admin.HANDLERS,
    **analytics.HANDLERS,
    **audit.HANDLERS,
}


@asynccontextmanager
async def lifespan(app):
    yield
    close_pools()


app = FastAPI(title=SPEC["info"]["title"], lifespan=lifespan)
app.openapi = lambda: SPEC
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Revenue-Basis"],
)
MEDIA.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=MEDIA), name="media")


def expanded(node):
    if isinstance(node, list):
        return [expanded(value) for value in node]
    if isinstance(node, dict):
        if "$ref" in node:
            target = SPEC
            for key in node["$ref"].split("/")[1:]:
                target = target[key]
            return expanded(target)
        return {key: expanded(value) for key, value in node.items()}
    return node


def check(schema, value):
    validator = OAS30Validator(schema, format_checker=OAS30Validator.FORMAT_CHECKER)
    error = next(validator.iter_errors(value), None)
    if error:
        field = ".".join(map(str, error.path))
        fail(40000, f"参数校验失败，请检查 {field or '请求内容'}。")


def scalar(raw, schema):
    try:
        kind = schema.get("type")
        if kind == "integer":
            return int(raw)
        if kind == "number":
            return float(raw)
        if kind == "boolean":
            return {"true": True, "false": False}[raw.lower()]
    except (ValueError, KeyError, AttributeError):
        fail(40000)
    return raw


def dates(value, schema):
    if value is None:
        return None
    if schema.get("format") == "date-time":
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            fail(40000)
        return timestamp.astimezone(BEIJING).replace(tzinfo=None)
    if schema.get("format") == "date":
        return date.fromisoformat(value)
    if isinstance(value, dict):
        fields = schema.get("properties", {})
        return {k: dates(v, fields.get(k, {})) for k, v in value.items()}
    if isinstance(value, list):
        return [dates(v, schema.get("items", {})) for v in value]
    return value


def parameters(request, specs):
    result = {}
    for p in specs:
        values = request.path_params if p["in"] == "path" else request.query_params
        name, schema = p["name"], p["schema"]
        if name in values:
            value = scalar(values[name], schema)
            check(schema, value)
            result[name] = dates(value, schema)
        elif "default" in schema:
            result[name] = schema["default"]
        elif p.get("required"):
            fail(40000, f"缺少参数 {name}。")
    return result


def pool_name(operation, user):
    tag = operation["tags"][0]
    if tag == "Auth":
        return "auth"
    if tag in ("Security Audit", "Analytics & Reports"):
        return "audit"
    if "anon" in operation["x-roles"]:
        return "catalog"
    return user["role_name"]


def endpoint(op):
    handler = HANDLERS[op["operationId"]]
    params = expanded(op.get("parameters", []))
    content = expanded(op.get("requestBody", {}).get("content", {}))
    status = next(int(k) for k in op["responses"] if k.startswith("2"))

    def perform(user, ip, values, body):
        with session(pool_name(op, user), user, ip) as ctx:
            result = handler(ctx, values, body)
            if isinstance(result, Response):
                return result
            response = JSONResponse(
                {"code": 0, "message": "ok", "data": as_json(result)}, status_code=status
            )
            if op["operationId"] == "analytics_overview":
                response.headers["X-Revenue-Basis"] = "SUM(budget) for DISPATCHED and COMPLETED orders"
            return response

    identity = auth.public_identity if op.get("security") == [] else auth.current_identity

    async def execute(request: Request, user=Depends(identity)):
        role = user["role_name"] if user else "anon"
        if role not in op["x-roles"]:
            fail(40300 if user else 40100)
        values = parameters(request, params)
        ip = request.client.host if request.client else None
        if not content:
            return await run_in_threadpool(perform, user, ip, values, {})
        mime = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if mime not in content:
            fail(40000, "请求的 Content-Type 与接口约定不符。")
        schema = content[mime]["schema"]
        if mime == "multipart/form-data":
            try:
                async with request.form() as form:
                    body = {k: scalar(v, schema.get("properties", {}).get(k, {})) for k, v in form.items()}
                    comparable = {k: b"" if isinstance(v, UploadFile) else v for k, v in body.items()}
                    check(schema, comparable)
                    return await run_in_threadpool(perform, user, ip, values, dates(body, schema))
            except HTTPException as exc:
                fail(40000, str(exc.detail))
        try:
            body = await request.json()
        except (JSONDecodeError, UnicodeDecodeError):
            fail(40000, "请求体不是有效 JSON。")
        check(schema, body)
        return await run_in_threadpool(perform, user, ip, values, dates(body, schema))

    return execute


@app.exception_handler(BusinessError)
async def business_error(request, error):
    return JSONResponse(
        {"code": error.code, "message": error.message, "data": as_json(error.data)},
        status_code=error.status,
    )


@app.exception_handler(pymysql.MySQLError)
async def database_error(request, error):
    # MYSQL_ERRNO is unsigned on the wire; some PyMySQL releases expose signed int16.
    number = error.args[0] & 0xFFFF if isinstance(error.args[0], int) else None
    state = getattr(error, "sqlstate", None)
    number = {"45001": 40001, "45002": 40002, "45003": 40003}.get(state, number)
    if number in ERRORS:
        return await business_error(request, BusinessError(number, error.args[1]))
    code = {
        1062: 40900,
        1451: 40901,
        1452: 40400,
        3819: 40000,
        1264: 40000,
        1406: 40000,
        1048: 40000,
        1292: 40000,
    }.get(number)
    if code:
        return await business_error(request, BusinessError(code))
    raise error


for path, methods in SPEC["paths"].items():
    for method, operation in methods.items():
        app.add_api_route(
            path,
            endpoint(operation),
            methods=[method.upper()],
            name=operation["operationId"],
            operation_id=operation["operationId"],
        )
