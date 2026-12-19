#!/usr/bin/env python3
"""福彩3D 计划。北京时间 21:30 采集开奖，只把某一期的开奖和这一期事先记下的号码比对。

10 注、组选、100 注、500 注每天结算后重新算下一期。
百位五码只有这一期中了才换号，没中就沿用原来的五个号。
百位 5 码的模拟投入从当前这一期开始，开奖出来才结算。
"""

import json
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DRAWS_PATH = ROOT / "data" / "fc3d.json"
PLAN_PATH = ROOT / "data" / "fc3d-plan.json"
API = "https://www.cwl.gov.cn/cwl_admin/front/cwlkj/search/kjxx/findDrawNotice"


def load_json(path):
    return json.loads(path.read_text())


def save_json(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n")


def fetch_page(page_no):
    url = (
        f"{API}?name=3d&issueCount=&issueStart=&issueEnd=&dayStart=&dayEnd=&week="
        f"&systemType=PC&pageSize=100&pageNo={page_no}"
    )
    raw = subprocess.check_output(
        [
            "curl", "-fsS", "--retry", "2", "--retry-delay", "5", "--max-time", "40", "--compressed",
            "-H", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "-H", "Referer: https://www.cwl.gov.cn/ygkj/kjgg/",
            "-H", "Accept: application/json,text/javascript,*/*;q=0.8",
            "-H", "Accept-Language: zh-CN,zh;q=0.9",
            url,
        ]
    )
    body = json.loads(raw)
    rows = []
    for item in body.get("result") or []:
        red = str(item.get("red") or "")
        parts = [int(x) for x in red.split(",") if x != ""]
        if len(parts) != 3 or any(n < 0 or n > 9 for n in parts):
            continue
        issue = str(item.get("code") or "")
        if len(issue) != 7 or not issue.isdigit():
            continue
        rows.append({
            "issue": issue,
            "date": str(item.get("date") or "").split("(")[0],
            "n": parts,
        })
    return rows


def fetch_new(known):
    found = []
    for page in range(1, 6):
        rows = fetch_page(page)
        if not rows:
            if page == 1:
                raise ValueError("福彩接口未返回可用开奖")
            break
        fresh = [row for row in rows if row["issue"] not in known]
        found.extend(fresh)
        known.update(row["issue"] for row in fresh)
        if len(fresh) != len(rows):
            break
    return list({r["issue"]: r for r in found}.values())


def next_issue(issue, draw_date):
    if draw_date.endswith("-12-31"):
        return f"{int(draw_date[:4]) + 1}001"
    return str(int(issue) + 1)


# 先验每号 30 次，把频率收在 1/10 附近。200 期的概率得分里，这档比追热号更靠近均匀分布。
PRIOR = 30
HALF_LIFE = 60
WINDOW = 360


def shape_band(digits):
    total = sum(digits)
    span = max(digits) - min(digits)
    if not (11 <= total <= 17 and 4 <= span <= 6):
        return False
    odds = sum(digit % 2 for digit in digits)
    bigs = sum(digit >= 5 for digit in digits)
    return odds in (1, 2) and bigs in (1, 2)


def positional_probs(draws):
    recent = draws[-WINDOW:]
    counts = [[float(PRIOR)] * 10 for _ in range(3)]
    weight_sum = PRIOR * 10.0
    last = len(recent) - 1
    for index, row in enumerate(recent):
        weight = 0.5 ** ((last - index) / HALF_LIFE)
        for pos, digit in enumerate(row["n"]):
            counts[pos][digit] += weight
        weight_sum += weight
    return [[counts[pos][digit] / weight_sum for digit in range(10)] for pos in range(3)]


def spread(items, count, digits_of):
    """概率接近时，按百、十、个还没覆盖过的位置往下排，避免十注挤在同一个数字上。"""
    picked = []
    used = [set(), set(), set()]
    pool = list(items)
    while pool and len(picked) < count:
        if all(len(bucket) == 10 for bucket in used):
            used = [set(), set(), set()]

        def key(item):
            digits = digits_of(item)
            fresh = sum(digits[pos] not in used[pos] for pos in range(3))
            return (-fresh, -item[0], digits)

        choice = min(pool, key=key)
        picked.append(choice)
        for pos, digit in enumerate(digits_of(choice)):
            used[pos].add(digit)
        chosen = digits_of(choice)
        pool = [item for item in pool if digits_of(item) != chosen]
    return picked


def recommend(draws):
    probs = positional_probs(draws)
    scored = []
    for hundred in range(10):
        for ten in range(10):
            for unit in range(10):
                probability = probs[0][hundred] * probs[1][ten] * probs[2][unit]
                digits = (hundred, ten, unit)
                scored.append((probability, digits, shape_band(digits)))
    mixed = [item for item in scored if item[2]]
    ordered = spread(mixed, len(mixed), lambda item: item[1])
    seen = {item[1] for item in ordered}
    rest = sorted(
        (item for item in scored if item[1] not in seen),
        key=lambda item: (-item[0], item[1]),
    )
    ordered.extend(rest)
    groups = {}
    for probability, digits, _ in scored:
        key = tuple(sorted(digits))
        if key[0] == key[1] == key[2]:
            continue
        bucket = groups.setdefault(key, [0.0, shape_band(key)])
        bucket[0] += probability
    group_items = [(prob, key) for key, (prob, ok) in groups.items() if ok]
    zu = spread(group_items, 10, lambda item: item[1])

    def show(items):
        return sorted(f"{a}{b}{c}" for a, b, c in items)

    return {
        "straight": show(digits for _, digits, _ in ordered[:10]),
        "zu": show(key for _, key in zu),
        "pick100": show(digits for _, digits, _ in ordered[:100]),
        "pick500": show(digits for _, digits, _ in ordered[:500]),
    }


def hundreds_pick(draws):
    probs = positional_probs(draws)[0]
    ranked = sorted(range(10), key=lambda digit: (-probs[digit], digit))
    codes = sorted(ranked[:5])
    detail = "，".join(f"{digit} 是 {probs[digit] * 100:.1f}%" for digit in ranked[:5])
    why = f"按百位概率取前 5 个，排开是 {'、'.join(str(digit) for digit in codes)}。{detail}。"
    return codes, why


def cycle_lines(draws, codes, trace_from=None):
    wanted = set(codes)
    series = [
        (row["issue"], row["n"][0], "".join(str(part) for part in row["n"]))
        for row in draws
        if trace_from is None or row["issue"] >= trace_from
    ]
    lines = []
    if trace_from and not series:
        end = str(int(trace_from) + 2)
        return [{
            "span": f"{trace_from[-3:]}-{end[-3:]}",
            "start": trace_from,
            "text": f"{trace_from[-3:]}期 等待1",
            "hit": False,
            "open": True,
        }]
    index = 0
    while index < len(series):
        remain = len(series) - index
        start = series[index][0]
        end = str(int(start) + 2)
        hit_at = None
        for step in range(min(3, remain)):
            if series[index + step][1] in wanted:
                hit_at = step
                break
        if hit_at is not None:
            issue, _, number = series[index + hit_at]
            lines.append({
                "span": f"{start[-3:]}-{end[-3:]}",
                "start": start,
                "text": f"{issue[-3:]}期 {number}",
                "hit": True,
                "open": False,
            })
            index += hit_at + 1
            continue
        if remain < 3:
            nxt = next_issue(series[index + remain - 1][0], draws[-1]["date"])
            lines.append({
                "span": f"{start[-3:]}-{end[-3:]}",
                "start": start,
                "text": f"{nxt[-3:]}期 等待{remain + 1}",
                "hit": False,
                "open": True,
            })
            break
        lines.append({
            "span": f"{start[-3:]}-{end[-3:]}",
            "start": start,
            "text": f"{start[-3:]}期 挂",
            "hit": False,
            "open": False,
        })
        index += 3
    else:
        if series:
            nxt = next_issue(series[-1][0], draws[-1]["date"])
            lines.append({
                "span": f"{nxt[-3:]}-{str(int(nxt) + 2)[-3:]}",
                "start": nxt,
                "text": f"{nxt[-3:]}期 等待1",
                "hit": False,
                "open": True,
            })
    return lines[-5:]


def judge(ticket, result):
    number = "".join(str(part) for part in result)
    group = "".join(str(part) for part in sorted(result))
    leopard = result[0] == result[1] == result[2]
    return {
        "straight": number in ticket["straight"],
        "zu": (not leopard) and any("".join(sorted(item)) == group for item in ticket["zu"]),
        "n100": number in ticket["pick100"],
        "n500": number in ticket["pick500"],
        "hundreds": result[0] in ticket["hundreds"],
    }


def blank_rates():
    return {key: {"hit": 0, "n": 0} for key in ("straight", "zu", "n100", "n500")}


STAKE_AMOUNTS = (100, 300, 600)


def fresh_stake(issue, codes):
    return {
        "start": issue,
        "step": 0,
        "profit": 0,
        "busts": 0,
        "rows": [],
        "open": {"issue": issue, "codes": list(codes), "amount": STAKE_AMOUNTS[0]},
    }


def ensure_stake(plan):
    """没有投入账时，从当前这一期记起，不回补以前的期。"""
    if plan.get("stake"):
        return False
    ticket = plan.get("open") or {}
    issue = ticket.get("issue")
    if not issue:
        return False
    codes = ticket.get("hundreds") or plan.get("hundreds", {}).get("codes") or []
    plan["stake"] = fresh_stake(issue, codes)
    return True


def settle_stake(plan, ticket, found, hit):
    stake = plan.get("stake")
    pending = (stake or {}).get("open") or {}
    if not stake or pending.get("issue") != ticket["issue"] or ticket["issue"] < stake["start"]:
        return
    step = stake["step"]
    amount = STAKE_AMOUNTS[step]
    won = bool(hit["hundreds"])
    if won:
        day = int(amount * 0.9)
        stake["step"] = 0
        text = "中"
    elif step == 2:
        day = -amount
        stake["step"] = 0
        stake["busts"] += 1
        text = "全空"
    else:
        day = -amount
        stake["step"] += 1
        text = "未中"
    stake["profit"] += day
    stake["rows"].append({
        "issue": ticket["issue"],
        "codes": list(pending.get("codes") or ticket["hundreds"]),
        "amount": amount,
        "digit": found["n"][0],
        "result": "".join(str(part) for part in found["n"]),
        "hit": won,
        "profit": day,
        "total": stake["profit"],
        "text": text,
    })
    stake["open"] = None


def open_stake(plan):
    stake = plan.get("stake")
    ticket = plan.get("open")
    if not stake or not ticket or ticket["issue"] < stake["start"]:
        return
    if any(row["issue"] == ticket["issue"] for row in stake["rows"]):
        return
    amount = STAKE_AMOUNTS[stake["step"]]
    codes = list(ticket["hundreds"])
    pending = stake.get("open")
    if pending and pending.get("issue") == ticket["issue"]:
        pending["codes"] = codes
        pending["amount"] = amount
        return
    stake["open"] = {"issue": ticket["issue"], "codes": codes, "amount": amount}


def settle(plan, draws):
    ticket = plan.get("open")
    if not ticket or ticket.get("settled"):
        return False
    found = next((row for row in draws if row["issue"] == ticket["issue"]), None)
    if not found:
        return False
    hit = judge(ticket, found["n"])
    plan["history"].append({
        "issue": ticket["issue"],
        "result": "".join(str(part) for part in found["n"]),
        "pick100": ticket["pick100"], "pick500": ticket["pick500"],
        "hundreds": ticket["hundreds"], "date": found["date"],
        "straight": ticket["straight"],
        "zu": ticket["zu"],
        "hit": hit,
    })
    for key in ("straight", "zu", "n100", "n500"):
        plan["rates"][key]["n"] += 1
        if hit[key]:
            plan["rates"][key]["hit"] += 1
    settle_stake(plan, ticket, found, hit)
    plan["pending_hit"] = hit["hundreds"]
    plan["open"] = None
    return True


def publish_next(plan, draws):
    if plan.get("open"):
        plan["hundreds"]["lines"] = cycle_lines(
            draws, plan["hundreds"]["codes"], plan["hundreds"].get("trace_from")
        )
        return False
    last = draws[-1]
    nxt = next_issue(last["issue"], last["date"])
    if plan.pop("pending_hit", False):
        codes, why = hundreds_pick(draws)
        plan["hundreds"] = {"codes": codes, "why": why, "trace_from": nxt, "lines": []}
    picks = recommend(draws)
    plan["open"] = {
        "issue": nxt,
        "straight": picks["straight"],
        "zu": picks["zu"],
        "pick100": picks["pick100"],
        "pick500": picks["pick500"],
        "hundreds": list(plan["hundreds"]["codes"]),
        "settled": False,
    }
    plan["hundreds"]["lines"] = cycle_lines(
        draws, plan["hundreds"]["codes"], plan["hundreds"].get("trace_from")
    )
    return True


def create_plan(draws):
    codes, why = hundreds_pick(draws)
    picks = recommend(draws)
    last = draws[-1]
    nxt = next_issue(last["issue"], last["date"])
    plan = {
        "open": {
            "issue": nxt,
            "straight": picks["straight"],
            "zu": picks["zu"],
            "pick100": picks["pick100"],
            "pick500": picks["pick500"],
            "hundreds": codes,
            "settled": False,
        },
        "hundreds": {
            "codes": codes,
            "why": why,
            "trace_from": nxt,
            "lines": cycle_lines(draws, codes, nxt),
        },
        "history": [],
        "rates": blank_rates(),
        "stake": fresh_stake(nxt, codes),
    }
    return plan


def main():
    offline = "--offline" in sys.argv
    doc = load_json(DRAWS_PATH)
    draws = doc["draws"]
    known = {row["issue"] for row in draws}
    added = []
    if not offline:
        added = fetch_new(known)
        if added:
            draws.extend(added)
            draws.sort(key=lambda row: row["issue"])
            doc["draws"] = draws
            doc["count"] = len(draws)
            doc["fetched_at"] = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
            save_json(DRAWS_PATH, doc)
    if PLAN_PATH.exists():
        plan = load_json(PLAN_PATH)
    else:
        plan = create_plan(draws)
    added_stake = ensure_stake(plan)
    settled = False
    published = False
    known_issues = {row["issue"] for row in draws}
    for _ in range(8):
        open_before = (plan.get("open") or {}).get("issue")
        did_settle = settle(plan, draws)
        did_publish = publish_next(plan, draws)
        open_stake(plan)
        settled = settled or did_settle
        published = published or did_publish
        open_issue = (plan.get("open") or {}).get("issue")
        if not open_issue or open_issue not in known_issues:
            break
        if open_issue == open_before and not did_settle:
            break
    if not offline:
        plan["checked_at"] = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="minutes")
        plan["last_draw"] = draws[-1]
    if not offline or settled or published or added or added_stake or not PLAN_PATH.exists():
        save_json(PLAN_PATH, plan)
    open_issue = (plan.get("open") or {}).get("issue")
    print(f"draws {len(draws)} added {len(added)} open {open_issue} settled {settled} published {published}")


if __name__ == "__main__":
    main()
