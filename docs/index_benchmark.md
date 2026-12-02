# 核心查询索引性能

MySQL 8.4.5，作品 99 行，日志 60,000 行，订单 12,000 行。
使用只读事务，同一连接预热两种查询后交替执行各 9 次。耗时为 MySQL `EXPLAIN ANALYZE` 根节点取得最后一行的中位时间，单位 ms。访问行数取叶节点实际返回行数乘以循环次数。

| 查询 | 索引 | 命中记录 | 全扫描 ms | 索引 ms | 全扫描访问行 | 索引访问行 | 耗时比（全扫描/索引） |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 作品全文检索 | `ft_works` | 1 | 0.1170 | 0.0013 | 99 | 1 | 90.70× |
| 近 30 天删除日志 | `ix_log_time_action` | 26 | 6.5100 | 0.4650 | 60000 | 3764 | 14.00× |
| 待派单时段计数 | `ix_order_status_start` | 50 | 1.2200 | 0.0110 | 12000 | 50 | 110.91× |

## 查询口径

- 两个时间窗均以对应数据的最后一个自然日为锚点。日志取 [2026-11-02, 2026-12-02)，订单取 [2026-11-13, 2026-12-13)。
- 作品基线以 LIKE 查找连续字串「灌篮」，全文查询使用 ngram 分词与自然语言匹配。脚本核对本次命中的作品 ID 相同。其他词的匹配语义可能不同。
- B-tree 基线只在查询内用 `USE INDEX ()` 禁用索引。对照查询交由优化器选择访问路径；日志复合索引先按时间范围取候选，再过滤操作类型。
- 耗时依赖缓存与实例负载。叶节点行数描述执行计划中交给上层的记录，不计物理读页数或全文索引内部词项访问。

## 复现

在仓库根目录使用项目虚拟环境运行 `python db/benchmark_indexes.py`。
计划示例取每组最后一次测量。

### 作品全文检索

全扫描

```sql
SELECT work_id FROM works USE INDEX () WHERE CONCAT_WS(' ',title,original_title,synopsis) LIKE '%灌篮%';
```

```text
-> Filter: (concat_ws(' ',works.title,works.original_title,works.synopsis) like '%灌篮%')  (cost=11.7 rows=99) (actual time=0.005..0.115 rows=1 loops=1)
    -> Table scan on works  (cost=11.7 rows=99) (actual time=0.00121..0.0207 rows=99 loops=1)
```

使用索引

```sql
SELECT work_id FROM works WHERE MATCH(title,original_title,synopsis) AGAINST ('灌篮' IN NATURAL LANGUAGE MODE);
```

```text
-> Filter: (match works.title,works.original_title,works.synopsis against ('灌篮'))  (cost=0.35 rows=1) (actual time=0.00125..0.00129 rows=1 loops=1)
    -> Full-text index search on works using ft_works (title='灌篮')  (cost=0.35 rows=1) (actual time=0.00121..0.00121 rows=1 loops=1)
```


### 近 30 天删除日志

全扫描

```sql
SELECT log_id FROM audit_logs USE INDEX () WHERE created_at >= '2026-11-02 00:00:00' AND created_at < '2026-12-02 00:00:00' AND action_type = 'DELETE';
```

```text
-> Filter: ((audit_logs.created_at >= TIMESTAMP'2026-11-02 00:00:00') and (audit_logs.created_at < TIMESTAMP'2026-12-02 00:00:00') and (audit_logs.action_type = 'DELETE'))  (cost=6106 rows=1105) (actual time=6.28..6.51 rows=26 loops=1)
    -> Table scan on audit_logs  (cost=6106 rows=59694) (actual time=0.0174..5.27 rows=60000 loops=1)
```

使用索引

```sql
SELECT log_id FROM audit_logs  WHERE created_at >= '2026-11-02 00:00:00' AND created_at < '2026-12-02 00:00:00' AND action_type = 'DELETE';
```

```text
-> Filter: ((audit_logs.created_at >= TIMESTAMP'2026-11-02 00:00:00') and (audit_logs.created_at < TIMESTAMP'2026-12-02 00:00:00') and (audit_logs.action_type = 'DELETE'))  (cost=755 rows=627) (actual time=0.0307..0.496 rows=26 loops=1)
    -> Covering index range scan on audit_logs using ix_log_time_action over ('2026-11-02 00:00:00' <= created_at <= '2026-12-02 00:00:00' AND 'DELETE' <= action_type)  (cost=755 rows=3764) (actual time=0.0169..0.32 rows=3764 loops=1)
```


### 待派单时段计数

全扫描

```sql
SELECT COUNT(*) FROM photo_orders USE INDEX () WHERE order_status = 'APPROVED_WAIT_DISPATCH' AND shoot_start_time >= '2026-11-13 00:00:00' AND shoot_start_time < '2026-12-13 00:00:00';
```

```text
-> Aggregate: count(0)  (cost=1266 rows=1) (actual time=1.22..1.22 rows=1 loops=1)
    -> Filter: ((photo_orders.order_status = 'APPROVED_WAIT_DISPATCH') and (photo_orders.shoot_start_time >= TIMESTAMP'2026-11-13 00:00:00') and (photo_orders.shoot_start_time < TIMESTAMP'2026-12-13 00:00:00'))  (cost=1244 rows=223) (actual time=0.964..1.22 rows=50 loops=1)
        -> Table scan on photo_orders  (cost=1244 rows=12036) (actual time=0.0598..0.953 rows=12000 loops=1)
```

使用索引

```sql
SELECT COUNT(*) FROM photo_orders  WHERE order_status = 'APPROVED_WAIT_DISPATCH' AND shoot_start_time >= '2026-11-13 00:00:00' AND shoot_start_time < '2026-12-13 00:00:00';
```

```text
-> Aggregate: count(0)  (cost=15.3 rows=1) (actual time=0.011..0.011 rows=1 loops=1)
    -> Filter: ((photo_orders.order_status = 'APPROVED_WAIT_DISPATCH') and (photo_orders.shoot_start_time >= TIMESTAMP'2026-11-13 00:00:00') and (photo_orders.shoot_start_time < TIMESTAMP'2026-12-13 00:00:00'))  (cost=10.3 rows=50) (actual time=0.00346..0.0102 rows=50 loops=1)
        -> Covering index range scan on photo_orders using ix_order_status_start over (order_status = 'APPROVED_WAIT_DISPATCH' AND '2026-11-13 00:00:00' <= shoot_start_time < '2026-12-13 00:00:00')  (cost=10.3 rows=50) (actual time=0.00329..0.00471 rows=50 loops=1)
```
