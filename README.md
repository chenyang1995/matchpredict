# Elyar Putbul

足球赛程、方向预测、比分与总进球、赛果统计和虚拟投入共用一个站点。GitHub main 是发布来源。Pages 按现有工作流部署。

## 运行

使用 Python 3.12。设置 API_FOOTBALL_KEY 后运行 `python3 pipeline.py` 更新赛程和赛果。自动任务见 .github/workflows/scan.yml。运行 `python3 -m http.server 8000` 查看页面，运行 `python3 -m unittest discover` 验证逻辑。

## 数据与验证

data/history.json 保存赛前记录和赛果，data/board.json 为当前展示快照，data/ledger.json 保存既有模拟账本。保留原始历史记录，禁止根据赛果补造赛前选择或赔率。

mixed_replay.py 按开售、上榜分别计算。每组模拟 100 元，多选平均分配。各策略独立按不同比赛累计，满 100 场后的下一个比赛编号日开始验证，再累计至少 100 场。重复组合不增加场次。半全场按低赔作对照。模拟收益未计税费，不能保证未来盈利。
