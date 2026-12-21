# 先读我

这是 Elyar Putbul（MatchPredict）的交接说明。换电脑或换模型时，先读这一份，再改代码。用户用中文沟通。没点名要改的地方，保持现状。

手机和电脑都打开这个网站：

https://chenyang1995.github.io/matchpredict/

仓库：https://github.com/chenyang1995/matchpredict

提交身份：`chenyang1995` / `colorsaven@hotmail.com`。下次由用户自己推到 GitHub。不要主动 commit，不要主动 push，不要 force-push main。密钥 `API_FOOTBALL_KEY` 只放在 GitHub Actions Secrets，不进代码，不进网页，不写进压缩包。

## 网站有四个入口，不要混

1. **主页**按体彩编号日期、场次排序。原有 Dixon-Coles 模型、市场融合、上榜门槛和精选串关逻辑保留。自由组合试算不计入精选战绩，选择自选组合后可手工记入模拟账本。
2. **赛程与战绩**按场次日期查常规时间赛果，按原记录日期查推荐。上榜、单场及精选串关分别统计。
3. **进球数推荐**只展示未开赛场次。方向研究室在独立的私有站点。不要将私钥或方向预测明文放入本项目。
4. **模拟投入**保留个人设备的虚拟账本和结算规则。

## 页面颜色

只有两套，按北京日期每天换一次，其他不动。偶数日用原来的深色，`styles.css`。奇数日用浅色纸底，`styles-light.css`。今天如果是偶数日，打开还是深色。

## 文件

- `index.html`、`app.js`、`layout.css` 和两套原主题负责页面。
- `match_analysis.py` 负责进球分布、让球、三项对照、平局提示和账本派彩。
- `direction_feed.py` 与 `seal-feed.mjs` 通过公开密钥封装独立站数据。保留 `data/ledger.json` 中的加密存档。
- `pipeline.py` 负责扫描和结算，`data/board.json` 和 `data/history.json` 保存结果。
- `.github/workflows/scan.yml` 每小时第 15 分完整扫描，第 5、25、45 分仅查赛果。
- `.github/workflows/pages.yml` 在主分支更新或扫描结束后发布。
