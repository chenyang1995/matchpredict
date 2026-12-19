"use strict";
(() => {
  const el = id => document.getElementById(id);
  const dialog = el("ticket"), text = el("ticketText"), report = el("report");
  const state = el("scanState"), photo = el("photo");
  el("ticketBtn").onclick = () => dialog.showModal();
  if (location.hash === "#ticket") dialog.showModal();
  const path = file => new URL("ocr/" + file, document.baseURI).href;
  let generation = 0;
  dialog.onclose = () => {
    generation++;
    text.value = photo.value = state.textContent = report.textContent = "";
  };
  photo.onchange = async () => {
    const file = photo.files[0];
    photo.value = "";
    if (!file) return;
    const id = ++generation;
    photo.disabled = true;
    state.textContent = "正在本机识别，首次需加载字库…";
    report.textContent = "";
    let worker;
    try {
      if (!window.Tesseract) await new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.onload = resolve;
        script.onerror = reject;
        script.src = path("tesseract.min.js");
        document.head.append(script);
      });
      worker = await Tesseract.createWorker("chi_sim+eng", 1, {
        workerPath:path("worker.min.js"), corePath:path("tesseract-core-lstm.wasm.js"),
        langPath:path("").slice(0,-1), cacheMethod:"none", workerBlobURL:false
      });
      if (id !== generation) return;
      const {data} = await worker.recognize(file);
      if (id !== generation) return;
      text.value = data.text.trim();
      state.textContent = text.value ? "已提取文字，请核对每场编号和选项，再点分析。" : "未识别到文字，请手动输入。";
    } catch {
      if (id === generation) state.textContent = "识别失败，请使用清晰的照片或手动输入。";
    } finally {
      photo.disabled = false;
      if (worker) await worker.terminate();
    }
  };
  const compact = s => s.normalize("NFKC").replace(/\s/g,"").toUpperCase();
  const rank = p => Object.entries(p || {}).sort((a,b)=>b[1]-a[1]);
  const label = p => p.length ? p.map(([name,prob])=>name+prob+"%").join(" / ") : "暂无数据";
  // OCR may join several fixtures on one line or put a pick below its number.
  function splitTicket(raw, rows) {
    const normalized = raw.normalize("NFKC")
      .replace(/(?:星期|礼拜|周)\s*([一二三四五六日天])\s*[-:]?\s*(\d)\s*(\d)\s*(\d)/g,
        (_, day, a, b, c) => "周"+(day==="天"?"日":day)+a+b+c);
    const entries = [];
    const number = /^周[一二三四五六日]\d{3}/;
    for (const part of normalized.split(/[\r\n;；]+|(?=周[一二三四五六日]\d{3})/)) {
      const s = compact(part);
      if (!s || /^(?:中国体育彩票|竞彩足球|足球彩票|胜平负|混合过关|第?\d+串\d+|共?\d+倍|合计[\d.]+元)$/.test(s)) continue;
      const prev = entries.at(-1);
      const sameMatch = prev && rows.some(r => prev.startsWith(r.match_no) &&
        [r.home,r.away].some(name => name && s.includes(compact(name))));
      const option = /^(?:胜平负|主胜|客胜|平局|[胜平负]|让球|让胜|让平|让负|半全|比分|总进球|选项|推荐|[:：[(【])/.test(s);
      if (prev && !number.test(s) && (sameMatch || option)) {
        entries[entries.length-1] += " " + part.trim();
      } else entries.push(part.trim());
    }
    return entries;
  }
  function analyzeLine(line, rows) {
    const s = compact(line).replace(/星期/g,"周");
    const numbers = s.match(/周[一二三四五六日]\d{3}/g) || [];
    if (/让球|让胜|让平|让负|半全|比分|总进球/.test(s)) return {error:"暂只分析普通胜平负，请核对玩法。"};
    const byTeam = rows.filter(r=>[r.home,r.away].some(name=>name && s.includes(compact(name))));
    const found = numbers.length ? rows.filter(r=>numbers.includes(r.match_no)) : byTeam;
    if (!found.length) return {error:"当前场次中没有匹配，请检查编号或队名。"};
    const r = found[0];
    if (found.length !== 1 || byTeam.some(other=>other!==r)) return {error:"场次有歧义，请核对编号和队名。"};
    const model = rank(r.model_points), market = rank(r.market_points);
    const lines = [r.match_no+"  "+r.home+" vs "+r.away+"  "+r.kickoff,
      "模型  "+label(model), "市场  "+label(market)];
    const options = s.replace(compact(r.home),"").replace(compact(r.away),"").replace(/胜平负/g,"").match(/主胜|客胜|平局|胜|平|负/g)||[];
    const picks = [...new Set(options.map(v=>({胜:"主胜",负:"客胜",平局:"平"})[v]||v))];
    lines.push(picks.length ? "票面  "+picks.join("或") : "未识别到选项，仅展示本场数据。");
    if (kickoffStarted(r)) lines.push("已开赛，仅供复盘。");
    if (model.length<3 || market.length<3) lines.push("资料不足，无法交叉核对。");
    else {
      if (model[0][0] !== market[0][0]) lines.push("模型与市场首选不一致。");
      const gap = model[0][1]-model[1][1];
      if (gap<12) lines.push("模型前两项仅差 "+gap+" 个百分点，单选风险较高。");
      if (picks.length && !picks.includes(model[0][0])) lines.push("票面未覆盖模型首选 "+model[0][0]+"。");
      if (picks.length && !picks.includes(market[0][0])) lines.push("票面未覆盖市场首选 "+market[0][0]+"。");
    }
    if (r.move) lines.push(r.move);
    return {match:r.match_no, body:lines.join("\n")};
  }
  text.oninput = () => { report.textContent = ""; };
  el("analyze").onclick = () => {
    const rows = saleRows();
    const heading = compact(text.value).split(/(?:星期|礼拜|周)[一二三四五六日天]\d{3}/);
    if (heading.length > 1 && /让球|半全|比分|总进球/.test(heading[0])) {
      report.textContent = "票头包含其他玩法，请先单独列出普通胜平负场次。";
      return;
    }
    const entries = splitTicket(text.value, rows);
    if (!entries.length) { report.textContent = "请先输入比赛信息。"; return; }
    const seen = new Set();
    let uncertain = 0;
    const results = entries.map((line,i) => {
      const result = analyzeLine(line, rows);
      if (result.error) {
        uncertain++;
        return (i+1)+". 待核对 · "+line.slice(0,45)+"\n"+result.error;
      }
      const repeated = seen.has(result.match);
      seen.add(result.match);
      return (i+1)+". "+result.body+(repeated?"\n场次重复，请核对选项。":"");
    });
    const summary = "已匹配 "+seen.size+" 场"+(uncertain?" · "+uncertain+" 条待核对":"");
    report.textContent = summary+"\n\n"+results.join("\n\n")+
      (seen.size>1?"\n\n若为多场串 1，任一场未中都会影响整票。":"");
  };
})();
