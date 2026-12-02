"""在现有课程数据上比较三种查询的执行计划，生成 docs/index_benchmark.md。"""

from datetime import datetime, time, timedelta
from pathlib import Path
import re
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from common import connect

REPEATS = 9
ACTUAL = re.compile(r"\(actual time=[\deE.+-]+\.\.([\deE.+-]+) rows=(\d+) loops=(\d+)\)")


def window(cur, query):
    cur.execute(query)
    last = cur.fetchone()[0]
    if last is None:
        raise ValueError("压测需要先加载第一阶段数据")
    end = datetime.combine(last.date() + timedelta(days=1), time())
    return end - timedelta(days=30), end


def explain(cur, query, args):
    cur.execute("EXPLAIN ANALYZE " + query, args)
    plan = cur.fetchone()[0]
    nodes = ACTUAL.findall(plan)
    if not nodes:
        raise ValueError(f"执行计划缺少实际时间或行数：{plan}")
    root_end = float(nodes[0][0])
    _, rows, loops = nodes[-1]
    return root_end, int(rows) * int(loops), plan.strip()


def compare(cur, title, baseline, indexed, args_before, args_after):
    # 两种检索语义在当前样本上须返回相同主键；聚合查询比较精确计数。
    queries = [(baseline, args_before), (indexed, args_after)]
    rows = []
    for query, args in queries:
        cur.execute(query, args)
        rows.append(sorted(cur.fetchall()))
        explain(cur, query, args)
    if rows[0] != rows[1]:
        raise ValueError(f"{title} 的两种查询结果不同，请核对关键词与当前数据")

    times = [[], []]
    plans = [None, None]
    for run in range(REPEATS):
        for variant in (0, 1) if run % 2 == 0 else (1, 0):
            elapsed, scanned, plan = explain(cur, *queries[variant])
            times[variant].append(elapsed)
            plans[variant] = (scanned, plan)
    return [median(samples) for samples in times], plans, rows[0]


def main():
    with connect() as db, db.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
        cur.execute("SELECT VERSION()")
        version = cur.fetchone()[0]
        audit_range = window(cur, "SELECT MAX(created_at) FROM audit_logs")
        shoot_range = window(cur, "SELECT MAX(shoot_start_time) FROM photo_orders")
        search = "灌篮"
        audit = (
            "SELECT log_id FROM audit_logs {} WHERE created_at >= %s AND created_at < %s "
            "AND action_type = 'DELETE'"
        )
        orders = (
            "SELECT COUNT(*) FROM photo_orders {} WHERE order_status = 'APPROVED_WAIT_DISPATCH' "
            "AND shoot_start_time >= %s AND shoot_start_time < %s"
        )
        cases = [
            (
                "作品全文检索",
                "ft_works",
                "SELECT work_id FROM works USE INDEX () WHERE CONCAT_WS(' ',title,original_title,synopsis) LIKE %s",
                "SELECT work_id FROM works WHERE MATCH(title,original_title,synopsis) AGAINST (%s IN NATURAL LANGUAGE MODE)",
                (f"%{search}%",),
                (search,),
            ),
            (
                "近 30 天删除日志",
                "ix_log_time_action",
                audit.format("USE INDEX ()"),
                audit.format(""),
                audit_range,
                audit_range,
            ),
            (
                "待派单时段计数",
                "ix_order_status_start",
                orders.format("USE INDEX ()"),
                orders.format(""),
                shoot_range,
                shoot_range,
            ),
        ]
        cur.execute(
            "SELECT (SELECT COUNT(*) FROM works), (SELECT COUNT(*) FROM audit_logs), "
            "(SELECT COUNT(*) FROM photo_orders)"
        )
        works, logs, bookings = cur.fetchone()
        report = [
            "# 核心查询索引性能",
            "",
            f"MySQL {version}，作品 {works:,} 行，日志 {logs:,} 行，订单 {bookings:,} 行。",
            f"使用只读事务，同一连接预热两种查询后交替执行各 {REPEATS} 次。耗时为 MySQL "
            "`EXPLAIN ANALYZE` 根节点取得最后一行的中位时间，单位 ms。"
            "访问行数取叶节点实际返回行数乘以循环次数。",
            "",
            "| 查询 | 索引 | 命中记录 | 全扫描 ms | 索引 ms | 全扫描访问行 | 索引访问行 | 耗时比（全扫描/索引） |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        details = []
        for title, index_name, baseline, indexed, before, after in cases:
            timings, plans, result = compare(cur, title, baseline, indexed, before, after)
            if "Table scan" not in plans[0][1] or index_name not in plans[1][1]:
                raise ValueError(f"{title} 执行计划与预期访问路径不同：{plans}")
            hits = result[0][0] if indexed.startswith("SELECT COUNT") else len(result)
            report.append(
                f"| {title} | `{index_name}` | {hits} | {timings[0]:.4f} | {timings[1]:.4f} | "
                f"{plans[0][0]} | {plans[1][0]} | {timings[0] / timings[1]:.2f}× |"
            )
            details.extend(["", f"### {title}", ""])
            for label, query, args, (_, plan) in zip(
                ("全扫描", "使用索引"), (baseline, indexed), (before, after), plans
            ):
                details.extend(
                    [
                        label,
                        "",
                        "```sql",
                        cur.mogrify(query, args) + ";",
                        "```",
                        "",
                        "```text",
                        plan,
                        "```",
                        "",
                    ]
                )
        report.extend(
            [
                "",
                "## 查询口径",
                "",
                f"- 两个时间窗均以对应数据的最后一个自然日为锚点。日志取 [{audit_range[0]:%Y-%m-%d}, "
                f"{audit_range[1]:%Y-%m-%d})，订单取 [{shoot_range[0]:%Y-%m-%d}, {shoot_range[1]:%Y-%m-%d})。",
                f"- 作品基线以 LIKE 查找连续字串「{search}」，全文查询使用 ngram 分词与自然语言匹配。"
                "脚本核对本次命中的作品 ID 相同。其他词的匹配语义可能不同。",
                "- B-tree 基线只在查询内用 `USE INDEX ()` 禁用索引。对照查询交由优化器选择访问路径；"
                "日志复合索引先按时间范围取候选，再过滤操作类型。",
                "- 耗时依赖缓存与实例负载。叶节点行数描述执行计划中交给上层的记录，不计物理读页数或全文索引内部词项访问。",
                "",
                "## 复现",
                "",
                "在仓库根目录使用项目虚拟环境运行 `python db/benchmark_indexes.py`。",
                "计划示例取每组最后一次测量。",
                *details,
            ]
        )
    target = ROOT / "docs" / "index_benchmark.md"
    target.write_text("\n".join(report).rstrip() + "\n", encoding="utf-8")
    print("\n".join(report[:10]))


if __name__ == "__main__":
    main()
