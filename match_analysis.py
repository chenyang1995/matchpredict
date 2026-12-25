"""Score distributions and pre-match diagnostics."""
import math
from statistics import mean

LABELS = ("主胜", "平", "客胜")


def percentages(values):
    total = sum(values)
    out = [round(100*x/total, 1) for x in values]
    i = out.index(max(out))
    out[i] = round(out[i] + 100 - sum(out), 1)
    return out


def score_markets(lh, la, rho, line, correction, outcome=None):
    """Keep the 7+ tail, and align result marginals to the production forecast."""
    total = [0.] * 8
    try:
        line = int(str(line).strip())
    except (ValueError, TypeError):
        line = None
    margins = [0., 0., 0.]
    ties = []
    def masses(rate):
        a = [math.exp(-rate)]
        for n in range(1, 24):
            a.append(a[-1]*rate/n)
        return a
    cells = []
    base_outcomes = [0., 0., 0.]
    away = masses(la)
    for i, ph in enumerate(masses(lh)):
        for j, pa in enumerate(away):
            p = ph*pa*max(.01, correction(i, j, lh, la, rho))
            result = 0 if i > j else 1 if i == j else 2
            base_outcomes[result] += p
            cells.append((i,j,p,result))
    # Preserve relative score probabilities within each 1X2 result.
    weights = [1.] * 3
    if outcome is not None and all(base_outcomes):
        weights = [target/base for target,base in zip(outcome,base_outcomes)]
    expected_home = expected_away = 0.
    score_weights = []
    for i,j,p,result in cells:
        p *= weights[result]
        score_weights.append((i, j, p))
        expected_home += i*p
        expected_away += j*p
        total[min(i+j,7)] += p
        if i == j and i < 3:
            ties.append(p)
        if line is not None:
            margins[0 if i+line>j else 1 if i+line==j else 2] += p
    # With buckets 0–6 and 7+, there are seven adjacent pairs, including 6–7+.
    span = max(range(len(total)-1), key=lambda i: total[i]+total[i+1])
    mass = sum(total)
    top_scores = sorted(score_weights, key=lambda cell: cell[2], reverse=True)[:3]
    both_no_draw = sum(p for h,a,p in score_weights if h and a and h!=a)/mass
    source = "legacy-direction-conditioned-dc" if outcome is not None else "legacy-unconditioned-dc"
    expected = ([round(expected_home/mass,2),round(expected_away/mass,2)]
                if outcome is not None else [round(lh,2),round(la,2)])
    # Keep displayed aggregates consistent with the displayed 8 normalized buckets.
    display_totals = percentages(total)
    return dict(both_no_draw=round(100*both_no_draw,1),scores=[[h, a, round(p * 100 / mass, 1)] for h, a, p in top_scores],
                totals=display_totals, low=round(sum(display_totals[:3]),1),
                span=span, span_pct=round(sum(display_totals[span:span+2]),1),
                line=line, handicap=percentages(margins) if line is not None else [],
                ties=[round(p*100/sum(total),1) for p in ties],
                expected=expected, direction_expected=expected, score_expected=expected,
                direction_source="legacy-direction-model", expected_source=source,
                handicap_source=source, score_total_source=source, score_model_status="legacy")


def form_signal(home, away):
    # No prices, home advantage or target match. Cross both recent scoring rates.
    if min(len(home), len(away)) < 3:
        return None
    def side(games):
        return [round(mean(g[i] for g in games),2) for i in (2,3)]
    h, a = side(home), side(away)
    diff = ((h[0]+a[1])-(a[0]+h[1]))/2
    return dict(home=h, away=a, sizes=[len(home),len(away)],
                pick="接近" if abs(diff)<.35 else ("主胜" if diff>0 else "客胜"))


def diagnostic(markets, row, form, games):
    unique = set(games)
    freq = round(sum(g[2]==g[3] for g in unique)*100/len(unique),1) if unique else None
    model, market = row.get("model_points"), row.get("market_points")
    votes = [max(d, key=d.get) if d else None for d in (model, market)] + [form and form["pick"]]
    draw = (row.get("points") or {}).get("平") if row.get("pick") else None
    reasons = []
    if sum(markets["expected"]) <= 2.4:
        reasons.append("预期总进球偏低")
    if abs(markets["expected"][0]-markets["expected"][1]) <= .35:
        reasons.append("双方进攻预期接近")
    if form and form["pick"] == "接近":
        reasons.append("近期净胜球接近")
    if freq is not None and len(unique) >= 100 and freq >= 28:
        reasons.append("同组赛果平局较多")
    if row.get("_needs") and all(row["_needs"].get(x)=="must_draw" for x in ("home","away")):
        reasons.append("双方有保平需求")
    flags=(row.get("seven") or {}).get("tags",[])
    if "防平" in flags:
        reasons.append("七维模型提示防平")
    warning = "防平" in flags or "平" in (row.get("pick") or []) or (draw is not None and draw >= 25)
    return dict(**markets, form=form, votes=votes, draw=draw, draw_alert=warning,
                reasons=reasons, sample=len(unique), freq=freq)


def record(history, rows, stamp):
    """One first observation per fixture. Do not replace it after a new scan."""
    saved = history.setdefault("diagnostics", [])
    known = {p["api_fixture_id"] for p in saved}
    for r in rows:
        fid = r.get("api_fixture_id")
        if (not fid or fid in known or not r.get("analysis") or not r.get("pick") or r.get("started")
                or r["kickoff"] <= stamp.strftime("%Y-%m-%d %H:%M")):
            continue
        saved.append({k:r.get(k) for k in ("api_fixture_id","kickoff","match_no","home","away",
                     "analysis","odds","handicap","injury","lineup_confirmed","single_pick","pick",
                     "model_points","market_points","points","confidence","qualified")} |
                     {"at":stamp.isoformat(timespec="seconds")})
        known.add(fid)


def payout(order):
    """An n-way ticket splits the stake over all n elementary combinations."""
    from decimal import Decimal, ROUND_HALF_EVEN
    legs = order["legs"]
    units = 2 * math.prod(len(l["pick"]) for l in legs)
    if not legs or not units or order["stake"] % units:
        return None
    value = Decimal(2)
    refund_factor = 1
    for leg in legs:
        result = leg.get("result")
        if not result:
            return None
        if result == "void":
            refund_factor *= len(leg["pick"])
            continue
        if result not in leg["pick"]:
            return 0.
        price = leg.get("odds",{}).get(dict(zip(LABELS,("home","draw","away")))[result])
        if not price or price <= 1:
            return None
        value *= Decimal(str(price))
    value = value.quantize(Decimal(".01"), rounding=ROUND_HALF_EVEN)
    count = sum(l["result"]!="void" for l in legs)
    if count > 1:
        value = min(value, Decimal(200000 if count<=3 else 500000 if count<=5 else 1000000))
    if value>10000:
        value -= (value*Decimal("0.2")).quantize(Decimal(".01"), rounding=ROUND_HALF_EVEN)
    return round(float(value)*refund_factor*(order["stake"]//units),2)
