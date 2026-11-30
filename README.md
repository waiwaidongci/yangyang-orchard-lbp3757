# 果园叶片纹理抽查

蒲溪果园十二个分区的叶面取样班的纯后端工作流。巡园员按同一固定镜头取叶片灰度小片。旋转叶片会改变顺时针编码，暗部亮度漂移会扰乱绝对灰度，少量定向纹理需要回看原叶片。交接旋转归一局部纹理码、参考批支持计数及待放大检查样片。

## 本机启动

```bash
cp .env.example .env
docker compose up -d --build --wait
curl --fail http://127.0.0.1:18274/healthz
curl --fail http://127.0.0.1:18274/api/workflow
```

直接访问 API 使用端口 19274，通过网关使用 18274，PostgreSQL 映射至 17774。所有对外端口绑定到回环地址。`/openapi.json` 提供请求与响应结构。Redis、PostgreSQL、API、后台作业和 Nginx 网关各自带健康检查。

首次启动会按 `SEED_DEMO=true` 准备 `orchard-leaf-macro-e27.csv` 的合成观测及三种角色。可在容器里执行 `docker compose exec -T backend python -m scripts.seed_demo` 重跑装载。密码 `Local-orchard-2026!` 仅供本地演示。非演示部署应设置独立的 `JWT_SECRET` 和 `POSTGRES_PASSWORD`，禁用 `SEED_DEMO`，并按部署环境配置 TLS。手工清理使用 `docker compose down`。只有明确要清除本地数据时才加 `-v`。

| 用户 | 角色权限 |
|---|---|
| analyst | 导入观测、提交计算、浏览并下载已发布产物 |
| reviewer | 审核门槛、记录最终结论、读取审计、下载已发布产物 |
| reader | 查看观测、运行摘要和已发布产物 |

## 按班次交接

1. 分析员在 08:30 从 `POST /api/auth/login` 获得令牌。
2. 值班员通过 `GET /api/leaf-texture-windows` 定位 `orchard-leaf-macro-e27.csv`。自有批次通过 `POST /api/leaf-texture-windows` 以名称和 JSON 行导入。
3. 通过 `POST /api/runs` 提交 `dataset_id` 及可选 `parameters`。重复请求复用 `Idempotency-Key`。
4. 运行从 `queued` 进入 `running`，最终保存 `succeeded` 或 `failed`。使用 `GET /api/runs/{id}` 获取结果。该结果的 `handoff.review_ids` 列出待复核项。
5. 审核员检查 局部二值模式编码 指标 `reference_match_share`。门槛为 ≥ 0.65，低质量输出只能拒绝。
6. 审核员向 `PUT /api/runs/{id}/review` 写入 `approve` 或 `reject` 及说明。
7. 下游从 `GET /api/runs/{id}/release` 取带输入 SHA-256 的发布清单，并从同前缀的 `release.csv` 获取观测级或特征级交付。

登录请求样例

```bash
curl --fail http://127.0.0.1:18274/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"analyst","password":"Local-orchard-2026!"}'
```

后续请求需提供 `Authorization: Bearer <access_token>`。读接口使用 `limit`、`offset` 分页。数据名称在同一工程内唯一，重复上传相同内容返回同一批次 ID。

## 业务发布接口

审批通过后，`GET /api/runs/{id}/release/texture-signatures` 发布果园叶片纹理抽查的交接结果，主字段为 `rotation_invariant_code`。
参数 `mode=all|routine|review` 用于筛选，`limit` 和 `offset` 用于分页。可通过 `fields=id,rotation_invariant_code` 选择交付字段。
按 `texture_family` 返回分组数量和复核数，可把 `group_totals` 中的键传给 `group` 取得组内分页。
响应包含原始观测批次 SHA-256，便于下游追踪。

## 叶片计票、撤样与签收

观测行可带 `leaf`（也可写作 `leaf_id`/`leaf_code`）表示该小片所属叶片；留空时小片自成一叶。

- 参考小片按“叶片 + 旋转归一码”各计一票：同一片叶在同码上的多张参考小片只算一票。
- 待检小片不借本叶的票：它的支持票数只统计其它叶片的参考小片，本叶的参考小片一律不计。
- 支持票数 `< 3` 的待检小片进入 `review_ids`，否则计入 `reference_match_share`。

`POST /api/leaf-withdrawals`（分析员，`{leaf, reason}`）登记撤样：

- 原灰度值不再保留：相关批次立即剔除该叶的小片，`revision` 自增，`checksum` 按剩余行重算。
- 引用过这片叶的批次按余票重算：未签收的单重算并另发新单（旧单 `superseded_by` 指向新单）；
  已签收的单也重算，但签收快照照原单保留，续发由新单按原门槛决定。
- 续发看原门槛：重算单的 `reference_match_share` 仍须 `>= 0.65` 才可发布，否则 `409 gate_not_met`。
- 撤样重试不重复扣票：同一叶片重复登记返回首次记录，不再产生新单。
- 撤过的叶片补传也不入算：再次导入同叶小片时它们被剔除，不计入票数。

`PUT /api/runs/{id}/review` 签收时，`snapshot` 保存当时判定、交接结果与每条记录对应的参考叶编号。
撤样先落账就停签旧单：被撤批次所签发的旧单返回 `409 run_superseded`。`GET /api/runs/{id}/release` 的
`acceptance` 按签收快照回读判定与每票对应的参考叶编号，并通过 `source_run_id` 指出所沿用的原签收单。
`GET /api/leaf-withdrawals` 列出撤样台账。

## 观测与算法

每行均需提供批次内唯一的 `id`。范围、参数默认值和错误由 `/api/workflow` 与 API 共同约束。

| 字段 | 输入范围 |
|---|---|
| `id` | 同一批内唯一的 1–48 字符标识 |
| `leaf` | 可选，叶片编号；留空时小片自成一叶 |
| `center` | 0–255 |
| `nw` | 0–255 |
| `n` | 0–255 |
| `ne` | 0–255 |
| `e` | 0–255 |
| `se` | 0–255 |
| `s` | 0–255 |
| `sw` | 0–255 |
| `w` | 0–255 |
| `reference` | 0–1 |

调优字段为 `contrast_delta`。可查阅 `backend/src/domain/algorithm.py` 中的拟合、指标和导出字段。`fixture.py` 固定模拟数据随机种子，作业保存输入哈希及算法参数。演示数据用于验证代码和交接流程，门槛为该模拟团队的验收设置。

## 源码

- `backend/src/domain/` 定义观测、算法、复核门槛和样本。
- `backend/src/routes/`、`schemas/`、`services/`、`models/` 分别处理 HTTP、数据结构、业务和查询。
- `backend/src/worker.py` 执行后台任务。PostgreSQL 保存队列和领取租约，Redis 加速唤醒并执行请求配额。
- `backend/migrations/` 保存数据库约束。角色、作业状态及审核枚举同时见 `backend/src/enums.py`。

本地开发可在宿主机运行 Python 3.11。安装 `backend/requirements.txt` 并设置 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET` 后，在 `backend/` 执行 `uvicorn src.app:app` 及 `python -m src.worker`。也可以直接通过 Compose 验证完整工作流。

License: MIT
