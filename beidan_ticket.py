"""Beidan ticket math for research settlement.
Uses official draw SP only. Pre-match SP is not a settlement price.
Handicap line follows the stored official value: -1 means the home side gives one goal.
Score tails use 胜其它 / 平其它 / 负其它. 胜其他 is accepted as the same tail.
"""
from decimal import Decimal, ROUND_HALF_EVEN
from itertools import combinations, product

RETURN_RATE = Decimal("0.65")
BASE_PRICE = Decimal("2")
TAX_THRESHOLD = Decimal("10000")
TAX_RATE = Decimal("0.20")
# Commonly published single-bet cap. A later official notice overrides this.
MAX_SINGLE_BET_BONUS = Decimal("5000000")
PLAYS = {"handicap", "score", "goals", "half_full", "odd_even"}
TAIL = {"胜其他": "胜其它", "平其他": "平其它", "负其他": "负其它"}

def money(value):
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)

def norm(value):
    text = str(value)
    return TAIL.get(text, text)

def judge(play, home, away, line=0, half=None):
    from beidan import result_for
    if play not in PLAYS:
        return None
    score = (int(home), int(away))
    half_score = tuple(half) if half else None
    return result_for(play, score, int(line or 0), half_score)

def winning_sps(bet, actual):
    """Return draw SP values that hit. A void match returns [1]. A miss returns []."""
    if not isinstance(actual,dict) or not actual:
        raise ValueError("赛果待核验，不得视为作废")
    if actual.get("valid") is False or actual.get("void"):
        return [Decimal("1")]
    play = bet.get("play") or bet.get("play_type")
    play = {"rangqiu": "handicap", "total": "goals", "halffull": "half_full", "updown": "odd_even"}.get(play, play)
    result = judge(play, actual["h"], actual["a"], bet.get("line", bet.get("rang", 0)), (actual.get("half_h"), actual.get("half_a")) if "half_h" in actual else None)
    if result is None:
        return []
    selections = {norm(k): Decimal(str(v)) for k, v in (bet.get("selections") or {}).items()}
    price = selections.get(norm(result))
    if price is None or price <= 0:
        return []
    return [price]

def single_bonus(sp_list, stake=BASE_PRICE, multiple=1):
    prod = Decimal("1")
    for sp in sp_list:
        price = Decimal(str(sp))
        if price <= 0:
            price = Decimal("1")
        prod *= price
    bonus = money(Decimal(str(stake)) * prod * RETURN_RATE * Decimal(int(multiple)))
    return min(bonus, MAX_SINGLE_BET_BONUS)

def tax_net(pre_tax):
    pre = money(pre_tax)
    tax = money(pre * TAX_RATE) if pre > TAX_THRESHOLD else Decimal("0.00")
    return tax, money(pre - tax)

def calc_ticket(match_bets, actual_results, min_k, max_k, multiple=1, stake=BASE_PRICE):
    if len(match_bets) != len(actual_results):
        raise ValueError("投注场次和实际赛果数量不一致")
    if min_k < 1 or max_k < min_k or max_k > len(match_bets):
        raise ValueError("过关范围无效")
    win_sp = [winning_sps(bet, act) for bet, act in zip(match_bets, actual_results)]
    details = []
    total_pre = Decimal("0")
    total_tax = Decimal("0")
    total_net = Decimal("0")
    n = len(match_bets)
    bets = 0
    for k in range(min_k, max_k + 1):
        for idx in combinations(range(n), k):
            groups = [win_sp[i] for i in idx]
            # A missed leg drops that combination. Void legs already contribute SP 1.
            if any(len(item) == 0 for item in groups):
                # Count the attempted combinations for cost even when they miss.
                miss_units = 1
                for i in idx:
                    miss_units *= max(1, len(match_bets[i].get("selections") or {}))
                bets += miss_units
                continue
            for seq in product(*groups):
                pre = single_bonus(seq, stake, multiple)
                tax, net = tax_net(pre)
                total_pre += pre
                total_tax += tax
                total_net += net
                bets += 1
                details.append({"match_idx": idx, "sp": [str(x) for x in seq], "pre_tax": float(pre), "tax": float(tax), "net": float(net)})
            # product() only emits winning selection combos. Add the losing selection combos to cost.
            units = 1
            for i in idx:
                units *= max(1, len(match_bets[i].get("selections") or {}))
            won = 1
            for item in groups:
                won *= len(item)
            bets += units - won
    cost = money(Decimal(bets) * Decimal(str(stake)) * Decimal(int(multiple)))
    return {
        "details": details,
        "bets": bets,
        "cost": float(cost),
        "pre_tax": float(money(total_pre)),
        "tax": float(money(total_tax)),
        "net_bonus": float(money(total_net)),
        "profit": float(money(total_net - cost)),
    }

def paper_settle(parts, stake=Decimal("100"), units=None):
    """Research portfolio: split the paper stake across selected combinations.
    parts items are (hit, draw_sp, restore_count, void). A void leg uses SP 1
    and restores its pick count, matching the existing Beidan paper ledger.
    """
    stake = Decimal(str(stake))
    if not parts:
        return None
    if all(item[3] for item in parts):
        return {"status": "void", "cost": float(stake), "return": float(stake), "net": 0.0, "hit": None}
    if units is None:
        units = 1
        for item in parts:
            units *= max(1, int(item[2]))
    hit = all(item[0] for item in parts)
    if not hit:
        payout = Decimal("0")
    else:
        multiple = Decimal("1")
        restored = 1
        for item in parts:
            multiple *= Decimal(str(item[1]))
            restored *= max(1, int(item[2]))
        payout = money(stake / Decimal(units) * Decimal(restored) * multiple * RETURN_RATE)
    return {"status": "settled", "cost": float(stake), "return": float(payout), "net": float(money(payout - stake)), "hit": hit}
