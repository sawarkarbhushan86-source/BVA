"""One-page, reproducible company brief from the same validated research generation."""

from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas


def brief(s, date, forecast, validation, statement):
    buf = BytesIO()
    pdf = Canvas(buf, pagesize=A4)
    pdf.setTitle("Bharat Value AI | " + s["symbol"] + " | " + date)
    navy = "#101e36"
    blue = "#2250cf"
    soft = "#5b6983"
    line = "#dce3ef"

    def label(x, y, text, size=10, color=navy, bold=False, right=False):
        pdf.setFillColor(HexColor(color))
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        fn = pdf.drawRightString if right else pdf.drawString
        fn(x, 842 - y, str(text).encode("cp1252", "replace").decode("cp1252"))

    def rect(x, y, w, h, color):
        pdf.setFillColor(HexColor(color))
        pdf.rect(x, 842 - y - h, w, h, stroke=0, fill=1)

    def val(n, u=""):
        return f"{n:,.2f}" + u if n is not None else "N/A"

    def link(x, y, name, url):
        label(x, y, name, 8, blue)
        pdf.linkURL(
            url,
            (x, 841 - y, x + pdf.stringWidth(name, "Helvetica", 8), 851 - y),
            relative=0,
        )

    def block(x, y, title, items):
        label(x, y, title, 12, navy, True)
        for i, (name, value) in enumerate(items):
            top = y + 14 + i * 20
            rect(x, top, 248, 0.6, line)
            label(x, top + 13, name, 9, soft)
            label(x + 248, top + 13, value, 9, navy, True, True)

    rect(0, 0, 596, 53, navy)
    label(35, 32, "BHARAT VALUE AI    /    EQUITY RESEARCH", 11, "#ffffff", True)
    label(560, 32, "NSE CLOSE   " + date + "   15:30 IST", 9, "#bdd1ff", True, True)
    name = s["name"]
    label(
        35,
        87,
        name,
        min(20, 490 / max(1, pdf.stringWidth(name, "Helvetica-Bold", 1))),
        navy,
        True,
    )
    label(35, 106, s["symbol"] + "    /    " + s["sector"], 10, soft)
    for i, (key, v) in enumerate(
        [
            ("CLOSE (INR)", val(s["price"])),
            ("RANK", str(s["rank"]) + " / 500"),
            ("SCORE", str(s["score"])),
            (
                "NEWS TONE",
                {1: "Positive", 0: "Neutral", -1: "Negative", None: "N/A"}[s["tone"]],
            ),
        ]
    ):
        x = 35 + i * 132
        rect(x, 120, 128, 52, "#eff4ff")
        label(x + 10, 136, key, 8, blue, True)
        label(x + 10, 161, v, 14, navy, True)
    points = s["history"][-252:]
    low = min(r[1] for r in points)
    high = max(r[1] for r in points)
    label(35, 196, "Closing price  /  INR", 11, navy, True)
    label(560, 196, f"{len(points)} sessions", 9, soft, False, True)
    for i in range(3):
        rect(35, 213 + 39 * i, 450, 0.6, line)
        label(558, 216 + i * 39, val(high - (high - low) * i / 2), 9, soft, False, True)
    chart = pdf.beginPath()
    for i, (_, price) in enumerate(points):
        x = 35 + 450 * i / (len(points) - 1)
        y = 842 - 291 + (price - low) * 78 / (high - low or 1)
        (chart.lineTo if i else chart.moveTo)(x, y)
    pdf.setStrokeColor(HexColor(blue))
    pdf.setLineWidth(1.2)
    pdf.drawPath(chart)
    label(35, 306, points[0][0], 8, soft)
    label(485, 306, points[-1][0], 8, soft, False, True)
    m = s["metrics"]
    a = statement.get("annual", [{}])[-1]
    block(
        35,
        335,
        "Financials  /  " + a.get("period", "Unavailable"),
        [
            ("Sales or revenue (INR crore)", val(a.get("Sales", a.get("Revenue")))),
            ("Net profit (INR crore)", val(a.get("Net Profit"))),
            ("Free cash flow (INR crore)", val(m["fcf"])),
            ("ROE", val(m["roe"], "%")),
            ("ROCE", val(m["roce"], "%")),
            ("Debt / equity", val(m["de"], "x")),
        ],
    )
    block(
        312,
        335,
        "Valuation & risk",
        [
            ("P/E (TTM)", val(m["pe"], "x")),
            ("Sector median P/E", val(m["sectorPE"], "x")),
            ("Price / book", val(m["pb"], "x")),
            ("Annualized volatility", val(s["vol"], "%")),
            ("Beta vs. Nifty 50", val(s["beta"])),
            ("Maximum drawdown", val(s["drawdown"], "%")),
        ],
    )
    label(35, 495, "Experimental XGBoost returns", 12, navy, True)
    for i, h in enumerate(("7", "30", "90")):
        x = 35 + 177 * i
        row = forecast.get(h)
        rect(x, 507, 170, 54, "#f3f5fa")
        label(x + 9, 523, h + " sessions", 9, soft)
        if row:
            label(x + 9, 540, val(row["return"], "%"), 11, blue, True)
            label(
                x + 9,
                554,
                "Range " + val(row["low"], "%") + " to " + val(row["high"], "%"),
                8,
                soft,
            )
        else:
            label(x + 9, 540, "Unavailable")
    label(35, 584, "Largest rank contributions", 10, navy, True)
    label(
        35,
        600,
        "    /    ".join(f"{d['name']}  {d['shap']:+.3f}" for d in s["drivers"][:3]),
        9,
        soft,
    )
    label(35, 625, "Research notes", 11, navy, True)
    notes = [
        "Flags from available fields only. "
        + (" · ".join(s["flags"]) or "No configured threshold triggered."),
        "News tone covers "
        + str(len(s["news"]))
        + " linked items. Model ranges use historical 10th and 90th percentile residuals.",
        "The 30-session rank correlation was "
        + str(validation["horizons"]["30"]["models"]["XGBRanker"]["ic"])
        + ". Folds overlap in return windows. Corporate actions and exits can distort results.",
        "The financial and sentiment overlays are untested. This research does not recommend any trade.",
    ]
    y = 641
    for note in notes:
        for l in simpleSplit(note, "Helvetica", 9, 522):
            label(35, y, l, 9, soft)
            y += 12
        y += 2
    rect(35, 738, 525, 0.6, line)
    label(35, 756, "SOURCES", 8, navy, True)
    link(35, 773, "Statements and valuation", s["url"])
    link(
        175,
        773,
        "Yahoo Finance historical series",
        "https://finance.yahoo.com/quote/"
        + s["symbol"].replace("&", "%26")
        + ".NS/history/",
    )
    link(
        345,
        773,
        "NSE closing file",
        "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_"
        + "".join(reversed(date.split("-")))
        + ".csv",
    )
    if s["news"]:
        link(
            35,
            790,
            "Latest linked item  /  "
            + s["news"][0]["date"][:10]
            + "  /  "
            + s["news"][0]["source"],
            s["news"][0]["url"],
        )
    label(
        35,
        812,
        "Statements retrieved "
        + statement.get("retrieved", "unknown")
        + "   |   Data can be revised. Verify figures with filings.",
        8,
        soft,
    )
    pdf.save()
    return buf.getvalue()
