# 先读我

这是 Elyar Putbul（MatchPredict）的交接说明。换电脑或换模型时，先读这一份，再改代码。用户用中文沟通。没点名要改的地方，保持现状。

手机和电脑都打开这个网站：

https://chenyang1995.github.io/matchpredict/

仓库：https://github.com/chenyang1995/matchpredict

提交身份：`chenyang1995` / `colorsaven@hotmail.com`。下次由用户自己推到 GitHub。不要主动 commit，不要主动 push，不要 force-push main。密钥 `API_FOOTBALL_KEY` 只放在 GitHub Actions Secrets，不进代码，不进网页，不写进压缩包。

## 网站有四个入口，不要混

1. **主页**按体彩编号日期、场次排序。原有 Dixon-Coles 模型、市场融合、上榜门槛和精选串关逻辑保留。自由组合仅预览，不计入精选战绩。
2. **赛程与战绩**按场次日期查常规时间赛果，按原记录日期查推荐。上榜、单场及精选串关分别统计。
3. **模拟投入**保留个人设备的虚拟账本和结算规则。
4. **方向推荐**从独立赛程筛选顶级联赛和正式杯赛，不读取体彩名单做筛选。最多 15 场，按比赛日查单选、双选结果，每 100 场已结算比赛一组。

## 页面颜色

只有两套，按北京日期每天换一次，其他不动。偶数日用原来的深色，`styles.css`。奇数日用浅色纸底，`styles-light.css`。今天如果是偶数日，打开还是深色。

## 文件

- `index.html`、`app.js`、`layout.css` 和两套原主题负责页面。
- `ticket.js` 和 `ocr/` 负责本机识别与分析。
- `pipeline.py` 负责扫描和结算，`data/board.json` 和 `data/history.json` 保存结果。
- `.github/workflows/scan.yml` 每小时第 15 分完整扫描，第 5、25、45 分仅查赛果。
- `.github/workflows/pages.yml` 在主分支更新或扫描结束后发布。
