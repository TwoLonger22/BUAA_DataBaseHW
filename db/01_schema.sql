-- MySQL 8.0.16 及以上执行 CHECK。外键默认 RESTRICT，已发生业务的档案由审核状态控制展示。
CREATE DATABASE IF NOT EXISTS seichi_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE seichi_db;
SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS roles (
  role_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  role_name VARCHAR(32) NOT NULL UNIQUE COMMENT '应用角色标识',
  permissions_desc VARCHAR(500) NOT NULL COMMENT '该角色可执行的操作',
  CONSTRAINT ck_role_name CHECK (role_name IN ('tourist','photographer','admin','auditor'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='角色及职责';

CREATE TABLE IF NOT EXISTS users (
  user_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(100) NOT NULL UNIQUE COMMENT '登录名',
  password_hash VARCHAR(255) NOT NULL COMMENT '带算法参数与盐的口令摘要',
  nickname VARCHAR(120) NOT NULL,
  phone VARCHAR(40), email VARCHAR(254),
  role_id INT UNSIGNED NOT NULL COMMENT '当前授权角色',
  audit_status ENUM('PENDING','APPROVED','REJECTED') NOT NULL DEFAULT 'PENDING',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_user_role FOREIGN KEY (role_id) REFERENCES roles(role_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='平台账号及注册审核';

CREATE TABLE IF NOT EXISTS regions (
  region_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  parent_id INT UNSIGNED COMMENT '根节点为空，其余引用直接上级',
  region_code VARCHAR(40) NOT NULL UNIQUE COMMENT '带国家上下文的唯一代码',
  region_name VARCHAR(160) NOT NULL,
  level TINYINT UNSIGNED NOT NULL COMMENT '1国家、2省级、3市级、4区县级',
  center_lng DECIMAL(10,7), center_lat DECIMAL(10,7),
  CONSTRAINT ck_region_level CHECK (level BETWEEN 1 AND 4),
  CONSTRAINT ck_region_center CHECK ((center_lng IS NULL) = (center_lat IS NULL)
    AND center_lng BETWEEN -180 AND 180 AND center_lat BETWEEN -90 AND 90),
  KEY ix_region_parent_level (parent_id,level),
  CONSTRAINT fk_region_parent FOREIGN KEY (parent_id) REFERENCES regions(region_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='中日行政区划层级与区域中心';

CREATE TABLE IF NOT EXISTS photographers (
  photographer_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT UNSIGNED NOT NULL UNIQUE COMMENT '每个摄影师账号最多一份签约档案',
  base_region_id INT UNSIGNED NOT NULL COMMENT '常驻城市',
  real_name VARCHAR(120) NOT NULL,
  id_card_no VARCHAR(48) COMMENT '演示数据只使用虚构编号',
  base_price DECIMAL(10,2) NOT NULL,
  style_tags VARCHAR(255), portfolio_url VARCHAR(1024),
  rating_avg DECIMAL(3,2) NOT NULL DEFAULT 5.00 COMMENT '已验收且有评分的平均分，暂无评分时为5',
  verify_status ENUM('PENDING','APPROVED','REJECTED') NOT NULL DEFAULT 'PENDING',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_ph_price CHECK (base_price >= 0),
  CONSTRAINT ck_ph_rating CHECK (rating_avg BETWEEN 1 AND 5),
  CONSTRAINT fk_ph_user FOREIGN KEY (user_id) REFERENCES users(user_id),
  CONSTRAINT fk_ph_region FOREIGN KEY (base_region_id) REFERENCES regions(region_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='摄影师签约及核验档案';

CREATE TABLE IF NOT EXISTS studios (
  studio_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  studio_name VARCHAR(200) NOT NULL UNIQUE,
  country VARCHAR(80), founded_year SMALLINT UNSIGNED, logo_url VARCHAR(1024)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='制作公司';

CREATE TABLE IF NOT EXISTS works (
  work_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  external_bgm_id BIGINT UNSIGNED UNIQUE COMMENT 'Bangumi条目ID，国内人工编目可为空',
  title VARCHAR(220) NOT NULL, original_title VARCHAR(220),
  work_type ENUM('ANIME','MOVIE','DRAMA') NOT NULL,
  studio_id INT UNSIGNED COMMENT '主要制作单位', director VARCHAR(255),
  release_date DATE, cover_url VARCHAR(1024) COMMENT '下载成功后的本地媒体路径',
  trailer_video_url VARCHAR(1024), ost_audio_url VARCHAR(1024), synopsis TEXT,
  heat_score INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '按审核通过的打卡汇总',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_work_title (title,work_type,original_title),
  FULLTEXT KEY ft_works (title,original_title,synopsis) WITH PARSER ngram,
  CONSTRAINT fk_work_studio FOREIGN KEY (studio_id) REFERENCES studios(studio_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='版本级影视作品目录';

CREATE TABLE IF NOT EXISTS spots (
  spot_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, spot_name VARCHAR(240) NOT NULL,
  region_id INT UNSIGNED NOT NULL, address VARCHAR(500),
  lng DECIMAL(10,7) COMMENT '现实地点经度，待核实可空',
  lat DECIMAL(10,7) COMMENT '现实地点纬度，与经度同时入库',
  open_hours VARCHAR(255), cover_img_url VARCHAR(1024),
  checkin_count INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '审核通过的打卡数',
  audit_status ENUM('PENDING','APPROVED','REJECTED') NOT NULL DEFAULT 'PENDING',
  submitter_id BIGINT UNSIGNED, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_spot_region_name (region_id,spot_name),
  CONSTRAINT ck_spot_coordinates CHECK ((lng IS NULL) = (lat IS NULL)
    AND lng BETWEEN -180 AND 180 AND lat BETWEEN -90 AND 90),
  FULLTEXT KEY ft_spots (spot_name,address) WITH PARSER ngram,
  CONSTRAINT fk_spot_region FOREIGN KEY (region_id) REFERENCES regions(region_id),
  CONSTRAINT fk_spot_user FOREIGN KEY (submitter_id) REFERENCES users(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='真实世界的拍摄或取景地标';

CREATE TABLE IF NOT EXISTS work_spots (
  ws_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  work_id BIGINT UNSIGNED NOT NULL, spot_id BIGINT UNSIGNED NOT NULL,
  episode_no VARCHAR(40) COMMENT '集编号，含特别篇', timestamp_sec INT UNSIGNED,
  anime_frame_url VARCHAR(1024) COMMENT '该场景截图的本地路径', camera_guide TEXT,
  is_featured TINYINT UNSIGNED NOT NULL DEFAULT 0,
  source_key VARCHAR(180) UNIQUE COMMENT '外部作品与场景的稳定联合标识',
  source_url VARCHAR(1024) COMMENT '取景关系的资料出处',
  CONSTRAINT ck_ws_featured CHECK (is_featured IN (0,1)),
  FULLTEXT KEY ft_scenes (camera_guide) WITH PARSER ngram,
  CONSTRAINT fk_ws_work FOREIGN KEY (work_id) REFERENCES works(work_id),
  CONSTRAINT fk_ws_spot FOREIGN KEY (spot_id) REFERENCES spots(spot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='作品场景和地标的对应关系，同地可以多次出镜';

CREATE TABLE IF NOT EXISTS routes (
  route_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, route_name VARCHAR(220) NOT NULL,
  region_id INT UNSIGNED NOT NULL COMMENT '路线的主要城市', creator_id BIGINT UNSIGNED NOT NULL,
  est_days DECIMAL(5,2), est_cost DECIMAL(10,2), description TEXT,
  audit_status ENUM('PENDING','APPROVED','REJECTED') NOT NULL DEFAULT 'PENDING',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_route_estimate CHECK (est_days > 0 AND est_cost >= 0),
  CONSTRAINT fk_route_region FOREIGN KEY (region_id) REFERENCES regions(region_id),
  CONSTRAINT fk_route_user FOREIGN KEY (creator_id) REFERENCES users(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='巡礼路线';

CREATE TABLE IF NOT EXISTS route_spots (
  route_id BIGINT UNSIGNED NOT NULL, spot_id BIGINT UNSIGNED NOT NULL,
  step_order SMALLINT UNSIGNED NOT NULL COMMENT '路线中的游览顺序，从1开始',
  stay_minutes SMALLINT UNSIGNED, transport_note VARCHAR(500),
  PRIMARY KEY (route_id,spot_id), UNIQUE KEY uq_route_step (route_id,step_order),
  CONSTRAINT ck_route_step CHECK (step_order > 0),
  CONSTRAINT fk_rs_route FOREIGN KEY (route_id) REFERENCES routes(route_id),
  CONSTRAINT fk_rs_spot FOREIGN KEY (spot_id) REFERENCES spots(spot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='路线内的有序停靠点';

CREATE TABLE IF NOT EXISTS checkins (
  checkin_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT UNSIGNED NOT NULL, ws_id BIGINT UNSIGNED NOT NULL COMMENT '打卡对应的影视场景',
  real_photo_url VARCHAR(1024), shoot_date DATE NOT NULL, comment TEXT, like_count INT UNSIGNED NOT NULL DEFAULT 0,
  audit_status ENUM('PENDING','APPROVED','REJECTED') NOT NULL DEFAULT 'PENDING',
  auditor_id BIGINT UNSIGNED, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_checkin_scene_review_time (ws_id,audit_status,created_at),
  CONSTRAINT fk_ci_user FOREIGN KEY (user_id) REFERENCES users(user_id),
  CONSTRAINT fk_ci_ws FOREIGN KEY (ws_id) REFERENCES work_spots(ws_id),
  CONSTRAINT fk_ci_auditor FOREIGN KEY (auditor_id) REFERENCES users(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='用户实景对照打卡';

CREATE TABLE IF NOT EXISTS photo_orders (
  order_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  customer_id BIGINT UNSIGNED NOT NULL, spot_id BIGINT UNSIGNED NOT NULL,
  shoot_start_time DATETIME NOT NULL, shoot_end_time DATETIME NOT NULL,
  budget DECIMAL(10,2) NOT NULL COMMENT '订单约拍预算', requirements TEXT,
  order_status ENUM('PENDING_AUDIT','APPROVED_WAIT_DISPATCH','DISPATCHED','COMPLETED','CANCELLED','REJECTED') NOT NULL DEFAULT 'PENDING_AUDIT',
  auditor_id BIGINT UNSIGNED, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_order_time CHECK (shoot_end_time > shoot_start_time),
  CONSTRAINT ck_order_budget CHECK (budget > 0),
  KEY ix_order_status_start (order_status,shoot_start_time),
  CONSTRAINT fk_order_customer FOREIGN KEY (customer_id) REFERENCES users(user_id),
  CONSTRAINT fk_order_spot FOREIGN KEY (spot_id) REFERENCES spots(spot_id),
  CONSTRAINT fk_order_auditor FOREIGN KEY (auditor_id) REFERENCES users(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='旅拍申请、审核及订单状态';

CREATE TABLE IF NOT EXISTS dispatch_tasks (
  task_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  order_id BIGINT UNSIGNED NOT NULL UNIQUE COMMENT '每笔订单对应一张派工单',
  photographer_id BIGINT UNSIGNED NOT NULL, dispatcher_id BIGINT UNSIGNED NOT NULL,
  task_status ENUM('ASSIGNED','SHOOTING','DELIVERED','ACCEPTED','CANCELLED') NOT NULL DEFAULT 'ASSIGNED',
  delivery_url VARCHAR(1024), customer_rating TINYINT UNSIGNED,
  dispatched_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, completed_at DATETIME,
  CONSTRAINT ck_task_score CHECK (customer_rating BETWEEN 1 AND 5),
  KEY ix_task_ph_status (photographer_id,task_status),
  CONSTRAINT fk_task_order FOREIGN KEY (order_id) REFERENCES photo_orders(order_id),
  CONSTRAINT fk_task_ph FOREIGN KEY (photographer_id) REFERENCES photographers(photographer_id),
  CONSTRAINT fk_task_user FOREIGN KEY (dispatcher_id) REFERENCES users(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='摄影师外拍、交片及验收';

CREATE TABLE IF NOT EXISTS audit_logs (
  log_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT UNSIGNED COMMENT '匿名访问时为空',
  action_type ENUM('LOGIN','QUERY','INSERT','UPDATE','DELETE','EXPORT') NOT NULL,
  target_table VARCHAR(64) NOT NULL, record_id BIGINT UNSIGNED COMMENT '目标记录，查询列表时可空',
  old_data_json JSON, new_data_json JSON, client_ip VARCHAR(45),
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_log_time_action (created_at,action_type),
  KEY ix_log_target_user_time (target_table,user_id,created_at),
  CONSTRAINT fk_log_user FOREIGN KEY (user_id) REFERENCES users(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='访问及操作日志，保留事件发生时的快照';

-- 索引对比：复制同一批数据至独立测试库，保留主键、唯一键与外键索引。
-- B-Tree 基线可在查询使用 IGNORE INDEX (ix_log_target_user_time) 后比较 EXPLAIN ANALYZE。
-- 全文检索以同一关键词的 LIKE 扫描为对照，并同时报告二者匹配语义与命中行数。
