# MatchPredict

静态页面放在 GitHub Pages。每小时的 GitHub Actions 读取体彩开售名单，并用已经订阅的 **API-Football Pro** 补赛程、赔率变化、伤停、首发和完场赛果，再把 `data/board.json` 写回仓库。页面只读这份文件。

密钥名字是 `API_FOOTBALL_KEY`，只放在仓库 Actions Secrets 里，不进代码，也不进网页。

## 第一次

1. 把本目录推到 GitHub 仓库 `main`。
2. 打开 **Settings → Secrets and variables → Actions**，新建 `API_FOOTBALL_KEY`，值是 API-Football 控制台里的 key。
3. **Settings → Pages → Build and deployment**，Source 选 **GitHub Actions**。
4. 打开 **Actions → Hourly Scan → Run workflow**。跑完后页面上的「API」会变成正常，主推池才会按规则出牌。

体彩名单默认 10 小时内复用缓存。需要马上重拉名单时，手动运行里勾上「重新读取体彩开售名单」。

定时任务是每小时第 15 分（UTC）。仓库若长期没有任何提交，GitHub 会停掉定时，需要再手动跑一次。

## 页面

- 今日主推：主推池、组合、副推池、体彩单场、其余场次的分数和未入选原因
- 历史战绩：主推、副推分开计单场命中率，串关另计整票命中率，每 10 场一批
- 模拟投入：虚拟备用金 ¥1,000，主推单场、2串1、体彩单场各 ¥50
- 3D 计划：福彩 3D。规则以 `00-READ-FIRST.md` 为准

本地查看：

```bash
python3 pipeline.py
python3 -m http.server 8080
```

没有密钥时，页面仍会列出体彩开售场次，但不会把它们放进主推池。
