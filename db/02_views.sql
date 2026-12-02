SET NAMES utf8mb4;

DROP VIEW IF EXISTS v_public_photographers;
CREATE SQL SECURITY DEFINER VIEW v_public_photographers AS
SELECT p.photographer_id, u.nickname, p.base_region_id, p.base_price,
       p.style_tags, p.portfolio_url, p.rating_avg
FROM photographers p JOIN users u ON u.user_id = p.user_id
WHERE p.verify_status = 'APPROVED' AND u.audit_status = 'APPROVED';

DROP VIEW IF EXISTS v_photographer_my_tasks;
CREATE SQL SECURITY DEFINER VIEW v_photographer_my_tasks AS
SELECT p.user_id AS photographer_user_id,
       t.task_id, t.order_id, t.photographer_id, t.task_status, t.delivery_url,
       t.customer_rating, t.dispatched_at, t.completed_at,
       s.spot_id, s.spot_name, o.shoot_start_time, o.shoot_end_time,
       o.budget, o.requirements, o.order_status
FROM dispatch_tasks t
JOIN photographers p ON p.photographer_id = t.photographer_id
JOIN photo_orders o ON o.order_id = t.order_id
JOIN spots s ON s.spot_id = o.spot_id;

DROP VIEW IF EXISTS v_security_audit_summary;
CREATE SQL SECURITY DEFINER VIEW v_security_audit_summary AS
SELECT DATE(created_at) AS log_date, target_table, action_type, COUNT(*) AS event_count
FROM audit_logs
GROUP BY DATE(created_at), target_table, action_type;
