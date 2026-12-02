# 影视取景地档案库与旅拍派单平台

MySQL 与 FastAPI 提供影视取景地检索、巡礼路线、旅拍派单、统计报表和操作审计。作品与取景关系来自公开资料，国内取景地通过 Excel 导入，游客、摄影师、订单和访问日志使用模拟历史数据。数据库保存本地媒体的相对 URL，例如 `/media/frames/...`。

本次本地实测数据量、媒体覆盖、业务样本分布和索引执行计划见 [第一阶段验收](docs/第一阶段验收.md)。

## 启动后端

在仓库根目录操作。已有第一阶段数据库和本地媒体的成员可直接安装后端依赖、部署数据库对象。

```bash
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python -m backend.setup_db
```

部署使用本机 `.mysql-local/root.cnf` 中的 MySQL 管理连接。其他机器可设置 `DB_ADMIN_CONFIG` 指向 MySQL 的 `[client]` 配置文件，或在 `.env` 中设置 `DB_ADMIN_USER`、`DB_ADMIN_PASSWORD`。该账号需能创建视图、例程、触发器、角色与服务用户，并授予相应权限。服务用户默认从 `localhost` 登录，远程连接可通过 `DB_SERVICE_HOST` 指定应用主机。安装程序保留业务数据，为六个连接池配置账号，并在已被 Git 忽略的 `.env.backend` 保存各池密码与 JWT 密钥。

以后启动服务只需一条命令。

```bash
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

打开 [Swagger UI](http://127.0.0.1:8000/docs)，也可读取 [OpenAPI JSON](http://127.0.0.1:8000/openapi.json)。登录接口返回的 `data.access_token` 可直接填入 Swagger 的 Authorize。前端使用 `/api/v1`，本地媒体从 `/media` 访问。接口分组、权限和试用账号见[协作规范](docs/api_conventions.md)。

PDF 和 Word 报告使用本机中文字体。macOS 可用苹方、华文黑体或宋体，Windows 可用微软雅黑或黑体，Linux 可安装 Noto CJK 或文泉驿。统计概览响应头 `X-Revenue-Basis` 说明收入按已派单与已完成订单的预算汇总。

### 验收与压测

```bash
python -m pytest -q backend/tests
python db/benchmark_indexes.py
```

集成测试在同一 MySQL 实例创建独立库，复制 14 张基表，使用专属服务账号运行真实 HTTP 请求和数据库事务。结束后删除测试库和账号，并比对原库各表行数。测试使用与部署相同的管理连接。索引压测在只读事务中比较执行计划，结果写入[索引性能报告](docs/index_benchmark.md)。数据库对象的输入、输出和业务口径见[数据库契约](docs/db_routines_contract.md)。

## 初始化第一阶段数据

需要 Python 3.10+、MySQL 8.0.16+（含 ngram 解析器）和一个能在课程数据库内建表、建索引及写入数据的账号。MySQL 8.0.16 起执行本项目的 CHECK 约束。连接已有服务器时，管理员可预先创建专用数据库与账号：

```sql
CREATE DATABASE IF NOT EXISTS seichi_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'seichi'@'localhost' IDENTIFIED BY '替换为本机自选密码';
GRANT ALL PRIVILEGES ON seichi_db.* TO 'seichi'@'localhost';
```

从仓库根目录运行：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r scripts/requirements.txt
cp .env.example .env
```

在本地 `.env` 中填写服务器地址、端口、数据库用户名和密码。默认库名为 `seichi_db`。数据库就绪后执行：

```bash
python scripts/run_phase1.py --crawl-limit 80
```

程序按顺序执行建表、角色及中日区划初始化、作品与图片采集、国内样本生成和入库、精选实景准备、模拟业务生成，最后输出逐表行数、外键完整性、派工冲突和三条查询的 EXPLAIN。首次运行的媒体下载需要联网；30 秒性能目标对应最后的批量业务造数及写入。程序将已成功获取的媒体保存在本地，再次运行可以复用。

| 命令 | 用途 |
| --- | --- |
| `python scripts/run_phase1.py --skip-crawl` | 保留已有外部作品，刷新国内样本、精选展示和业务样本 |
| `python scripts/run_phase1.py --verify-only` | 只读核验已灌入的数据库 |
| `python scripts/02_crawl_anitabi_bangumi.py --limit 3 --download-images` | 初始化角色与区域后，同步少量作品及媒体 |
| `python scripts/05_generate_mock_business_data.py` | 在已有地标和媒体的数据库中生成或补齐模拟业务 |

四个演示账号分别为 `demo_tourist`、`demo_photographer`、`demo_admin`、`demo_auditor`。初始演示密码统一为 `DemoSeichi2026!`，账号表中只存带盐摘要。数据库连接密码由每位成员自行设置。

## 数据与文件

- `db/01_schema.sql` 定义十四张 InnoDB 表、外键、CHECK、三个 ngram 全文索引与六个复合查询索引。[关系模式与范式](docs/关系模式.md) 说明候选键、函数依赖及统计口径。
- `scripts/data/` 保存区划数据、作品种子及来源资料。采集缓存放在 `scripts/cache/`。
- `scripts/samples/cn_spots_import.xlsx` 用作真实国内取景样本，`scripts/samples/routes_sample.xml` 用作路线导入示例。
- `media/covers/`、`frames/`、`real_photos/`、`videos/`、`audios/` 分别保存作品封面、动画画面、实景照片、视频和音频。参照 `media/MEDIA_CHECKLIST.md` 区分实景照片、待补素材和可用的视频音频文件名。

### 队友同步与离线演示

在仓库根目录打包，传给队友后在对方的仓库根目录解压。包内路径与数据库一致。不要把媒体包或本机的数据库密码提交到 Git。

```bash
tar -czf ../seichi-media.tar.gz media
# 队友在自己的仓库根目录执行
tar -xzf ../seichi-media.tar.gz
```

如需在另一台答辩机复现本次数据，可使用 MySQL 客户端导出、恢复同一份库。连接参数与各自机器的 .env 保持一致，命令会提示输入密码。先由管理员在目标机创建上述空库。

```bash
mysqldump -h 127.0.0.1 -P 3306 -u seichi -p --no-tablespaces --single-transaction --skip-triggers --ignore-table=seichi_db.v_public_photographers --ignore-table=seichi_db.v_photographer_my_tasks --ignore-table=seichi_db.v_security_audit_summary seichi_db > seichi.dump.sql
mysql -h 127.0.0.1 -P 3306 -u seichi -p seichi_db < seichi.dump.sql
python scripts/run_phase1.py --verify-only
python -m backend.setup_db
```

本次验收在 macOS 的独立 MySQL 8.4.5 实例运行，端口为 33316。当前工作副本的私有配置、服务程序和数据目录位于已忽略的 `.mysql-local/`；常规队友安装沿用上面的通用命令。本机重启后可从仓库根目录启动同一实例：

```bash
.mysql-local/server/bin/mysqld --defaults-file="$PWD/.mysql-local/my.cnf" --daemonize
.venv/bin/python scripts/run_phase1.py --verify-only
```

[区划及国内取景资料](docs/行政区与国内取景资料.md) 和 [动画场景与照片来源](docs/动画场景与照片来源.md) 记录坐标口径、导入选项、照片作者和许可。真实档案与人工核验的地标可用于作品检索和地图定位。模拟订单中的季节波动及异常日志是查询、排班和统计演示样本。
