SET NAMES utf8mb4;
DELIMITER $$

DROP PROCEDURE IF EXISTS sp_dispatch_photo_order$$
CREATE PROCEDURE sp_dispatch_photo_order(
    IN p_order_id BIGINT UNSIGNED, IN p_photographer_id BIGINT UNSIGNED,
    IN p_dispatcher_id BIGINT UNSIGNED, OUT p_task_id BIGINT UNSIGNED
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_start, v_end DATETIME;
    DECLARE v_order_status, v_verify VARCHAR(32);
    DECLARE v_spot BIGINT UNSIGNED;
    DECLARE v_base, v_city INT UNSIGNED;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SET p_task_id = NULL;
    START TRANSACTION;
    SELECT order_status, spot_id, shoot_start_time, shoot_end_time
    INTO v_order_status, v_spot, v_start, v_end
    FROM photo_orders WHERE order_id = p_order_id FOR UPDATE;
    IF v_order_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MYSQL_ERRNO = 40400, MESSAGE_TEXT = '订单不存在';
    END IF;
    IF v_order_status <> 'APPROVED_WAIT_DISPATCH' THEN
        SIGNAL SQLSTATE '45003' SET MYSQL_ERRNO = 40003, MESSAGE_TEXT = '订单未处于待派单状态';
    END IF;

    SELECT verify_status, base_region_id INTO v_verify, v_base
    FROM photographers WHERE photographer_id = p_photographer_id FOR UPDATE;
    IF v_verify IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MYSQL_ERRNO = 40400, MESSAGE_TEXT = '摄影师不存在';
    END IF;
    IF v_verify <> 'APPROVED' THEN
        SIGNAL SQLSTATE '45002' SET MYSQL_ERRNO = 40002, MESSAGE_TEXT = '目标摄影师资质未通过审核';
    END IF;
    WITH RECURSIVE ancestors AS (
        SELECT r.region_id, r.parent_id, r.level
        FROM regions r JOIN spots s ON s.region_id = r.region_id WHERE s.spot_id = v_spot
        UNION ALL
        SELECT r.region_id, r.parent_id, r.level
        FROM regions r JOIN ancestors a ON r.region_id = a.parent_id
    )
    SELECT MAX(region_id) INTO v_city FROM ancestors WHERE level = 3;
    IF v_city IS NULL OR v_base <> v_city THEN
        SIGNAL SQLSTATE '45000' SET MYSQL_ERRNO = 40000, MESSAGE_TEXT = '请选择订单所在城市的摄影师';
    END IF;
    IF EXISTS (
        SELECT 1 FROM dispatch_tasks t JOIN photo_orders o ON o.order_id = t.order_id
        WHERE t.photographer_id = p_photographer_id AND t.task_status <> 'CANCELLED'
          AND o.shoot_start_time < v_end AND v_start < o.shoot_end_time
    ) THEN
        SIGNAL SQLSTATE '45001' SET MYSQL_ERRNO = 40001, MESSAGE_TEXT = '摄影师在该时段已有拍摄任务';
    END IF;

    INSERT INTO dispatch_tasks(order_id, photographer_id, dispatcher_id, task_status)
    VALUES (p_order_id, p_photographer_id, p_dispatcher_id, 'ASSIGNED');
    SET p_task_id = LAST_INSERT_ID();
    UPDATE photo_orders SET order_status = 'DISPATCHED' WHERE order_id = p_order_id;
    COMMIT;
END$$

DROP PROCEDURE IF EXISTS sp_complete_task_and_rate$$
CREATE PROCEDURE sp_complete_task_and_rate(IN p_task_id BIGINT UNSIGNED, IN p_rating TINYINT UNSIGNED)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_order, v_ph, v_customer, v_locked_ph BIGINT UNSIGNED;
    DECLARE v_order_status, v_task_status VARCHAR(32);
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;
    IF p_rating IS NULL OR p_rating NOT BETWEEN 1 AND 5 THEN
        SIGNAL SQLSTATE '45000' SET MYSQL_ERRNO = 40000, MESSAGE_TEXT = '评分须为 1 至 5';
    END IF;
    SELECT order_id, photographer_id INTO v_order, v_ph FROM dispatch_tasks WHERE task_id = p_task_id;
    IF v_order IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MYSQL_ERRNO = 40400, MESSAGE_TEXT = '任务不存在';
    END IF;
    SELECT order_status, customer_id INTO v_order_status, v_customer
    FROM photo_orders WHERE order_id = v_order FOR UPDATE;
    SELECT photographer_id INTO v_locked_ph FROM photographers WHERE photographer_id = v_ph FOR UPDATE;
    SELECT task_status INTO v_task_status FROM dispatch_tasks
    WHERE task_id = p_task_id AND order_id = v_order AND photographer_id = v_locked_ph FOR UPDATE;
    IF NOT (v_customer <=> @app_user_id) OR @app_user_id IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MYSQL_ERRNO = 40300, MESSAGE_TEXT = '仅预约人可以验收';
    END IF;
    IF v_task_status IS NULL OR v_task_status <> 'DELIVERED' OR v_order_status <> 'DISPATCHED' THEN
        SIGNAL SQLSTATE '45003' SET MYSQL_ERRNO = 40003, MESSAGE_TEXT = '任务或订单状态不允许验收';
    END IF;

    UPDATE dispatch_tasks SET task_status = 'ACCEPTED', customer_rating = p_rating,
           completed_at = CURRENT_TIMESTAMP WHERE task_id = p_task_id;
    UPDATE photo_orders SET order_status = 'COMPLETED' WHERE order_id = v_order;
    UPDATE photographers SET rating_avg = (
        SELECT COALESCE(ROUND(AVG(customer_rating), 2), 5.00)
        FROM dispatch_tasks WHERE photographer_id = v_ph AND task_status = 'ACCEPTED'
    ) WHERE photographer_id = v_ph;
    COMMIT;
END$$

DROP FUNCTION IF EXISTS fn_calc_route_distance_km$$
CREATE FUNCTION fn_calc_route_distance_km(p_route_id BIGINT UNSIGNED) RETURNS DECIMAL(14,2)
NOT DETERMINISTIC READS SQL DATA SQL SECURITY DEFINER
BEGIN
    DECLARE v_distance DECIMAL(14,2);
    IF NOT EXISTS (SELECT 1 FROM routes WHERE route_id = p_route_id) THEN
        RETURN NULL;
    END IF;
    WITH stations AS (
        SELECT s.lat, s.lng, LAG(s.lat) OVER w AS prev_lat, LAG(s.lng) OVER w AS prev_lng
        FROM route_spots rs JOIN spots s ON s.spot_id = rs.spot_id
        WHERE rs.route_id = p_route_id WINDOW w AS (ORDER BY rs.step_order)
    ), segments AS (
        SELECT lat, POW(SIN(RADIANS(lat - prev_lat) / 2), 2)
             + COS(RADIANS(lat)) * COS(RADIANS(prev_lat)) * POW(SIN(RADIANS(lng - prev_lng) / 2), 2) AS a
        FROM stations
    )
    SELECT CASE WHEN COUNT(*) < 2 THEN 0
                WHEN COUNT(lat) < COUNT(*) THEN NULL
                ELSE ROUND(SUM(12742 * ASIN(SQRT(LEAST(1, GREATEST(0, a))))), 2) END
    INTO v_distance FROM segments;
    RETURN v_distance;
END$$

DROP FUNCTION IF EXISTS fn_region_total_revenue$$
CREATE FUNCTION fn_region_total_revenue(p_region_id INT UNSIGNED) RETURNS DECIMAL(20,2)
NOT DETERMINISTIC READS SQL DATA SQL SECURITY DEFINER
BEGIN
    DECLARE v_total DECIMAL(20,2);
    IF NOT EXISTS (SELECT 1 FROM regions WHERE region_id = p_region_id) THEN
        RETURN NULL;
    END IF;
    WITH RECURSIVE subtree AS (
        SELECT region_id FROM regions WHERE region_id = p_region_id
        UNION ALL
        SELECT r.region_id FROM regions r JOIN subtree t ON r.parent_id = t.region_id
    )
    SELECT COALESCE(SUM(o.budget), 0) INTO v_total
    FROM subtree t JOIN spots s ON s.region_id = t.region_id
    JOIN photo_orders o ON o.spot_id = s.spot_id
    WHERE o.order_status IN ('DISPATCHED','COMPLETED');
    RETURN v_total;
END$$

DROP TRIGGER IF EXISTS trg_checkin_approved_heat$$
CREATE TRIGGER trg_checkin_approved_heat AFTER UPDATE ON checkins FOR EACH ROW
BEGIN
    IF OLD.audit_status <> 'APPROVED' AND NEW.audit_status = 'APPROVED' THEN
        UPDATE spots SET checkin_count = checkin_count + 1
        WHERE spot_id = (SELECT spot_id FROM work_spots WHERE ws_id = NEW.ws_id);
        UPDATE works SET heat_score = heat_score + 1
        WHERE work_id = (SELECT work_id FROM work_spots WHERE ws_id = NEW.ws_id);
    END IF;
END$$

DROP TRIGGER IF EXISTS trg_prevent_unverified_photographer$$
CREATE TRIGGER trg_prevent_unverified_photographer BEFORE INSERT ON dispatch_tasks FOR EACH ROW
BEGIN
    DECLARE v_verify VARCHAR(32);
    SELECT verify_status INTO v_verify FROM photographers WHERE photographer_id = NEW.photographer_id FOR SHARE;
    IF v_verify IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MYSQL_ERRNO = 40400, MESSAGE_TEXT = '摄影师不存在';
    ELSEIF v_verify <> 'APPROVED' THEN
        SIGNAL SQLSTATE '45002' SET MYSQL_ERRNO = 40002, MESSAGE_TEXT = '目标摄影师资质未通过审核';
    END IF;
END$$

DROP TRIGGER IF EXISTS trg_audit_photo_orders_insert$$
CREATE TRIGGER trg_audit_photo_orders_insert AFTER INSERT ON photo_orders FOR EACH ROW
BEGIN
    INSERT INTO audit_logs(user_id, client_ip, action_type, target_table, record_id, old_data_json, new_data_json)
    VALUES (@app_user_id, @app_client_ip, 'INSERT', 'photo_orders', NEW.order_id,
        NULL,
        JSON_OBJECT(
            'order_id', NEW.order_id,
            'customer_id', NEW.customer_id,
            'spot_id', NEW.spot_id,
            'shoot_start_time', NEW.shoot_start_time,
            'shoot_end_time', NEW.shoot_end_time,
            'budget', NEW.budget,
            'requirements', NEW.requirements,
            'order_status', NEW.order_status,
            'auditor_id', NEW.auditor_id,
            'created_at', NEW.created_at
        ));
END$$

DROP TRIGGER IF EXISTS trg_audit_photo_orders_update$$
CREATE TRIGGER trg_audit_photo_orders_update AFTER UPDATE ON photo_orders FOR EACH ROW
BEGIN
    DECLARE v_new JSON;
    SET v_new = JSON_OBJECT(
            'order_id', NEW.order_id,
            'customer_id', NEW.customer_id,
            'spot_id', NEW.spot_id,
            'shoot_start_time', NEW.shoot_start_time,
            'shoot_end_time', NEW.shoot_end_time,
            'budget', NEW.budget,
            'requirements', NEW.requirements,
            'order_status', NEW.order_status,
            'auditor_id', NEW.auditor_id,
            'created_at', NEW.created_at
        );
    IF @app_review_reason IS NOT NULL AND OLD.order_status <> NEW.order_status THEN
        SET v_new = JSON_SET(v_new, '$.reason', @app_review_reason);
    END IF;
    INSERT INTO audit_logs(user_id, client_ip, action_type, target_table, record_id, old_data_json, new_data_json)
    VALUES (@app_user_id, @app_client_ip, 'UPDATE', 'photo_orders', NEW.order_id,
        JSON_OBJECT(
            'order_id', OLD.order_id,
            'customer_id', OLD.customer_id,
            'spot_id', OLD.spot_id,
            'shoot_start_time', OLD.shoot_start_time,
            'shoot_end_time', OLD.shoot_end_time,
            'budget', OLD.budget,
            'requirements', OLD.requirements,
            'order_status', OLD.order_status,
            'auditor_id', OLD.auditor_id,
            'created_at', OLD.created_at
        ),
        v_new);
END$$

DROP TRIGGER IF EXISTS trg_audit_photo_orders_delete$$
CREATE TRIGGER trg_audit_photo_orders_delete AFTER DELETE ON photo_orders FOR EACH ROW
BEGIN
    INSERT INTO audit_logs(user_id, client_ip, action_type, target_table, record_id, old_data_json, new_data_json)
    VALUES (@app_user_id, @app_client_ip, 'DELETE', 'photo_orders', OLD.order_id,
        JSON_OBJECT(
            'order_id', OLD.order_id,
            'customer_id', OLD.customer_id,
            'spot_id', OLD.spot_id,
            'shoot_start_time', OLD.shoot_start_time,
            'shoot_end_time', OLD.shoot_end_time,
            'budget', OLD.budget,
            'requirements', OLD.requirements,
            'order_status', OLD.order_status,
            'auditor_id', OLD.auditor_id,
            'created_at', OLD.created_at
        ),
        NULL);
END$$

DROP TRIGGER IF EXISTS trg_audit_spots_insert$$
CREATE TRIGGER trg_audit_spots_insert AFTER INSERT ON spots FOR EACH ROW
BEGIN
    INSERT INTO audit_logs(user_id, client_ip, action_type, target_table, record_id, old_data_json, new_data_json)
    VALUES (@app_user_id, @app_client_ip, 'INSERT', 'spots', NEW.spot_id,
        NULL,
        JSON_OBJECT(
            'spot_id', NEW.spot_id,
            'spot_name', NEW.spot_name,
            'region_id', NEW.region_id,
            'address', NEW.address,
            'lng', NEW.lng,
            'lat', NEW.lat,
            'open_hours', NEW.open_hours,
            'cover_img_url', NEW.cover_img_url,
            'checkin_count', NEW.checkin_count,
            'audit_status', NEW.audit_status,
            'submitter_id', NEW.submitter_id,
            'created_at', NEW.created_at
        ));
END$$

DROP TRIGGER IF EXISTS trg_audit_spots_update$$
CREATE TRIGGER trg_audit_spots_update AFTER UPDATE ON spots FOR EACH ROW
BEGIN
    DECLARE v_new JSON;
    SET v_new = JSON_OBJECT(
            'spot_id', NEW.spot_id,
            'spot_name', NEW.spot_name,
            'region_id', NEW.region_id,
            'address', NEW.address,
            'lng', NEW.lng,
            'lat', NEW.lat,
            'open_hours', NEW.open_hours,
            'cover_img_url', NEW.cover_img_url,
            'checkin_count', NEW.checkin_count,
            'audit_status', NEW.audit_status,
            'submitter_id', NEW.submitter_id,
            'created_at', NEW.created_at
        );
    IF @app_review_reason IS NOT NULL AND OLD.audit_status <> NEW.audit_status THEN
        SET v_new = JSON_SET(v_new, '$.reason', @app_review_reason);
    END IF;
    INSERT INTO audit_logs(user_id, client_ip, action_type, target_table, record_id, old_data_json, new_data_json)
    VALUES (@app_user_id, @app_client_ip, 'UPDATE', 'spots', NEW.spot_id,
        JSON_OBJECT(
            'spot_id', OLD.spot_id,
            'spot_name', OLD.spot_name,
            'region_id', OLD.region_id,
            'address', OLD.address,
            'lng', OLD.lng,
            'lat', OLD.lat,
            'open_hours', OLD.open_hours,
            'cover_img_url', OLD.cover_img_url,
            'checkin_count', OLD.checkin_count,
            'audit_status', OLD.audit_status,
            'submitter_id', OLD.submitter_id,
            'created_at', OLD.created_at
        ),
        v_new);
END$$

DROP TRIGGER IF EXISTS trg_audit_spots_delete$$
CREATE TRIGGER trg_audit_spots_delete AFTER DELETE ON spots FOR EACH ROW
BEGIN
    INSERT INTO audit_logs(user_id, client_ip, action_type, target_table, record_id, old_data_json, new_data_json)
    VALUES (@app_user_id, @app_client_ip, 'DELETE', 'spots', OLD.spot_id,
        JSON_OBJECT(
            'spot_id', OLD.spot_id,
            'spot_name', OLD.spot_name,
            'region_id', OLD.region_id,
            'address', OLD.address,
            'lng', OLD.lng,
            'lat', OLD.lat,
            'open_hours', OLD.open_hours,
            'cover_img_url', OLD.cover_img_url,
            'checkin_count', OLD.checkin_count,
            'audit_status', OLD.audit_status,
            'submitter_id', OLD.submitter_id,
            'created_at', OLD.created_at
        ),
        NULL);
END$$

DROP TRIGGER IF EXISTS trg_audit_dispatch_tasks_insert$$
CREATE TRIGGER trg_audit_dispatch_tasks_insert AFTER INSERT ON dispatch_tasks FOR EACH ROW
BEGIN
    INSERT INTO audit_logs(user_id, client_ip, action_type, target_table, record_id, old_data_json, new_data_json)
    VALUES (@app_user_id, @app_client_ip, 'INSERT', 'dispatch_tasks', NEW.task_id,
        NULL,
        JSON_OBJECT(
            'task_id', NEW.task_id,
            'order_id', NEW.order_id,
            'photographer_id', NEW.photographer_id,
            'dispatcher_id', NEW.dispatcher_id,
            'task_status', NEW.task_status,
            'delivery_url', NEW.delivery_url,
            'customer_rating', NEW.customer_rating,
            'dispatched_at', NEW.dispatched_at,
            'completed_at', NEW.completed_at
        ));
END$$

DROP TRIGGER IF EXISTS trg_audit_dispatch_tasks_update$$
CREATE TRIGGER trg_audit_dispatch_tasks_update AFTER UPDATE ON dispatch_tasks FOR EACH ROW
BEGIN
    INSERT INTO audit_logs(user_id, client_ip, action_type, target_table, record_id, old_data_json, new_data_json)
    VALUES (@app_user_id, @app_client_ip, 'UPDATE', 'dispatch_tasks', NEW.task_id,
        JSON_OBJECT(
            'task_id', OLD.task_id,
            'order_id', OLD.order_id,
            'photographer_id', OLD.photographer_id,
            'dispatcher_id', OLD.dispatcher_id,
            'task_status', OLD.task_status,
            'delivery_url', OLD.delivery_url,
            'customer_rating', OLD.customer_rating,
            'dispatched_at', OLD.dispatched_at,
            'completed_at', OLD.completed_at
        ),
        JSON_OBJECT(
            'task_id', NEW.task_id,
            'order_id', NEW.order_id,
            'photographer_id', NEW.photographer_id,
            'dispatcher_id', NEW.dispatcher_id,
            'task_status', NEW.task_status,
            'delivery_url', NEW.delivery_url,
            'customer_rating', NEW.customer_rating,
            'dispatched_at', NEW.dispatched_at,
            'completed_at', NEW.completed_at
        ));
END$$

DROP TRIGGER IF EXISTS trg_audit_dispatch_tasks_delete$$
CREATE TRIGGER trg_audit_dispatch_tasks_delete AFTER DELETE ON dispatch_tasks FOR EACH ROW
BEGIN
    INSERT INTO audit_logs(user_id, client_ip, action_type, target_table, record_id, old_data_json, new_data_json)
    VALUES (@app_user_id, @app_client_ip, 'DELETE', 'dispatch_tasks', OLD.task_id,
        JSON_OBJECT(
            'task_id', OLD.task_id,
            'order_id', OLD.order_id,
            'photographer_id', OLD.photographer_id,
            'dispatcher_id', OLD.dispatcher_id,
            'task_status', OLD.task_status,
            'delivery_url', OLD.delivery_url,
            'customer_rating', OLD.customer_rating,
            'dispatched_at', OLD.dispatched_at,
            'completed_at', OLD.completed_at
        ),
        NULL);
END$$

DELIMITER ;
