# 数据库编程对象与外模式契约

适用库为 `seichi_db`，基表与约束见 `db/01_schema.sql`。第三阶段在 `db/02_views.sql` 定义 3 个视图及其授权，在 `db/03_routines.sql` 定义 2 个存储过程、2 个函数和 3 类触发器。在对象创建后执行依赖该对象的授权。以下以 MySQL 8.0.16+、InnoDB 为准。

## 外模式与访问边界

| 视图 | 粒度和来源 | 投影列 | 服务端使用条件 |
| --- | --- | --- | --- |
| `v_public_photographers` | 每位已核验摄影师一行。由 `photographers.user_id = users.user_id` 取昵称，限 `verify_status='APPROVED'` 及账号 `audit_status='APPROVED'` | `photographer_id, nickname, base_region_id, base_price, style_tags, portfolio_url, rating_avg` | 公开列表可按常驻城市筛选。证件号、真实姓名、电话和电子邮件均不进入视图 |
| `v_photographer_my_tasks` | 每张派工单一行。由 `dispatch_tasks` 依次连接 `photographers`、`photo_orders`，再按订单的 `spot_id` 连接 `spots` | `photographers.user_id AS photographer_user_id`，以及 `task_id, order_id, photographer_id, task_status, delivery_url, customer_rating, dispatched_at, completed_at, spot_id, spot_name, shoot_start_time, shoot_end_time, budget, requirements, order_status` | 每次读列表、查详情或执行履约操作，用已验证 JWT 的用户主键绑定 `WHERE photographer_user_id = %s`。`photographer_user_id` 为服务端过滤列。投影不含顾客联系方式或证件 |
| `v_security_audit_summary` | 每个业务日、目标表、操作类型一行，由 `audit_logs` 分组 | `DATE(created_at) AS log_date, target_table, action_type, COUNT(*) AS event_count` | 审计日趋势与按操作分布查询聚合视图。按小时、用户、异常时段检索或 JSON Diff 查日志明细 |

MySQL 连接标识服务账号，JWT 标识业务用户。同一摄影师连接池可服务多位摄影师，因此任务视图做列隔离，服务端对每次读写都绑定身份。游客订单读写按 `photo_orders.customer_id` 限定。审计员可读统计与审计明细，审核及派单入口只授权给管理员。

### 数据库账号与 GRANT

视图与例程使用 `SQL SECURITY DEFINER`，对象所有者使用管理端专用账号。通过触发器只向 `audit_logs` 追加日志。应用运行账号不持有建库、改表、创建触发器和转授权的权限。分别创建 MySQL 角色，以 `CREATE USER … IDENTIFIED BY …`、`GRANT <角色> TO <服务账号>`、`SET DEFAULT ROLE <角色> TO <服务账号>` 启用。密码使用部署配置。每种角色绑定独立服务连接池，公共接口始终从公共读池查询。

| MySQL 角色 | 适用服务与授权范围 |
| --- | --- |
| `seichi_catalog` | 公共浏览、对比与导出。授予公共摄影师视图 `SELECT` 及公开档案查询要用的列。对打卡仅授予展示与过滤列，对订单仅授予区域聚合所需列，查询公开内容时固定审核条件。授予路线距离函数 `EXECUTE` |
| `seichi_auth` | 登录仅读取账号认证所需列及角色表；注册可插入 `users` 和 `photographers` 的注册字段。只让登录流程访问 `password_hash`；注册服务只接受游客、摄影师两种角色 |
| `seichi_tourist` | 游客的订单、投稿、打卡和路线。授予创建所需列及本人数据查询列，限定点赞、取消所需的更新列。可执行验收过程。本人验收和取消均按订单归属核对 |
| `seichi_photographer` | 读取任务视图。履约仅授予 `dispatch_tasks` 的状态及交付地址更新权限与定位派工单所需的读权限。由视图查到当前身份所属任务后以带旧状态的更新执行写操作 |
| `seichi_admin` | 维护作品、取景地、分镜及导入涉及的档案表，按审核接口更新状态与审核人。读订单、候选列表、核验状态，执行派单过程。直接派工单插入权限留给例程所有者 |
| `seichi_audit` | 查询角色说明、统计视图与审计明细；统计分析所需的档案、地域、订单列只读。授权区域收入与路线函数 `EXECUTE`；后台两种角色都可路由到此只读池 |

授权按查询投影展开。注册与登录、导出等需要记事件的处理程序可用限列的日志追加授权。数据库账号的权限由服务器在建立池时选择，客户端不传账号或角色来切换池。示例授权如下。

```sql
CREATE ROLE IF NOT EXISTS 'seichi_catalog', 'seichi_photographer', 'seichi_audit';
GRANT SELECT ON seichi_db.v_public_photographers TO 'seichi_catalog';
GRANT SELECT ON seichi_db.v_photographer_my_tasks TO 'seichi_photographer';
GRANT SELECT (task_id, task_status), UPDATE (task_status, delivery_url)
  ON seichi_db.dispatch_tasks TO 'seichi_photographer';
GRANT SELECT ON seichi_db.v_security_audit_summary TO 'seichi_audit';
GRANT SELECT (log_id, user_id, action_type, target_table, record_id,
              old_data_json, new_data_json, client_ip, created_at)
  ON seichi_db.audit_logs TO 'seichi_audit';
```

## 预约、派单与履约

| 操作及执行人 | 订单流转 | 派工单流转及写入 |
| --- | --- | --- |
| 游客创建预约 | 新建为 `PENDING_AUDIT` | 无任务。要求时段结束晚于开始，预算大于零 |
| 管理员审核 | `PENDING_AUDIT` → `APPROVED_WAIT_DISPATCH` 或 `REJECTED` | 写 `photo_orders.auditor_id` |
| 管理员派单 | `APPROVED_WAIT_DISPATCH` → `DISPATCHED` | 插入 `ASSIGNED`，每单唯一 |
| 摄影师接单并开始拍摄 | 保持 `DISPATCHED` | `ASSIGNED` → `SHOOTING`；接单与开拍共用一次操作 |
| 摄影师提交成片 | 保持 `DISPATCHED` | `SHOOTING` → `DELIVERED`，写可读取的 `delivery_url` |
| 预约游客验收评分 | `DISPATCHED` → `COMPLETED` | `DELIVERED` → `ACCEPTED`，写评分与验收时间 |
| 预约游客取消 | `PENDING_AUDIT`、`APPROVED_WAIT_DISPATCH` 或 `DISPATCHED` → `CANCELLED` | 如有关联任务，同事务更新为 `CANCELLED`，释放时段 |

`COMPLETED`、`REJECTED`、`CANCELLED` 为订单终态。状态更新以旧状态作写入条件，重复派单、重复验收及其他非法流转均返回 `40003`。服务层区分资源缺失（`40400`）与所有者不匹配（`40300`）。

### 派单过程

```sql
sp_dispatch_photo_order(
  IN p_order_id BIGINT UNSIGNED,
  IN p_photographer_id BIGINT UNSIGNED,
  IN p_dispatcher_id BIGINT UNSIGNED,
  OUT p_task_id BIGINT UNSIGNED
)
```

1. 服务端校验管理员身份，将其 `users.user_id` 用作 `p_dispatcher_id`。同一连接设置审计上下文，在没有未提交业务写入的情况下调用过程，使用 `READ COMMITTED`。过程令输出初值为 `NULL`，执行 `START TRANSACTION`。对 SQL 异常使用 `EXIT HANDLER FOR SQLEXCEPTION` 执行 `ROLLBACK`、`RESIGNAL`。
2. 按主键 `SELECT … FOR UPDATE` 锁订单，检查为 `APPROVED_WAIT_DISPATCH`。再按主键锁定摄影师行，检查 `verify_status='APPROVED'`。该行用来串行化同一摄影师的派单，包括其第一张派工单。检查订单地标向上追溯的三级市与摄影师 `base_region_id` 相同；缺少三级祖先或跨市选择返回参数错误。
3. 持有摄影师行锁后，再以当前已提交数据查询该人的派工单及关联订单。对所有 `task_status <> 'CANCELLED'` 的任务，若原单 `shoot_start_time < 新单.shoot_end_time` 且 `shoot_end_time > 新单.shoot_start_time`，即存在冲突。开始时刻可等于前一单的结束时刻。使用 `ix_task_ph_status` 的摄影师前缀与订单主键关联。
4. 无冲突时插入 `dispatch_tasks(order_id, photographer_id, dispatcher_id, task_status)`，状态取 `ASSIGNED`，保存 `LAST_INSERT_ID()`。更新订单为 `DISPATCHED`，提交后通过 `p_task_id` 返回新主键。`dispatch_tasks.order_id` 的唯一约束保证一笔订单只能关联一个任务；初始化和重试不能覆盖原任务。

候选查询复用同城、核验与冲突谓词，按 `rating_avg DESC, photographer_id ASC` 排序。`include_conflicted=true` 可一并列出有冲突的候选。管理员点击派单时仍在数据库事务内重新判断档期。

### 验收与结算过程

```sql
sp_complete_task_and_rate(
  IN p_task_id BIGINT UNSIGNED,
  IN p_rating TINYINT UNSIGNED
)
```

1. 接口验证整数评分为 1–5，在 `@app_user_id` 绑定当前游客。过程负责事务，异常处理和隔离级别与派单相同。通过任务定位订单及摄影师，依次锁订单、摄影师、任务并在锁内核对关联。所有同时操作这些行的处理程序按相同顺序取锁。
2. 校验登录用户为该单 `customer_id`、订单为 `DISPATCHED`、任务为 `DELIVERED`。先写 `task_status='ACCEPTED', customer_rating=p_rating, completed_at=CURRENT_TIMESTAMP`，再写 `order_status='COMPLETED'`。
3. 在同一摄影师锁内以 `ROUND(AVG(customer_rating),2)` 重算其全部 `ACCEPTED` 且评分非空任务的均值，写回 `photographers.rating_avg`。无评分时基准为 `5.00`。结算成功提交；服务端可在该连接根据任务主键读取更新后的回执。既有种子中允许 `DELIVERED` 任务的 `delivery_url` 为空，验收依据已交付状态；在线提交成片时须提供文件或有效成片路径。

### 过程调用与错误映射

| `SIGNAL` 的 SQLSTATE | 消息含义 | 应用业务码 |
| --- | --- | --- |
| `45001` | 摄影师在该时段存在档期冲突 | `40001` |
| `45002` | 目标摄影师资质未通过审核，禁止派单 | `40002` |
| `45003` | 当前订单或任务状态不允许执行该操作 | `40003` |
| `45000` | 其他明确的业务条件，例程设置 `MYSQL_ERRNO` 区分参数错误、资源不存在、越权 | `40000`、`40400`、`40300` |

所有业务 `SIGNAL` 同时设置与业务码相同的 `MYSQL_ERRNO` 以及可读的 `MESSAGE_TEXT`，供 PyMySQL 按异常编号取码。失败不保留任务、状态、评分或触发器日志的部分更新。派单调用后在同一连接消费过程结果并读取输出参数。

```sql
CALL sp_dispatch_photo_order(%s, %s, %s, @task_id);
SELECT @task_id AS task_id;
```

## 三类触发器

**打卡审核。** `trg_checkin_approved_heat` 为 `AFTER UPDATE ON checkins`。当 `OLD.audit_status <> 'APPROVED' AND NEW.audit_status = 'APPROVED'`，按 `NEW.ws_id` 精确找到一行 `work_spots`，分别将其 `spot_id` 对应的 `spots.checkin_count`、`work_id` 对应的 `works.heat_score` 各加 1。同地点在同作品中的多个场景也只记这次打卡一次。新打卡总以 `PENDING` 写入，统一审核只处理待审记录；已通过的打卡不能重新选场景、撤审或删除。已有热度沿用种子按明细计算的汇总，从下一次审核通过起增量维护。

**摄影师资质。** `trg_prevent_unverified_photographer` 为 `BEFORE INSERT ON dispatch_tasks`。按 `NEW.photographer_id` 读取摄影师核验状态，对已有档案只允许 `APPROVED`，其余状态抛 `45002`；不存在的档案按资源缺失处理。直接插入也执行此检查。派工单创建后摄影师归属固定。

**关键写操作审计。** MySQL 每个触发器只绑定一个表上的一个事件。下表 9 个 `AFTER` 触发器与上述 2 个触发器合计 11 个物理对象。每行变更对应一条日志。

| 表及 `record_id` 来源 | INSERT | UPDATE | DELETE |
| --- | --- | --- | --- |
| `photo_orders.order_id` | `trg_audit_photo_orders_insert` | `trg_audit_photo_orders_update` | `trg_audit_photo_orders_delete` |
| `spots.spot_id` | `trg_audit_spots_insert` | `trg_audit_spots_update` | `trg_audit_spots_delete` |
| `dispatch_tasks.task_id` | `trg_audit_dispatch_tasks_insert` | `trg_audit_dispatch_tasks_update` | `trg_audit_dispatch_tasks_delete` |

日志写入 `audit_logs(user_id,action_type,target_table,record_id,old_data_json,new_data_json,client_ip)`，时间使用表默认值。分别由 `OLD`、`NEW` 的真实列名与值构造 `JSON_OBJECT(...)` 行快照。INSERT 的旧快照与 DELETE 的新快照写 SQL `NULL`。UPDATE 保留变更前后两份完整快照；`action_type` 使用对应的大写枚举。触发器与基表变更同事务提交。

每次请求在实际执行写操作的连接上设置 `@app_user_id` 和 `@app_client_ip`，取自已认证身份与请求连接。未设置或匿名时写 SQL `NULL`。池连接归还前清空，两次请求间不继承身份。业务审核的驳回原因放入审核日志的 `new_data_json.reason`。对于订单和地标，由服务端在该审核语句的同一连接提供临时 `@app_review_reason`，触发器只在对应审核状态发生变化时写此键，语句结束清空。路线、打卡、摄影师审核由服务在同事务追加审核日志；每次评审只记录一次对应实体的审核事件。已有种子的旧日志可包含 `status` 等事件键，明细接口原样返回存储的 JSON。

## 路线里程与区域收入

**`fn_calc_route_distance_km(p_route_id BIGINT UNSIGNED) RETURNS DECIMAL(14,2)`。** 声明 `READS SQL DATA, NOT DETERMINISTIC`。取该路线的 `route_spots` 连接 `spots`，用 `LAG(lng)`、`LAG(lat)` 按 `step_order` 得前一站。相邻两站采用 Haversine 球面距离，角度转弧度，地球半径与现有坐标计算函数一致，取 6371 km。

```text
a = sin²((lat₂ − lat₁)/2) + cos(lat₁) × cos(lat₂) × sin²((lng₂ − lng₁)/2)
d = 2 × 6371 × asin(sqrt(min(1, max(0, a))))
total_distance_km = round(sum(d), 2)
```

各段用未舍入的值求和，最终按公里保留两位。路线存在且不足两站时值为 `0.00`；两站及以上，只要有一站缺坐标就返回 `NULL`，前端显示“坐标待补”。不存在的路线返回 `NULL`，单路线详情接口按资源缺失响应。

**`fn_region_total_revenue(p_region_id INT UNSIGNED) RETURNS DECIMAL(20,2)`。** 声明 `READS SQL DATA, NOT DETERMINISTIC`。若无该地区返回 `NULL`；有地区无合格订单时返回 `0.00`。课程项目用已派单及已完成订单预算之和估算营收，金额单位为元。库中 `photo_orders.budget` 表示约拍预算，收款流水未建模。函数返回全部历史收入，有日期参数的图表与导出复用同一聚合条件，再限定 `shoot_start_time`。

```sql
WITH RECURSIVE subtree(region_id) AS (
  SELECT region_id FROM regions WHERE region_id = p_region_id
  UNION ALL
  SELECT r.region_id FROM regions r JOIN subtree t ON r.parent_id = t.region_id
)
SELECT COALESCE(SUM(o.budget), 0.00)
FROM subtree t
JOIN spots s ON s.region_id = t.region_id
JOIN photo_orders o ON o.spot_id = s.spot_id
WHERE o.order_status IN ('DISPATCHED', 'COMPLETED');
```

函数在执行聚合前检查入口地区存在。此查询每笔订单只出现一次。

## 地区钻取与分析口径

**地区归属与钻取严禁依赖 `region_code` 前缀匹配，必须统一沿 `parent_id` 递归 CTE 追溯。** `regions.level` 的 1–4 依次表示国家、省级、市级、区县。Excel/XML 传入的区划代码只作单节点精确查找。面包屑从当前节点逐级向父节点连接并按根到叶排列。同城取路径上的三级市；只定位至都道府县的地标保留该精度。

- 钻取从 `parent_id IS NULL` 的各国开始。选择某节点后，以其直接子区为各分组的根，沿 `child.parent_id = parent.region_id` 向下展开，汇总每棵子树。直接挂在选中节点上的地标逐个返回，与子区并列；到叶节点时只返回该级直属地标。无数据的地区计数与收入补零。按当前筛选条件，上一级数字可由下一级行相加还原。
- 地标数以 `spot_id` 去重，打卡热度取对应 `checkin_count` 的和。订单按 `photo_orders.spot_id` 归属地标，单量按订单计数；预算营收及当地旅拍均价限 `DISPATCHED`、`COMPLETED`。无符合条件的订单时，均价为空。先将订单按地标聚合，再连接地标热度，避免同一地标的多笔订单放大打卡数。
- 区域对比的取景地密度取子树内地标数除以该子树末级行政单元数（子树中无子节点的行政区数量，可含根自身），单位为处/末级行政单元。近 12 个月的订单和收入按拍摄开始时间归月，缺月补零。
- 制作公司与城市的关联路径从订单走 `photo_orders.spot_id → spots.spot_id`，作品侧走 `work_spots.work_id → works.studio_id → studios.studio_id`，地理侧从 `spots.region_id` 向上追溯城市。先取该地标的不同作品，再在这些作品间均分每单的归因单量与营收，同作品在一处多次出镜只占一份。无关联作品、无制作公司或未定位城市时分别归入“未关联作品”“未知制作公司”“未定位城市”。桑基图按“制作公司 → 作品 → 城市”绘制，默认按分摊营收展示，分摊后汇总并舍入。切换打卡指标时，以过审打卡所选分镜的作品及地标归属公司和城市，一次打卡只计一次，按实拍日期筛选。
- 异常操作按业务时钟取 `HOUR(created_at) BETWEEN 2 AND 4 AND action_type IN ('UPDATE','DELETE')`，覆盖 02:00 至 04:59:59。日志查询保留 `old_data_json` 和 `new_data_json` 的原始结构，日报由审计聚合视图给出。
