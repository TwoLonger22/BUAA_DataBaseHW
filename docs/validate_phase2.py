"""从仓库文件核对第二阶段契约。运行 python docs/validate_phase2.py。"""
from collections import Counter
from pathlib import Path
import re
import sys

import yaml


DOCS = Path(__file__).resolve().parent
METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}
GROUPS = {
    "Auth": 4,
    "Explore": 8,
    "Routes & Compare": 9,
    "Checkins & Submissions": 4,
    "Orders & Dispatch": 12,
    "Admin CRUD, Audit Queue & Live Crawl": 9,
    "Analytics & Reports": 4,
    "Security Audit": 3,
}
DB_DOMAINS = {
    "WorkType": ["works.work_type"],
    "OrderStatus": ["photo_orders.order_status"],
    "TaskStatus": ["dispatch_tasks.task_status"],
    "ActionType": ["audit_logs.action_type"],
    "AuditStatus": ["users.audit_status", "spots.audit_status", "routes.audit_status",
                   "checkins.audit_status", "photographers.verify_status"],
    "RoleCode": ["roles.role_name"],
}


def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def resolve(spec, ref):
    if not isinstance(ref, str) or not ref.startswith("#/components/"):
        raise ValueError(f"不是本契约内的组件引用 {ref!r}")
    node = spec
    for key in ref[2:].split("/"):
        node = node[key.replace("~1", "/").replace("~0", "~")]
    return node


def check_enums(spec, sql, errors):
    tables = dict(re.findall(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s*\((.*?)\)\s*ENGINE\s*=",
        sql, re.I | re.S,
    ))
    components = spec.get("components", {}).get("schemas", {})
    for name, columns in DB_DOMAINS.items():
        domain = components.get(name, {})
        values = domain.get("enum", [])
        valid = domain.get("type") == "string" and bool(values)
        if not valid:
            errors.append(f"{name} 必须是非空字符串枚举")
        for column in columns:
            table, field = column.split(".")
            expr = (rf"CHECK\s*\(\s*{field}\s+IN\s*\(([^)]*)\)"
                    if column == "roles.role_name" else rf"\b{field}\s+ENUM\s*\(([^)]*)\)")
            match = re.search(expr, tables.get(table, ""), re.I)
            db_values = re.findall(r"'([^']*)'", match[1]) if match else []
            if not db_values or values != db_values:
                valid = False
                errors.append(f"{column}: SQL={db_values}, {name}={values}")
        print(f"  {'OK' if valid else 'FAIL'} {name} ({', '.join(columns)}): {', '.join(map(str, values))}")

    fields = {column.split(".")[1]: name for name, columns in DB_DOMAINS.items() for column in columns}
    fields.update(type="WorkType", decision="AuditStatus")
    for obj in walk(spec):
        uses = obj.get("properties", {}).items()
        if obj.get("in") == "query":
            uses = [(obj.get("name"), obj.get("schema", {}))]
        for field, use in uses:
            name = fields.get(field)
            if not name or use.get("$ref") == f"#/components/schemas/{name}":
                continue
            # 注册角色、审核决定、摄影师开拍输入各自只允许其业务动作的取值。
            subset = use.get("enum", [])
            if (field not in {"role_name", "decision", "task_status"} or not subset
                    or not set(subset) <= set(components.get(name, {}).get("enum", []))):
                errors.append(f"字段 {field} 应引用 {name} 或使用允许的业务子集，实际 {use}")


def main():
    spec = yaml.safe_load((DOCS / "openapi.yaml").read_text(encoding="utf-8"))
    errors = []
    version = spec.get("openapi")
    print(f"OpenAPI {version} | YAML 解析通过")
    if version != "3.0.3":
        errors.append("规范版本必须为 3.0.3")

    refs = [obj["$ref"] for obj in walk(spec) if "$ref" in obj]
    missing = 0
    for ref in dict.fromkeys(refs):
        try:
            resolve(spec, ref)
        except (KeyError, TypeError, ValueError):
            errors.append(f"无效引用 {ref}")
            missing += 1
    print(f"组件引用 {len(refs)} 处，悬空 {missing} 个")

    groups = Counter()
    declared_tags = [tag["name"] for tag in spec.get("tags", [])]
    if Counter(declared_tags) != Counter(GROUPS.keys()):
        errors.append(f"tags 声明与八个分组不符 {declared_tags}")
    operations = set()
    with_response = 0
    json_responses = mock_count = file_count = 0
    ids = set()
    for path, item in spec.get("paths", {}).items():
        for verb, op in item.items():
            if verb not in METHODS:
                continue
            label = f"{verb.upper()} {path}"
            operations.add(label)
            tags = op.get("tags", [])
            if len(tags) == 1 and tags[0] in GROUPS:
                groups[tags[0]] += 1
            else:
                errors.append(f"{label} 分组无效 {tags}")
            operation_id = op.get("operationId")
            if not operation_id or operation_id in ids:
                errors.append(f"{label} operationId 缺失或重复")
            ids.add(operation_id)
            responses = op.get("responses", {})
            successes = [r for code, r in responses.items() if re.fullmatch(r"2\d\d", str(code)) and r]
            if successes:
                with_response += 1
            else:
                errors.append(f"{label} 缺少成功响应")
            for response in successes:
                if "$ref" in response:
                    response = resolve(spec, response["$ref"])
                content = response.get("content", {})
                if "application/json" in content:
                    json_responses += 1
                    example = content["application/json"].get("example")
                    if isinstance(example, dict) and example.get("code") == 0 and example.get("message") == "ok" and "data" in example:
                        mock_count += 1
                    else:
                        errors.append(f"{label} 缺少统一成功壳的 JSON 示例")
                elif (content and "Content-Disposition" in response.get("headers", {})
                      and all(m.get("schema", {}).get("format") == "binary" for m in content.values())):
                    file_count += 1
                else:
                    errors.append(f"{label} 缺少 JSON 或二进制下载响应")
    print(f"接口总数 {len(operations)}，含成功响应 {with_response}/{len(operations)}")
    for tag, expected in GROUPS.items():
        print(f"  {tag}: {groups[tag]}")
        if groups[tag] != expected:
            errors.append(f"{tag} 应有 {expected} 个接口")
    print(f"JSON 成功 Mock {mock_count}/{json_responses}，文件导出 {file_count} 个接口")

    guide = (DOCS / "api_conventions.md").read_text(encoding="utf-8")
    pages = guide.split("## 七个页面", 1)[-1]
    mapped = {f"{verb} /api/v1{path}" for verb, path in
              re.findall(r"`(GET|POST|PUT|PATCH|DELETE) (/[^\s`]+)`", pages)}
    for label in sorted(mapped ^ operations):
        errors.append(f"页面映射与 OpenAPI 不一致 {label}")
    print(f"页面映射覆盖 {len(mapped & operations)}/{len(operations)}")
    print("数据库枚举与角色约束")
    sql = (DOCS.parent / "db" / "01_schema.sql").read_text(encoding="utf-8")
    check_enums(spec, sql, errors)

    try:
        from openapi_spec_validator import validate_spec
    except ImportError:
        print("openapi-spec-validator 未安装（可选）")
    else:
        try:
            validate_spec(spec)
            print("openapi-spec-validator 通过")
        except Exception as exc:
            errors.append(f"OpenAPI 标准校验失败 {exc}")
    for error in errors:
        print(f"ERROR {error}")
    print(f"{len(errors)} error")
    return int(bool(errors))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError, AttributeError) as exc:
        print(f"ERROR {exc}\n1 error", file=sys.stderr)
        sys.exit(1)
