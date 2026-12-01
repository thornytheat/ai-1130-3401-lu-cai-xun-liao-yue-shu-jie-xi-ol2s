# 铝材询料约束解析 · 业务规格

区分牌号与调质，统一长度并保留疑义，目录匹配后给出报价或转技术复核的动作。

挤压厂接单员使用 `result.decision` 处理含牌号和调质的铝型材询价短句。最终交付为可交给报价员的备料约束单：现货与在途批次一并核查，报价结果带推荐料号与承诺交期。

有效请求的业务拒绝在结果体保留原因与交接动作。格式错误返回 422。输入时间使用样例所列业务日序或相对分钟，窗口结束点采用各阶段声明的比较方式。运行凭证按规范化 UTF-8 JSON 计算摘要，可用 `verify` 核对。

时间字段约定：`delivery.day`、`delivery.due`、`latest_arrival`、`deliver_day` 为业务日序；`delivery.now`、`delivery.hold_until`、`delivery.wait_until` 为当日相对分钟。

## 决策阶段

### phrase_spans

从原始短句采集牌号、调质及尺寸跨度，跨组保留可追溯下标。

输入字段 `query`。
  
对账字段 `spans.0.raw`、`spans.1.raw`、`spans.2.start`、`has_grade`。

### temper_alias

牌号和调质均须唯一，重复说出同一型号只计算一次。

输入字段 `spans`。
  
对账字段 `alloy_grades`、`tempers`、`designation`。

### length_units

以十进制量化毫米，仅当规范化后恰有一个长度才进入备料查询。

输入字段 `spans`、`min_mm`。
  
对账字段 `requested_mm`、`length_state`、`length_choices`。

### mill_lookup

只接受同牌号同调质同截面的库存，优先使用余料最少的料号。

输入字段 `mill_stock`、`shape`、`alloy_grades`、`tempers`、`designation`、`requested_mm`。
  
对账字段 `matches.0.sku`、`matches.0.trim_mm`、`screened.0.reason`。

### arrival_ledger

在途批次按序号最新的到货事件定确认状态，仅已确认且最晚到货日不晚于交期的批次可承诺交期。窗口比较：`latest_arrival <= delivery.due`（含交期当日）。供应商撤回后，晚到的旧确认记录序号更小，不能推翻撤回；只有序号更新的确认才能恢复承诺。

输入字段 `inbound`、`delivery`、`shape`、`alloy_grades`、`tempers`、`designation`、`requested_mm`。
  
对账字段 `inbound_matches.0.sku`、`inbound_matches.0.deliver_day`、`inbound_pending.0.sku`、`inbound_screened.0.reason`。

### quote_intake

根据询单完整度和现货在途交付报价、等待、外采或澄清指令，保留余量、交期和用途。现货仅保留至 `delivery.hold_until`（含截止点）；`delivery.wait_until` 截单前（不含截单点）可等待更省料的在途批次确认，等不到确认又错过现货则外采。已报价批次仍能履约，重跑不改换料号；供应商撤回到货确认，原报价作废。

输入字段 `matches`、`inbound_matches`、`inbound_pending`、`inbound_screened`、`quoted`、`delivery`、`designation`、`requested_mm`、`length_state`、`shape`。
  
对账字段 `decision`、`handoff.sku`、`trim_mm`、`handoff.desk`、`handoff.deliver_day`、`voided`。
