# 路面检测协作台

检测员协同记录路面裂缝、坑槽和车辙检测数据，分段评定路况等级并核对养护建议。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 路段划分 | `segment` | 路段 | 路段编号、起点桩号、终点桩号 |
| 裂缝记录 | `crack` | 裂缝 | 裂缝编号、裂缝类型、裂缝长度 |
| 坑槽标记 | `pothole` | 坑槽 | 坑槽编号、坑槽面积、坑槽深度 |
| 车辙测量 | `rut` | 车辙 | 车辙编号、车辙深度、车辙宽度 |
| 路况评级 | `grade` | 路况评级 | 评级编号、路段编号、评定等级 |
| 养护方案 | `repair` | 养护方案 | 方案编号、病害类型、处置措施 |
| 纹理检测 | `texture` | 纹理 | 纹理编号、构造深度、摩擦系数 |
| 弯沉检测 | `deflection` | 弯沉 | 弯沉编号、弯沉数值、加载轴重 |
| 芯样采集 | `core` | 芯样 | 芯样编号、采集位置、芯样直径 |
| 标线评估 | `marking` | 标线 | 标线编号、标线类型、逆反射值 |
| 排水设施 | `drainage` | 排水设施 | 设施编号、设施类型、堵塞程度 |
| 材料取样 | `material` | 材料取样 | 取样编号、材料类型、取样日期 |
| 接缝检查 | `joint` | 接缝 | 接缝编号、接缝类型、嵌缝料状态 |
| 日常巡查 | `patrol` | 巡查 | 巡查编号、巡查路线、巡查日期 |
| 抗滑检测 | `skid` | 抗滑检测 | 检测编号、摆式摩擦值、检测速度 |
| 平整度测量 | `roughness` | 平整度 | 测量编号、IRI值、测量长度 |
| 桥面检测 | `bridge` | 桥面 | 桥面编号、桥面铺装、伸缩缝状态 |
| 气候记录 | `climate` | 气候 | 记录日期、气温读数、降水量值 |
| 完工验收 | `accept` | 完工验收 | 验收编号、养护方案、验收日期 |
| 费用台账 | `budget` | 费用台账 | 台账编号、费用类别、发生金额 |

## 芯样交接（C902）实物追查

`芯样采集` 页面在通用清单之上内嵌「芯样交接视图」（`frontend/src/views/core/CoreHandoverPanel.vue`），
按**物理袋**而不是编码追踪 C902 同源两袋（甲袋 C902-A、乙袋 C902-B）：

- **交接时间线**：采样、拆袋、封装贴签、复核、交出移交、请求登记、改签补贴封签、分送待办、
  领取签收等事件，逐条给出时间、去向、责任人和移交/操作人。
- **同源并排看板**：按接收点（甲接收点、同批对照实验点、原分送约定实验点）分列，
  并排展示同源不同接收点的有效待办、物理袋记录、接收凭证与转送依据。
- **编码别名**：原号 `C902`、物理子样号 `C902-B`、旧封签 `FS-C902-B-01`、
  改签新封签 `FS-C902-B-02` 与新号 `C902-Y2` 都解析到同一个物理乙袋，改签不产生第二个实物。
- **唯一凭证与并发**：同一物理袋只允许一个「当前签收」接收凭证；领取走
  `BEGIN IMMEDIATE` 串行事务，并发领取只有一次成功，其余返回冲突说明。
  甲袋已签收归属不随乙袋改签改变；未中选实验点的初始申请保留且可查看转送依据。
- **材料清单回写**：领取签收后按 `QY-C902-<袋>` upsert 材料取样清单行，
  写入签收结果、接收凭证、关联芯样、采样位置与双方签收信息（材料模块新增
  `签收结果`、`接收凭证` 两列）。
- **凭证核验**：凭凭证号/封签/原号定位实际接收袋，核对采样位置、移交人与双方签收。

接口前缀 `/api/core/handover`（领域逻辑在 `app/services/core_handover.py`，
路由在 `app/routers/core_handover.py`，状态存于同一 SQLite 的 `core_handover_state` 表，
首次启动写入 C902 标准场景）：

| 方法与路径 | 作用 |
| --- | --- |
| `GET /overview` | 交接全量状态（袋/事件/请求/依据/凭证/实验点） |
| `GET /timeline?source=C902&code=` | 交接时间线（可按任意编码定位来源） |
| `GET /board?source=C902` | 按接收点并排的看板列与冲突摘要 |
| `GET /resolve?code=` | 原号/新旧封签/新号/凭证号 → 实际物理袋与交付 |
| `POST /verify` / `GET /verify` | 凭证核验（采样位置、移交人、双方签收） |
| `POST /requests` | 登记同批分送请求并生成有效待办 |
| `POST /reroute` | 改签/补贴封签（只加别名与转送依据，不新建实物） |
| `POST /dispatch` | 仓库办理分送（一个物理袋只能安排一个实验点） |
| `POST /claim` | 领取签收并发放唯一接收凭证（并发安全） |
| `POST /action` | 中文动作名分派（交接时间线/并排看板/领取签收/…） |
| `POST /reset` | 重置为 C902 初始冲突场景 |

验收回归：`backend/tests/test_core_handover.py`（含 16 线程并发领取只发一份凭证、
新旧编码同一实物、甲袋记录不受影响、失败点申请保留、材料回写等用例）。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
