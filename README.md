> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 铝材询料约束解析

挤压厂接单员用它处理含牌号和调质的铝型材询价短句，取得可交给报价员的备料约束单。区分牌号与调质，统一长度并保留疑义，现货与在途批次一并核查后给出带推荐料号和承诺交期的报价、等待、外采或转技术复核的动作。在途批次最晚到货日赶不上交期不做交货承诺；现货保留到当日中午，客户可愿等更省料的在途批次到下午截单；已报价批次重跑不换料号，供应商撤回到货确认则原报价作废。

## 启动与演示

```bash
docker compose up -d --build --wait
docker compose exec -T app python -m alloy_query.cli qualify-inquiry --summary
docker compose exec -T app python -m alloy_query.cli qualify-inquiry --case exception --summary
docker compose exec -T app python -m alloy_query.cli qualify-inquiry --case inbound --summary
docker compose exec -T app python -m alloy_query.cli inspect phrase_spans
docker compose exec -T app python -m alloy_query.cli inspect arrival_ledger
docker compose exec -T app pytest -q
```

- 接口文档 `http://127.0.0.1:18280/docs`


调用 `/api/scenarios/regular` 或 `/api/scenarios/exception` 取业务单据，将其中的 `values` 原样 POST 到 `/api/run`。单独执行阶段时，可在接口文档里查看阶段契约。

CLI 的 `--input` 支持 JSON 文件与标准输入 `-`。`--stop-at` 可以在任一阶段停算。可将完整输出保存到文件，再执行 `verify <决策单路径> --input <原单据路径>` 核对。

运行 `compare <原单据路径> <修订单据路径>` 可以得到变更阶段和业务交接动作。HTTP 可将两份单据作为 `original` 和 `amendment` 提交给 `/api/compare`。

[业务规格](docs/SPEC.md)
