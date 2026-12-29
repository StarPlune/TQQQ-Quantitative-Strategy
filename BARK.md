# ETF 行情通知

在 [ETF Bark alerts](https://github.com/StarPlune/TQQQ-Quantitative-Strategy/actions/workflows/bark.yml) 选择 Run workflow。test 发一条无行情的测试消息，preview 只复核两个市场最近的收盘数据。只从 main 运行。可在工作流菜单中暂停或恢复。

在仓库 Settings → Secrets and variables → Actions 设置 BARK_KEY，值仅填写 api.day.app 对应的设备 Key。请勿把完整地址或设备标识写入源码、日志或 Issue。发送步骤使用 HTTPS POST，消息经 Bark 公共服务转发，含公开行情、模型目标和工作台链接。HTTP 200 且业务码 200 表示服务接受，手机显示还取决于设备和通知权限。

| 市场 | 北京时间 | 补跑 |
|---|---|---|
| A 股 | 周一至周五 16:30 | 17:15 |
| 美股 | 周二至周六 08:00，检查前一美国交易日 | 08:45 |

GitHub Actions 定时运行可能排队。休市跳过。按市场和交易日查找已发送回执，成功则跳过补跑。行情验证失败时发一次待核实提醒，补跑若恢复再发信号。回执仅记录日期，保留 7 天。若网络超时或回执上传失败，补跑仍可能重复。工作流运行失败请查看 Actions 日志。公开仓库长期无活动时请检查定时任务是否仍启用。

## 独立计算

- A 股从 2026-12-24 已核对的红利持有、创业板空仓状态逐日推进，新浪日线与腾讯收盘交叉核对，东方财富分红拆分。红利用前 3、4、6 个完整月的月末价，低于中位线 97% 入、高于最高线 106% 出。创业板高于 MA30 的 104% 入、低于 101% 出。股票预算 51% 和 34%，不用的部分转 511260，黄金常持 15%，月末仅提示检查。目标按历史模型延续，不读取实际持仓。
- 美股从 2026-12-14 的已核对状态和 EMA 递推。Yahoo 常规收盘，拆股调整。QQQ 20 日波动率 30% 进入熔断、低于 25% 解除。TQQQ EMA5 上穿 EMA15 进攻、下穿 EMA30 防御。熔断或趋势退出事件在最近 20 个交易日内时，重新进攻先持有半仓 TQQQ 与半仓 GLD，持续 20 个交易日后升至满仓。熔断和防御可提前中断。
- 网页与通知独立，点击链接仅打开工作台。模型无交易权限。未接入账户、个人笔记或本地任务。
- 交易日历覆盖 2026 年 11 月至 2027 年底。请在到期前对照[上交所](https://www.sse.com.cn/disclosure/dealinstruc/closed/)与 [Nasdaq](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 更新 scripts/etf_alert.py 的休市和提前收盘日期及覆盖范围。临时休市和行情源规则变化需要人工核查。
