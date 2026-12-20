"""Align listed companies on common, completed trading sessions."""

from fastapi import HTTPException

WINDOWS = {21, 63, 126, 252}


def comparison(symbols, sessions, snapshot, stocks, bars):
    codes = [s.strip().upper() for s in symbols.split(",")]
    if (
        not 2 <= len(codes) <= 4
        or any(not s for s in codes)
        or len(set(codes)) != len(codes)
    ):
        raise HTTPException(422, "Choose two to four different companies.")
    if any(s not in stocks for s in codes):
        raise HTTPException(404, "Symbol outside coverage.")
    if sessions not in WINDOWS:
        raise HTTPException(422, "Choose 21, 63, 126 or 252 sessions.")
    # Use the identical start and end date for every return and the same
    # corporate-action basis as the individual stock's return calculations.
    series = {
        s: {
            row[0]: row[6]
            for row in bars[s]
            if row[0] <= snapshot["date"] and row[6] > 0
        }
        for s in codes
    }
    dates = sorted(set.intersection(*(set(v) for v in series.values())))[
        -sessions - 1 :
    ]
    if len(dates) < 2:
        raise HTTPException(422, "No overlapping price history.")
    companies = []
    for symbol in codes:
        stock = stocks[symbol]
        points = series[symbol]
        baseline = points[dates[0]]
        returns = [round(100 * (points[day] / baseline - 1), 4) for day in dates]
        companies.append(
            {
                **{
                    k: stock[k]
                    for k in (
                        "symbol",
                        "company",
                        "sector",
                        "price",
                        "metrics",
                        "rank",
                        "score",
                        "tone",
                        "beta",
                        "vol",
                        "drawdown",
                        "rsi",
                        "priceBasis",
                        "url",
                    )
                },
                "returns": returns,
                "return": returns[-1],
            }
        )
    return {
        "date": snapshot["date"],
        "requested": sessions,
        "sessions": len(dates) - 1,
        "dates": dates,
        "companies": companies,
    }
