# 巡映 · 影视取景地档案库与旅拍派单平台

巡映（Seichi Atlas）是基于 React、FastAPI 和 MySQL 的数据库课程设计项目。用户可以按影视作品查找真实取景地，对照分镜和实景规划路线，并预约旅拍。管理员负责内容审核与派单，摄影师通过工作台交付成片，审计员可查询操作记录与数据变更。

## 快速开始

### 1. 获取源码

```bash
git clone https://github.com/TwoLonger22/BUAA_DataBaseHW.git
cd BUAA_DataBaseHW
```

也可以[下载 ZIP](https://github.com/TwoLonger22/BUAA_DataBaseHW/archive/refs/heads/main.zip)，解压后进入包含 `frontend/`、`backend/` 和 `handoff/` 的项目根目录。

### 2. 配置环境

本项目使用 Python 3.12、Node.js 22.12+（含 npm）和 MySQL Community Server 8.4。先启动本机 MySQL 服务，再创建 Python 虚拟环境。

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
cp .env.example .env
```

**Windows（命令提示符）**

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
copy .env.example .env
```

编辑根目录的 `.env`，填写本机 MySQL 的端口、管理员账号和密码。安装程序需要创建数据库、例程、角色及服务账号的权限。

```dotenv
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=seichi_db
DB_USER=root
DB_PASSWORD="替换为本机 MySQL 密码"
```

### 3. 安装依赖并初始化数据

在已激活的虚拟环境中运行：

```bash
python -m pip install -r backend/requirements.txt
python -X utf8 -m scripts.restore_demo
npm --prefix frontend ci
```

首次安装使用空库。还原脚本从仓库读取数据库和配图，安装视图、存储过程、函数及触发器，将图片解压到 `media/`。六个应用服务账号的连接凭据写入本地 `.env.backend`。初始化完成后，日常使用只需启动服务。

### 4. 启动服务

在项目根目录打开两个终端。第一个终端使用已激活的 Python 环境运行后端：

```bash
python -X utf8 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

第二个终端运行前端：

```bash
npm --prefix frontend run dev
```

浏览器访问[巡映首页](http://127.0.0.1:5173/)或 [FastAPI 接口文档](http://127.0.0.1:8000/docs)。在首页右上角选择 **登录 / 注册 → 答辩快捷演示** 可按角色登录。四个演示账号共用初始密码 `DemoSeichi2026!`。

| 角色 | 账号 | 主要操作 |
| --- | --- | --- |
| 游客 | `demo_tourist` | 投稿、打卡、预约旅拍、验收评分 |
| 摄影师 | `demo_photographer` | 接受派工、开始拍摄、上传成片 |
| 管理员 | `demo_admin` | 审核内容与订单、派单、维护档案、导出报表 |
| 审计员 | `demo_auditor` | 查询访问日志、查看变更快照、分析异常操作 |

## 功能

| 模块 | 主要功能 | 页面入口 |
| --- | --- | --- |
| 数据管理 | 作品与地标维护、投稿审核、在线采集、Excel/XML 导入导出 | 运营调度 `/admin/operations` |
| 数据展示 | 多条件筛选、排序分页、全文检索、原画与实景对照、地图、路线比较与推荐 | 首页 `/`、检索 `/search`、路线 `/routes`、对比 `/compare` |
| 旅拍业务 | 预约、审核、档期冲突检查、派工、成片交付与评分 | 工作台 `/workspace`、运营调度 `/admin/operations` |
| 统计分析 | 订单与预算营收趋势、行政区逐级钻取、制作公司与作品及城市的关联分析、PDF/Word 报告 | 统计分析 `/admin/analytics` |
| 安全审计 | 注册与资质审核、角色授权、访问日志查询、数据变更追踪与凌晨异常分析 | 登录 / 注册、安全审计 `/security/audit` |

## 演示数据

快照含 **14 张基表、104,905 行记录和 1,764 张图片**。影视作品与取景地来自公开资料，订单、派工和审计历史为模拟数据。

| 文件 | 内容 |
| --- | --- |
| [seichi-demo.sql.gz](handoff/seichi-demo.sql.gz) | 表结构与业务数据，含 99 部作品、1,537 个地标、12,000 笔订单和 60,000 条审计日志 |
| [catalog-media.zip](handoff/catalog-media.zip) | 99 张作品封面、1,343 张分镜图 |
| [location-media.zip](handoff/location-media.zip) | 322 张地面实景及航拍图、素材说明和署名页 |

网站从本机读取档案、图片和路线。在线采集及 OpenStreetMap 街道图层需要网络，离线时地图使用项目附带的东亚底图。导出中文报告需要系统中文字体，例如苹方、微软雅黑或 Noto CJK。

<details>
<summary>中日地区数据分布</summary>

| 地区 | 取景地 | 过审打卡 | 常驻摄影师 | 旅拍单 | 派工单 | 预算营收（元） |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 中国 | 72 | 1,449 | 18 | 1,800 | 1,457 | 766,030 |
| 日本 | 1,465 | 13,351 | 102 | 10,200 | 8,043 | 4,136,670 |

地区按地标的行政归属统计。预算营收汇总已派单和已完成订单的预算。

</details>

## 开发与测试

| 目录 | 内容 |
| --- | --- |
| `frontend/` | React 与 TypeScript 页面、地图、工作台及浏览器测试 |
| `backend/` | FastAPI 接口、数据库部署及后端集成测试 |
| `db/` | 表、索引、视图、授权、存储过程、函数、触发器和索引压测脚本 |
| `scripts/` | 数据采集、清洗、模拟数据生成、快照恢复及导入样本 |
| `handoff/` | 可直接恢复的数据库快照与媒体归档 |
| `docs/` | 设计说明、接口契约、性能实验及操作手册 |

从项目根目录运行：

```bash
npm --prefix frontend run build
npm --prefix frontend run check:coverage
python -m pytest -q backend/tests
python -m pytest -q -s frontend/tests
```

集成测试使用独立的 MySQL 测试库。浏览器测试使用 Playwright，在 macOS 上可调用已安装的 Google Chrome；其他环境可在 `frontend/` 目录执行 `npx playwright install chromium` 或通过 `CHROME_BIN` 指定浏览器。

<details>
<summary>数据维护与索引实验</summary>

下列命令均在项目根目录和已激活的 Python 环境中运行。

使用独立数据库维护账号时，可通过 `DB_ADMIN_USER` 和 `DB_ADMIN_PASSWORD` 指定管理员连接，或通过 `DB_ADMIN_CONFIG` 指定 MySQL 的 `[client]` 配置文件。

| 用途 | 命令 |
| --- | --- |
| 核验现有数据的行数、外键及查询计划 | `python scripts/run_phase1.py --verify-only` |
| 从公开资料初始化开发库 | `python scripts/run_phase1.py --crawl-limit 80` |
| 恢复已有档案缺少的图片 | `python scripts/run_phase1.py --images-only` |
| 准备下一笔档期冲突演示订单 | `python scripts/06_balance_cn_bookings.py` |
| 在已有业务库部署数据库对象与授权 | `python -X utf8 -m backend.setup_db` |
| 复现索引执行计划与耗时比较 | `python db/benchmark_indexes.py` |

已有数据库如需单独还原媒体，可在项目根目录执行：

```bash
python -m zipfile -e handoff/catalog-media.zip .
python -m zipfile -e handoff/location-media.zip .
```

</details>

## 文档

- [源码与实现说明](docs/源码与实现说明.md) — 五大功能、系统架构、订单状态与关键 SQL 的实现。
- [逐项演示手册](docs/逐项演示手册.md) — 指导书各项要求对应的角色、操作步骤和预期结果。
- [关系模式与范式](docs/关系模式.md) · [数据库对象契约](docs/db_routines_contract.md) · [索引性能实验](docs/index_benchmark.md)
- [OpenAPI 接口定义](docs/openapi.yaml) · [接口约定](docs/api_conventions.md) · [Excel/XML 样本](scripts/samples/)
- [第一阶段数据验收](docs/第一阶段验收.md) · [行政区与取景资料](docs/行政区与国内取景资料.md) · [分镜与照片来源](docs/动画场景与照片来源.md)
