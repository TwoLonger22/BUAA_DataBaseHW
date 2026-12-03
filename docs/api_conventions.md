# 前后端接口协作规范

FastAPI 与前端共享一份 [OpenAPI 3.0.3 契约](openapi.yaml)。React / TypeScript 使用接口的 `operationId` 对接请求函数；Vue 3 可使用同一份规范。接口按 8 组编排，共 53 项。各页的调用入口见末尾映射表。

## 请求、响应与下载

| 项目 | 约定 |
| --- | --- |
| 地址与格式 | 同源根地址，前缀 `/api/v1`。JSON 对象的键、路径参数、查询参数均用 `snake_case`。普通请求用 `application/json`，上传文件用 `multipart/form-data`，由浏览器设置带 boundary 的请求头。 |
| 时间 | API 的时间戳统一 RFC3339，例 `2026-12-03T10:30:00+08:00`。服务端将带偏移的输入换算为北京时间，MySQL `DATETIME` 按北京时间保存，输出带 `+08:00`。上映日、实拍日期等 `DATE` 字段只传 `YYYY-MM-DD`。 |
| 编号与数量 | 本项目的主外键在 JSON 中使用整数。区划代码用字符串，可含 `JP-` 或 `CITY-`。金额、评分、里程用 JSON 数字，金额单位元、里程单位公里。 |
| 分页 | `page` 从 1 起，`page_size` 默认 20、范围 1–100。`total` 为应用过滤和权限条件后的总条数；空页仍返回 200 和空 `items`。相同排序值用主键稳定排序。排序字段及可选值见对应操作。 |
| 媒体 | 后端将仓库 `media/` 挂载在 `/media`。前端原样使用库中的站内路径，如 `/media/covers/bgm-160209.jpg`。`NULL` 序列化为 `null`，缺失的播放器或对比侧按数据隐藏，单侧有图仍可展示。`source_url` 是出处链接。 |
| 字段映射 | 路径 ID 为正整数。域对象字段沿用建表字段，`type` 是作品列表过滤参数，对应 `works.work_type`。`region_path`、`total_distance_km` 和图表指标由服务端计算。 |

成功示例（查询第 2 页，该页为空）：

```json
{"code":0,"message":"ok","data":{"items":[],"total":3,"page":2,"page_size":20}}
```

列表、详情和写入结果都在 `data` 中。客户端先按 HTTP 状态分支，失败时读取业务 `code` 和 `message`。创建成功通常用 201，其余成功状态见各操作。后端将 FastAPI 的请求校验错误统一映射为 HTTP 400 / `40000`。

导出成功时使用原始字节流，前端按 Blob 下载，文件名从 `Content-Disposition: attachment` 的 `filename` 或 `filename*` 读取。导出失败仍返回 JSON 错误壳。服务端按操作设置下列 MIME。

| 内容 | Content-Type |
| --- | --- |
| Excel 巡礼清单 | `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` |
| 路线或作品 XML | `application/xml` |
| PDF 分析报告 | `application/pdf` |
| Word 分析报告（.docx） | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` |

接口 Mock 直接使用 OpenAPI 成功响应下 `content.application/json.example` 中的完整对象。例中的 ID、计数、金额是联调样例；实时页面以接口返回为准。文件接口可用样本测试导入，报告下载按上述 MIME 接收。

## 登录、演示账号与权限

登录成功后将 `data.access_token` 放在后续请求的 `Authorization: Bearer <token>` 中。`GET /auth/me` 返回当前账号和 `role_name`。服务端从已验证身份取得操作人，`/me` 路径限定本人记录，摄影师接口还通过 `photographers.user_id` 定位其档案。游客注册后可登录，摄影师注册同时创建待审账号和资质，管理员审核通过后可登录。

| 快捷入口 | 用户名 | 初始演示密码 | `role_name` |
| --- | --- | --- | --- |
| 游客 | `demo_tourist` | `DemoSeichi2026!` | `tourist` |
| 摄影师 | `demo_photographer` | `DemoSeichi2026!` | `photographer` |
| 管理员 | `demo_admin` | `DemoSeichi2026!` | `admin` |
| 安全审计员 | `demo_auditor` | `DemoSeichi2026!` | `auditor` |

一键体验从 `GET /auth/demo-accounts` 取角色与用户名，用表中的初始演示密码填入登录表单，再调用正常登录接口。四个账号来自 [角色与区划种子脚本](../scripts/01_seed_roles_and_regions.py)。

✓ 表示允许，— 表示无权限。公开浏览限公开档案，打卡、路线与地标须已通过审核。表中“游客”列指登录后的 `tourist`。OpenAPI 各操作的 `x-roles` 列出同一规则，`anon` 代表未登录访问。

| 分组与操作 | 未登录 | 游客 | 摄影师 | 管理员 | 审计员 |
| --- | :---: | :---: | :---: | :---: | :---: |
| Auth · 注册、登录、演示账号 | ✓ | ✓ | ✓ | ✓ | ✓ |
| Auth · 当前账号 | — | 本人 | 本人 | 本人 | 本人 |
| Explore · 首页、地图、作品与地标、搜索 | ✓ | ✓ | ✓ | ✓ | ✓ |
| Explore · 推荐 | 带作品或地标 | ✓ | ✓ | ✓ | ✓ |
| Routes & Compare · 浏览、对比、Excel/XML 导出 | ✓ | ✓ | ✓ | ✓ | ✓ |
| Routes & Compare · 提交路线 | — | ✓ | — | — | — |
| Routes & Compare · Excel/XML 导入 | — | — | — | ✓ | — |
| Checkins & Submissions · 投稿、打卡、点赞、个人打卡 | — | ✓ | — | — | — |
| Orders & Dispatch · 过审摄影师名录 | ✓ | ✓ | ✓ | ✓ | ✓ |
| Orders & Dispatch · 预约、个人订单、取消、验收评分 | — | 本人 | — | — | — |
| Orders & Dispatch · 查任务、开拍、交付 | — | — | 本人 | — | — |
| Orders & Dispatch · 订单队列、审核、候选、派单 | — | — | — | ✓ | — |
| Admin CRUD, Audit Queue & Live Crawl · 行政区划树 | ✓ | ✓ | ✓ | ✓ | ✓ |
| Admin CRUD, Audit Queue & Live Crawl · 队列、审核、采集、档案写操作 | — | — | — | ✓ | — |
| Analytics & Reports · KPI、下钻、关联分析、报告导出 | — | — | — | ✓ | ✓ |
| Security Audit · 角色、日志、统计 | — | — | — | ✓ | ✓ |

## 业务错误

| HTTP | code | 前端提示及处理 |
| ---: | ---: | --- |
| 400 | 40000 | 参数校验失败，请检查输入。重绘对应表单项。 |
| 409 | 40001 | 摄影师在该时段已有拍摄任务，请重新选择。保留订单并刷新可派候选。 |
| 409 | 40002 | 目标摄影师尚未通过资质审核，无法派单。 |
| 409 | 40003 | 当前状态不允许该操作，请刷新后查看。适用于订单、审核和履约流转。 |
| 400 | 40004 | 文件导入格式错误，请按模板修正。可定位的错误在 `data.failed` 展示。 |
| 401 | 40100 | 请登录或重新登录。登录时凭证错误提示“用户名或密码有误”。 |
| 403 | 40300 | 当前账号无权访问该功能或记录。待审账号登录时提示审核状态。 |
| 404 | 40400 | 所请求的资源不存在。 |
| 409 | 40900 | 用户名、作品版本或同区地标已存在，请检查重复记录。 |
| 409 | 40901 | 记录仍被其他数据引用，无法删除。保留当前档案。 |
| 502 | 50001 | 外部采集源请求失败或超时，请稍后重试。 |

错误示例：

```json
{"code":40001,"message":"摄影师在该时段已有拍摄任务，请重新选择。","data":null}
```

派单和验收由数据库事务裁定。候选列表反映查询时的档期，提交派单时再查一次。回滚返回业务错误后，界面保留原订单状态。开启 `include_conflicted=true` 可查看档期重叠的摄影师。`conflict_windows` 按拍摄开始时间列出与本单重叠的每个已约时段。

## 数据对接

- **作品、场景与地标**。`work_id` 标识作品，`spot_id` 标识现实地标，`ws_id` 标识该作品在该地标的一次出镜。地图按地标去重，打卡引用 `ws_id`，预约引用 `spot_id`。`is_featured` 存在 `work_spots` 上。公开摄影师卡片只使用游客外模式允许的字段。
- **地区与统计**。树根为国家，随后是省级、市级、区县级。筛选、同城和下钻都沿 `regions.parent_id` 遍历。区划代码只做精确键查找。按拍摄开始时间归属月份；“旅拍营收”指 `DISPATCHED` 与 `COMPLETED` 订单的 `budget` 合计。涉及已打卡、订单及多作品共址时，汇总口径见[数据库契约](db_routines_contract.md)。
- **旅拍好评率**。路线按所含站点统计，地区按整个行政子树统计。`positive_rating_rate` 为已验收且有游客评分的任务中 4–5 星所占百分比，保留两位小数。没有评分时返回 `null`。
- **文件交换**。Excel 上传使用 [12 列取景地模板](../scripts/samples/cn_spots_import.xlsx)，下载的巡礼清单为 8 列展示表。路线 XML 使用 [标准路线样本](../scripts/samples/routes_sample.xml) 的节点和属性，导出的路线档案可再次导入。导入按文件提交事务，任一行错误则回滚，操作人取当前管理员。
- **现场采集**。按 `subject_id` 请求两站，复用 `sync_subject` 的解析逻辑、`download_media` 的文件命名及 `source_key` 的去重规则。在线入口须取得本次必需请求的成功或失败结果，区分“成功返回零个地标”和“请求失败”。离线初始化的 `import_subject` 会直接将新地标写成 `APPROVED`，在线写入时须改为 `PENDING` 并保留已有地标的审核状态。审核对象是地标，分镜随所属地标公开，作品元数据单独编目。

## 七个页面与 53 个操作

路径省略统一前缀 `/api/v1`。同一页面中的标签页、详情抽屉和登录弹窗共用该页面的路由与身份。

| 页面 | 用户动作 | 对应接口 |
| --- | --- | --- |
| 1 · 探索首页与地图 | 浏览轮播、拖动地图、按区划和作品检索 | `GET /explore/home`、`GET /explore/map-points`、`GET /regions/tree`、`GET /works`、`GET /spots`、`GET /search` |
| 1 · 登录弹窗 | 注册、快捷填入、登录、恢复身份 | `POST /auth/register`、`GET /auth/demo-accounts`、`POST /auth/login`、`GET /auth/me` |
| 2 · 作品与地标详情 | 看分镜和实拍、播放影音、看推荐；投稿、打卡、点赞 | `GET /works/{work_id}`、`GET /spots/{spot_id}`、`GET /recommendations`、`POST /spots/submit`、`POST /checkins`、`POST /checkins/{checkin_id}/like` |
| 3 · 巡礼路线与横向对比 | 查路线和站序、提交路线、比较城市及路线、下载巡礼档案 | `GET /routes`、`GET /routes/{route_id}`、`POST /routes`、`POST /compare/routes`、`POST /compare/regions`、`GET /data/export/excel`、`GET /data/export/xml` |
| 4 · 个人与旅拍工作台（游客） | 查看打卡审核、选摄影师参考报价、预约、跟单、取消或验收评分 | `GET /me/checkins`、`GET /photographers`、`POST /orders`、`GET /me/orders`、`POST /orders/{order_id}/cancel`、`POST /tasks/{task_id}/accept-and-rate` |
| 4 · 个人与旅拍工作台（摄影师） | 查看本人任务、开拍、交付成片 | `GET /photographer/tasks`、`PATCH /photographer/tasks/{task_id}/status`、`POST /photographer/tasks/{task_id}/deliver` |
| 5 · 管理后台（审核与调度） | 处理投稿/资质、审核预约、选摄影师、执行派单 | `GET /admin/audit-queue`、`POST /admin/audit/{entity_type}/{entity_id}`、`GET /admin/orders`、`POST /admin/orders/{order_id}/audit`、`GET /admin/orders/{order_id}/candidate-photographers`、`POST /admin/orders/{order_id}/dispatch` |
| 5 · 管理后台（档案管理） | 检索现有档案、编辑/删除、在线采集、批量导入 | `GET /works`、`GET /spots`、`POST /admin/works`、`PUT /admin/works/{work_id}`、`DELETE /admin/works/{work_id}`、`PUT /admin/spots/{spot_id}`、`DELETE /admin/spots/{spot_id}`、`POST /admin/crawl/bangumi`、`POST /data/import/excel`、`POST /data/import/xml` |
| 6 · 统计分析与报表 | 看 KPI 与趋势、点击区划下钻、看桑基图与排行、下载报告 | `GET /analytics/overview`、`GET /analytics/drilldown`、`GET /analytics/associations`、`GET /analytics/export` |
| 7 · 安全审计 | 查角色、筛选日志、对比旧/新 JSON、定位凌晨异常 | `GET /security/roles`、`GET /security/logs`、`GET /security/stats` |
