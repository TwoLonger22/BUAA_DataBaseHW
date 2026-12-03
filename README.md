# 影视取景地档案库与旅拍派单平台

巡映（Seichi Atlas）使用 React、FastAPI 与 MySQL 提供影视取景地检索、巡礼路线、旅拍派单、统计报表和操作审计。作品与取景关系来自公开资料，国内取景地通过 Excel 导入，游客、摄影师、订单和访问日志使用模拟历史数据。数据库保存本地媒体的相对 URL，例如 `/media/frames/...`。

## 队友从这里开始

| 你要做什么 | 从哪里开始 |
| --- | --- |
| 在自己的电脑打开网站、排练、截图 | 按本页的「首次安装」和「启动网站」操作。源码、数据库和图片均随仓库下载 |
| 写系统设计报告、实现总结或做 PPT | 读[源码与实现说明](docs/源码与实现说明.md)。按指导书的五项要求查对应的页面、接口和 SQL，另有架构图、订单状态表、3NF 示例及索引实测 |
| 准备现场 pre | 读[逐项演示手册](docs/逐项演示手册.md)。每项列出用哪个账号、点哪个按钮、屏幕上要看到什么，末尾有 10 分钟排练安排 |
| 引用数据或附上证据 | [关系模式与范式](docs/关系模式.md) · [索引性能实验](docs/index_benchmark.md) · [接口清单](docs/openapi.yaml) · [Excel/XML 样本](scripts/samples/) |

### 首次安装

**1．下载整个仓库。** 在 [GitHub 项目页](https://github.com/TwoLonger22/BUAA_DataBaseHW) 点 **Code → Download ZIP**，解压后进入包含 `README.md`、`frontend/`、`backend/` 和 `handoff/` 的目录。会用 Git 的队友可以运行：

```bash
git clone https://github.com/TwoLonger22/BUAA_DataBaseHW.git
cd BUAA_DataBaseHW
```

原来已经克隆过的队友在自己的仓库根目录运行 `git pull --ff-only origin main` 即可更新源码和交接包。自己的数据库和已拍摄上传的文件保留在本地。

**2．准备运行环境。** 在演示电脑上安装并启动 MySQL Community Server，推荐本项目实测的 **MySQL 8.4**，准备好本机的 MySQL 管理员密码。安装 **Python 3.12** 和 **Node.js 22.12 或以上版本**（含 npm）。首次安装 Python 和前端依赖需要联网。PDF/Word 中的中文图表使用系统字体，macOS 可用苹方，Windows 可用微软雅黑，Linux 可安装 Noto CJK 或文泉驿。

**3．创建 Python 环境和本机配置。** 在仓库根目录打开终端。以下命令用于新下载的副本。

macOS / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
cp .env.example .env
```

Windows（命令提示符 cmd）：

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
copy .env.example .env
```

用文本编辑器打开根目录的 `.env`。在自己的电脑上演示，可按下列格式填写，用安装 MySQL 时设置的密码替换最后一行的占位文字，端口填本机 MySQL 实际使用的端口：

```dotenv
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=seichi_db
DB_USER=root
DB_PASSWORD="这里填本机的 MySQL 管理员密码"
```

管理员连接用于建库、安装例程和授权。网站启动后按用途使用六个单独的服务账号。若已有专用数据库维护账号，可沿用 `DB_USER` 与 `DB_PASSWORD`，另外通过 `DB_ADMIN_USER`、`DB_ADMIN_PASSWORD` 或 `DB_ADMIN_CONFIG` 指定管理员连接。`.env` 及自动生成的 `.env.backend` 均由本机保存。

**4．安装依赖并还原数据库和图片。** 在刚刚激活环境的终端中执行：

```bash
python -m pip install -r backend/requirements.txt
python -X utf8 -m scripts.restore_demo
npm --prefix frontend ci
```

看到“演示库与本地媒体已就绪”后即可启动。还原程序从 [handoff](handoff/) 读取 14 张基表的快照，安装 3 个视图、2 个存储过程、2 个函数和 11 个触发器，并将图片解压到 `media/`。每位队友都可以独立使用同一笔初始待派订单排练。程序只向空库导入；已经装好本项目的电脑从下一节启动即可。

| 随源码下载的文件 | 内容 |
| --- | --- |
| [seichi-demo.sql.gz](handoff/seichi-demo.sql.gz) | MySQL 建表及业务数据，14 张基表共 104,905 行，包括 99 部作品、1,537 个地标、12,000 笔订单、60,000 条模拟审计日志；保留四个演示账号 |
| [catalog-media.zip](handoff/catalog-media.zip) | 99 张封面、1,343 张分镜图 |
| [location-media.zip](handoff/location-media.zip) | 322 张地面实景及航拍图、素材说明和署名页；视频、音频目录留空 |

已有数据库的队友若只想补齐配图，在根目录运行 `python -m zipfile -e handoff/catalog-media.zip .` 和 `python -m zipfile -e handoff/location-media.zip .`。包内自带 `media/` 路径。

### 启动网站

保持 MySQL 服务开启。打开两个终端，工作目录都选仓库根目录。

**终端 A · 后端**　激活 Python 环境（macOS/Linux 用 `source .venv/bin/activate`，Windows cmd 用 `.venv\Scripts\activate.bat`），然后运行：

```bash
python -X utf8 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

**终端 B · 前端**：

```bash
npm --prefix frontend run dev
```

打开[巡映首页](http://127.0.0.1:5173/)。看到作品封面、地标数量，并能搜索「少年的你」，说明前端、数据库和本地媒体已经连通。右上角 **登录 / 注册 → 答辩快捷演示** 可切换游客、摄影师、管理员、审计员四种身份；登录以后点右上角角色名切换。结束演示时在两个终端分别按 Ctrl+C，下次只需启动 MySQL 并重开这两个服务。

| 遇到的现象 | 从哪里处理 |
| --- | --- |
| 还原时提示无法连接或 Access denied | 确认 MySQL 服务已启动，核对 `.env` 中的数据库端口、用户名和本机密码 |
| 提示目标库已有数据表 | 已完整安装时直接启动网站。首次导入意外中断时，在个人演示机选择新的空库名后重试，原库保留 |
| 首页能打开但没有作品，或快捷账号列表为空 | 打开 [FastAPI 接口页](http://127.0.0.1:8000/docs)，检查终端 A 和 MySQL；Vite 默认将 `/api` 与 `/media` 转到 8000 端口 |
| 有文字但图片打不开 | 查看仓库根目录的 `media/covers/` 和 `media/frames/`，按上面的两条解压命令恢复本地文件 |

接口参数和试用账号见[协作规范](docs/api_conventions.md)。巡礼地图按当前视野加载 OpenStreetMap 街道图块；断网时仍可展示本地东亚底图、取景地点、照片和路线。在线采集需要访问外部作品与地标接口。

## 页面与答辩入口

| 页面 | 可操作内容 |
| --- | --- |
| 巡礼探索 `/` | 搜索作品、地标与机位，筛选图钉，浏览精选原画与实景 |
| 检索和档案 `/search`、`/works/:id`、`/spots/:id` | 查作品分镜、拖动双图、上传实拍、点赞、提交地标、预约旅拍 |
| 路线与对比 `/routes`、`/compare` | 查看路线里程与站点地图、比较路线与地区、下载路线或巡礼清单 |
| 旅拍工作台 `/workspace` | 查公开摄影师名录，查看本人的打卡、预约、派工、成片和验收评分 |
| 运营调度 `/admin/operations` | 审核投稿与订单、检查档期并派单、实时采集、维护档案与导入导出 Excel/XML |
| 统计分析 `/admin/analytics` | 查看趋势、按行政区钻取、切换营收与打卡关联图、下载 PDF/Word |
| 安全审计 `/security/audit` | 查询凌晨异常与操作日志，对照变更前后的字段 |

### 答辩演示

右上角选择“登录 / 注册”，使用游客、摄影师、管理员或审计员的快捷按钮。按钮从演示账号接口读取用户名并调用正常登录接口。登录后点击右上角角色可切换身份。

1. 游客搜索“灌篮”，或从首页打开《你的名字。》的须贺神社机位，拖动原画与实景分界线。通过地标详情预约旅拍后进入个人订单。
2. 管理员打开统计分析，在区域表内沿“中国 → 重庆市 → 重庆市 → 渝中区”或“日本 → 千葉県 → 千葉市 → 美浜区”钻取，点击面包屑回到上一级。右上角可按日期下载 PDF 或 Word 报告。
3. 在运营调度筛选“待派单”，打开冲突演示订单并勾选“显示档期冲突摄影师”。选标有“与本单预约时段重叠”的陈岩会显示存储过程的 `40001` 提示，同一订单再选昵称“演示摄影师”的“档期可用”行。切到快捷摄影师账号，就能在“工作台 → 我的外拍任务”接这笔单。在本次种子库中，首笔演示单是 `#10009572`，拍摄时段为 2026-12-03 10:00–11:30。已派出的订单可在工作台继续履约。
4. 切换审计员，在“安全审计”按目标表 `photo_orders` 筛选，打开刚才订单的变更，可以并排查看从 `APPROVED_WAIT_DISPATCH` 到 `DISPATCHED` 的快照。

从第三阶段旧库升级的成员可运行下面的增量脚本，再部署最新数据库授权。交接快照已包含本次调整。初次执行全量灌库会自动运行这个脚本。脚本输出可演示的待派订单号，当前样本已派出后可再次运行。

```bash
python scripts/06_balance_cn_bookings.py
python -m backend.setup_db
```

本次数据分布按地标行政归属统计。营收为已派单与已完成订单的预算合计，数据来自模拟业务。

| 地区 | 取景地 | 过审打卡 | 常驻摄影师 | 旅拍单 | 派工单 | 预算营收（元） |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 中国 | 72 | 1,449 | 18 | 1,800 | 1,457 | 766,030 |
| 日本 | 1,465 | 13,351 | 102 | 10,200 | 8,043 | 4,136,670 |

### 前端构建与联调验收

```bash
# 仓库根目录
npm --prefix frontend run build
npm --prefix frontend run check:coverage
python -m pytest -q -s frontend/tests
```

前两个命令根据 [OpenAPI 契约](docs/openapi.yaml) 生成请求路径和响应类型，并检查各界面实际调用的操作。浏览器测试使用 Playwright、临时 MySQL 副本和独立的 FastAPI/Vite 端口，验证截图、两国钻取、冲突派单、文件下载和审计快照。macOS 可直接使用已安装的 Google Chrome，其他环境可在 `frontend/` 运行 `npx playwright install chromium`，或通过 `CHROME_BIN` 指定已有浏览器。需要第一阶段的数据库和本地媒体。

## 后端验收与压测

```bash
python -m pytest -q backend/tests
python db/benchmark_indexes.py
```

集成测试在同一 MySQL 实例创建独立库，复制 14 张基表，使用专属服务账号运行真实 HTTP 请求和数据库事务。结束后删除测试库和账号，并比对原库各表行数。测试使用与部署相同的管理连接。索引压测在只读事务中比较执行计划，结果写入[索引性能报告](docs/index_benchmark.md)。数据库对象的输入、输出和业务口径见[数据库契约](docs/db_routines_contract.md)。

## 开发用途 · 从公开资料重新建库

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

### 补齐作品与地标图片

从已有课程库恢复缺少的图片，在仓库根目录运行：

```bash
.venv/bin/python scripts/run_phase1.py --images-only
```

脚本根据作品版本、地标和机位标识下载本地素材，并将可解码的图片关联到对应记录。完整初始化也会运行这一步。国内影视海报、实景照片、影视分镜和日本国土地理院影像的出处保存在 `scripts/data/`。列表、地图弹窗和路线卡片共享同一地标的图片。地标详情会说明画面的来源类型；只有同时收录原画和地面实景时才提供对比拉杆。用户的历史打卡如未附照片，以文字记录展示。

[区划及国内取景资料](docs/行政区与国内取景资料.md) 和 [动画场景与照片来源](docs/动画场景与照片来源.md) 记录坐标口径、导入选项、照片作者和许可。真实档案与人工核验的地标可用于作品检索和地图定位。模拟订单中的季节波动及异常日志是查询、排班和统计演示样本。

原开发机使用仓库内的私有 MySQL 8.4.5 实例，端口为 33316。该机重启后可在仓库根目录运行下列命令，恢复原有服务。新安装的队友使用自己安装的 MySQL。

```bash
.mysql-local/server/bin/mysqld --defaults-file="$PWD/.mysql-local/my.cnf" --daemonize
.venv/bin/python scripts/run_phase1.py --verify-only
```
