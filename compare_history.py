"""Weekly walk-forward ablation using only time-stamped league scores."""
from datetime import datetime, timedelta
from statistics import mean
import comparison
import pipeline as mp


def replay():
    pairs = []
    for block in mp.load("league_fixtures.json", {}).values():
        games = sorted([(g["h"], g["a"], g["gh"], g["ga"], datetime.fromisoformat(g["t"]))
                        for g in block["rows"]], key=lambda g: g[-1])
        if len(games) < 160:
            continue
        cutoff = games[-60][-1].replace(hour=0, minute=0, second=0)
        while cutoff <= games[-1][-1]:
            past = [g for g in games if g[-1] < cutoff - timedelta(hours=3)]
            end = cutoff + timedelta(days=7)
            batch = [g for g in games if cutoff <= g[-1] < end]
            fit = mp.fit_dixon_coles(past, cutoff) if batch else None
            cutoff = end
            if not fit:
                continue
            for h, a, gh, ga, kickoff in batch:
                params = mp.lambdas_from_fit(fit, h, a)
                if not params:
                    continue
                sides = []
                for team in (h, a):
                    recent = [g for g in past if team in g[:2]][-5:]
                    form = [comparison.clip((g[2]-g[3])*(1 if g[0]==team else -1)) for g in recent]
                    sides.append(dict(form=mean(form), rest=(kickoff-recent[-1][-1]).total_seconds()/86400))
                base = mp.score_matrix(*params)
                pairs.append(dict(old=base, new=comparison.forecast(base, {}, sides)["prob"],
                                  result=mp.result_label(gh,ga)))
    return comparison.summary(pairs)


if __name__ == "__main__":
    result = replay()
    print(result)
    mp.save("comparison-backtest.json", result)
