from collections import defaultdict, deque
from decimal import Decimal

import numpy as np
import pandas as pd
from fastapi import HTTPException
from scipy.optimize import minimize


def lots(rows):
    """FIFO accounting in paise, with proportional allocation of brokerage per lot."""
    open_lots = defaultdict(deque)
    realised = Decimal(0)
    for r in rows:
        s = r["ticker"]
        n = r["quantity"]
        price = Decimal(r["price_paise"])
        fee = Decimal(r["fees_paise"])
        if r["side"] == "BUY":
            open_lots[s].append([n, price + fee / n])
        else:
            realised -= fee
            while n:
                if not open_lots[s]:
                    raise HTTPException(
                        422, "The sale exceeds shares owned on that date."
                    )
                count, basis = open_lots[s][0]
                sold = min(n, count)
                realised += sold * (price - basis)
                open_lots[s][0][0] -= sold
                if count == sold:
                    open_lots[s].popleft()
                n -= sold
    return {
        s: (sum(n for n, _ in l), float(sum(n * p for n, p in l) / 100))
        for s, l in open_lots.items()
        if l
    }, float(realised / 100)


def risk_stats(ret, weights, market):
    cov = ret.cov().values * 252
    portfolio = ret @ weights
    beta = portfolio.cov(market) / market.var() if market.var() > 0 else None
    opt = minimize(
        lambda w: float(w @ cov @ w),
        np.asarray(weights),
        method="SLSQP",
        constraints={"type": "eq", "fun": lambda w: w.sum() - 1},
        bounds=[(0.0, 1.0)] * len(weights),
    )
    return dict(
        vol=round(float(np.sqrt(weights @ cov @ weights)) * 100, 2),
        beta=round(float(beta), 3) if beta is not None else None,
        allocation=(100 * opt.x).round(2).tolist() if opt.success else None,
        correlation=ret.corr()
        .round(2)
        .astype(object)
        .where(ret.corr().notna(), None)
        .values.tolist(),
        n=len(ret),
    )


def account_view(rows, stocks, bars, indices, quotes):
    inventory, realised = lots(rows)
    positions = []
    sectors = defaultdict(float)
    total = 0.0
    cost = 0.0
    for sym, (n, basis) in inventory.items():
        price = quotes.get(sym, {}).get("price", stocks[sym]["price"])
        val = n * price
        sector = stocks[sym]["sector"]
        sectors[sector] += val
        total += val
        cost += basis
        positions.append(
            dict(
                symbol=sym,
                quantity=n,
                cost=round(basis, 2),
                value=round(val, 2),
                price=price,
                sector=sector,
                pnl=round(val - basis, 2),
            )
        )
    result = dict(
        positions=positions,
        history=rows,
        value=round(total, 2),
        invested=round(cost, 2),
        realised=round(realised, 2),
        unrealised=round(total - cost, 2),
        sectors=sectors,
        stats=None,
        comparison=[],
    )
    benchmarks = {
        i["company"]: dict(i["history"])
        for i in indices
        if i["company"] in ("NIFTY 50", "NIFTY 500")
    }
    if total and len(positions) <= 60:
        returns = (
            pd.DataFrame({s: {r[0]: r[6] for r in bars[s]} for s in inventory})
            .sort_index()
            .pct_change(fill_method=None)
        )
        market = pd.Series(benchmarks["NIFTY 50"]).pct_change(fill_method=None)
        sample = returns.reindex(market.index).dropna().tail(126)
        if len(sample) >= 25:
            weights = np.array([p["value"] / total for p in positions])
            result["stats"] = risk_stats(sample, weights, market.loc[sample.index])
    # Match each external cash flow to a fractional price-index purchase or sale.
    if rows:
        symbols = {r["ticker"] for r in rows}
        prices = {s: {a[0]: a[4] for a in bars[s]} for s in symbols}
        qty = defaultdict(int)
        cash = 0.0
        units = {s: 0.0 for s in benchmarks}
        by_date = defaultdict(list)
        for t in rows:
            by_date[t["trade_date"]].append(t)
        dates = sorted(set.intersection(*(set(h) for h in benchmarks.values())))
        if not set(by_date) <= set(dates):
            return result
        for day in dates:
            if day < rows[0]["trade_date"]:
                continue
            for t in by_date[day]:
                delta = t["quantity"] * (1 if t["side"] == "BUY" else -1)
                qty[t["ticker"]] += delta
                flow = (delta * t["price_paise"] + t["fees_paise"]) / 100
                cash += flow
                for name, h in benchmarks.items():
                    units[name] += flow / h[day]
            if any(day not in prices[s] for s, n in qty.items() if n):
                continue
            value = sum(n * prices[s][day] for s, n in qty.items() if n)
            result["comparison"].append(
                [
                    day,
                    round(value - cash, 2),
                    *[
                        round(units[k] * benchmarks[k][day] - cash, 2)
                        for k in ["NIFTY 50", "NIFTY 500"]
                    ],
                ]
            )
    return result
