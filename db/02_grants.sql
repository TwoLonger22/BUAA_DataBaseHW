-- 在视图和例程安装后执行。服务账号按各自入口启用一个角色。
CREATE ROLE IF NOT EXISTS 'seichi_catalog', 'seichi_auth', 'seichi_tourist',
                          'seichi_photographer', 'seichi_admin', 'seichi_audit';

GRANT SELECT ON seichi_db.v_public_photographers TO 'seichi_catalog';
GRANT SELECT ON seichi_db.regions TO 'seichi_catalog';
GRANT SELECT ON seichi_db.studios TO 'seichi_catalog';
GRANT SELECT ON seichi_db.works TO 'seichi_catalog';
GRANT SELECT ON seichi_db.spots TO 'seichi_catalog';
GRANT SELECT ON seichi_db.work_spots TO 'seichi_catalog';
GRANT SELECT ON seichi_db.routes TO 'seichi_catalog';
GRANT SELECT ON seichi_db.route_spots TO 'seichi_catalog';
GRANT SELECT (checkin_id, user_id, ws_id, real_photo_url, shoot_date, comment, like_count, audit_status, created_at)
    ON seichi_db.checkins TO 'seichi_catalog';
GRANT SELECT (order_id, customer_id, spot_id, budget, order_status)
    ON seichi_db.photo_orders TO 'seichi_catalog';
GRANT SELECT (order_id, task_status, customer_rating) ON seichi_db.dispatch_tasks TO 'seichi_catalog';
GRANT EXECUTE ON FUNCTION seichi_db.fn_calc_route_distance_km TO 'seichi_catalog';

GRANT SELECT ON seichi_db.roles TO 'seichi_auth';
GRANT SELECT (user_id, username, password_hash, nickname, role_id, audit_status),
      INSERT (username, password_hash, nickname, phone, email, role_id, audit_status)
    ON seichi_db.users TO 'seichi_auth';
GRANT INSERT (user_id, base_region_id, real_name, id_card_no, base_price, style_tags, portfolio_url, verify_status)
    ON seichi_db.photographers TO 'seichi_auth';
GRANT SELECT (region_id, level) ON seichi_db.regions TO 'seichi_auth';

GRANT 'seichi_catalog' TO 'seichi_tourist', 'seichi_admin';
GRANT INSERT (spot_name, region_id, address, lng, lat, open_hours, audit_status, submitter_id)
    ON seichi_db.spots TO 'seichi_tourist';
GRANT INSERT (work_id, spot_id, camera_guide, source_url) ON seichi_db.work_spots TO 'seichi_tourist';
GRANT INSERT (user_id, ws_id, real_photo_url, shoot_date, comment, audit_status), UPDATE (like_count)
    ON seichi_db.checkins TO 'seichi_tourist';
GRANT INSERT (route_name, region_id, creator_id, est_days, est_cost, description, audit_status)
    ON seichi_db.routes TO 'seichi_tourist';
GRANT INSERT (route_id, spot_id, step_order, stay_minutes, transport_note)
    ON seichi_db.route_spots TO 'seichi_tourist';
GRANT SELECT, INSERT (customer_id, spot_id, shoot_start_time, shoot_end_time, budget, requirements, order_status),
      UPDATE (order_status) ON seichi_db.photo_orders TO 'seichi_tourist';
GRANT SELECT, UPDATE (task_status) ON seichi_db.dispatch_tasks TO 'seichi_tourist';
GRANT SELECT (photographer_id, rating_avg) ON seichi_db.photographers TO 'seichi_tourist';
GRANT EXECUTE ON PROCEDURE seichi_db.sp_complete_task_and_rate TO 'seichi_tourist';

GRANT SELECT ON seichi_db.v_photographer_my_tasks TO 'seichi_photographer';
GRANT SELECT (task_id, order_id, photographer_id, task_status, delivery_url),
      UPDATE (task_status, delivery_url) ON seichi_db.dispatch_tasks TO 'seichi_photographer';

GRANT SELECT, INSERT, UPDATE, DELETE ON seichi_db.works TO 'seichi_admin';
GRANT SELECT, INSERT, UPDATE, DELETE ON seichi_db.spots TO 'seichi_admin';
GRANT SELECT, INSERT, UPDATE ON seichi_db.studios TO 'seichi_admin';
GRANT SELECT, INSERT, UPDATE ON seichi_db.work_spots TO 'seichi_admin';
GRANT SELECT, INSERT, UPDATE ON seichi_db.routes TO 'seichi_admin';
GRANT SELECT, INSERT, DELETE ON seichi_db.route_spots TO 'seichi_admin';
GRANT SELECT, UPDATE (audit_status, auditor_id) ON seichi_db.checkins TO 'seichi_admin';
GRANT SELECT, UPDATE (order_status, auditor_id) ON seichi_db.photo_orders TO 'seichi_admin';
GRANT SELECT ON seichi_db.dispatch_tasks TO 'seichi_admin';
GRANT SELECT, UPDATE (verify_status) ON seichi_db.photographers TO 'seichi_admin';
GRANT SELECT (user_id, nickname, username, audit_status), UPDATE (audit_status)
    ON seichi_db.users TO 'seichi_admin';
GRANT EXECUTE ON PROCEDURE seichi_db.sp_dispatch_photo_order TO 'seichi_admin';

GRANT SELECT ON seichi_db.roles TO 'seichi_audit';
GRANT SELECT ON seichi_db.v_security_audit_summary TO 'seichi_audit';
GRANT SELECT ON seichi_db.audit_logs TO 'seichi_audit';
GRANT SELECT ON seichi_db.regions TO 'seichi_audit';
GRANT SELECT ON seichi_db.works TO 'seichi_audit';
GRANT SELECT ON seichi_db.spots TO 'seichi_audit';
GRANT SELECT (ws_id, spot_id, work_id) ON seichi_db.work_spots TO 'seichi_audit';
GRANT SELECT (studio_id, studio_name) ON seichi_db.studios TO 'seichi_audit';
GRANT SELECT (order_id, spot_id, order_status, shoot_start_time, budget) ON seichi_db.photo_orders TO 'seichi_audit';
GRANT SELECT (checkin_id, ws_id, shoot_date, audit_status) ON seichi_db.checkins TO 'seichi_audit';
GRANT SELECT (route_id, audit_status) ON seichi_db.routes TO 'seichi_audit';
GRANT SELECT (photographer_id, verify_status) ON seichi_db.photographers TO 'seichi_audit';
GRANT EXECUTE ON FUNCTION seichi_db.fn_region_total_revenue TO 'seichi_audit';
GRANT EXECUTE ON FUNCTION seichi_db.fn_calc_route_distance_km TO 'seichi_audit';

GRANT INSERT (user_id, client_ip, action_type, target_table, record_id, old_data_json, new_data_json)
    ON seichi_db.audit_logs TO 'seichi_auth', 'seichi_catalog', 'seichi_tourist',
                               'seichi_photographer', 'seichi_admin', 'seichi_audit';
