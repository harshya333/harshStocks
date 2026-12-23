"""Labelled sanity set for the rule-based news classifier.  python -m ml_pipeline.test_news_classifier"""
from .news_events import classify

CASES = [  # (headline, expected polarity sign for Indian equities, expected category)
    ("RBI cuts repo rate by 25 bps to 5.25%", +1, "rbi_policy"),
    ("RBI hikes repo rate by 50 bps, signals more tightening", -1, "rbi_policy"),
    ("RBI releases 2026 list of Domestic Systemically Important Banks", 0, "rbi_admin"),
    ("Crude oil prices surge 5% on Middle East tension", -1, "crude"),
    ("Oil prices extend losses, hover near three-month lows", +1, "crude"),
    ("India CPI inflation eases to 3.1% in October", +1, "inflation"),
    ("Retail inflation rises to 6.2%, above RBI tolerance band", -1, "inflation"),
    ("FIIs sell Rs 4,000 crore as rupee hits record low", -1, "fii_dii"),
    ("FPIs turn net buyers, pump Rs 12,000 crore into equities", +1, "fii_dii"),
    ("Infosys Q2 net profit beats estimates, raises guidance", +1, "earnings"),
    ("HDFC Bank shares fall despite strong Q2 results", -1, "earnings"),
    ("Reliance Q3 results miss Street estimates", -1, "earnings"),
    ("Fed signals rate cut in December as inflation cools", +1, "us_fed"),
    ("Dollar climbs as Fed hike bets rise", -1, "us_fed"),
    ("US imposes new tariffs on Indian goods", -1, "trade_policy"),
    ("L&T bags order worth Rs 5,000 crore", +1, "order_win"),
    ("SEBI imposes penalty on brokerage firm", -1, "sebi"),
    ("Rupee hits record low against dollar", -1, "currency"),
    ("Rupee retreats with stocks as rally takes a breather", -1, "currency"),
    ("Sensex, Nifty rise as crude cools", +1, "crude"),
]

def main():
    ok = 0
    for h, sign, cat in CASES:
        c = classify(h, 0.8)
        got = 0 if abs(c["polarity"]) < 0.2 else (1 if c["polarity"] > 0 else -1)
        good = got == sign and c["category"] == cat
        ok += good
        print(f"{'OK ' if good else 'BAD'} {h[:58]:58s} cat={c['category']:12s}(exp {cat:12s}) pol={c['polarity']:+.2f} (exp {sign:+d})")
    print(f"\n{ok}/{len(CASES)} correct")
    return ok, len(CASES)

if __name__ == "__main__":
    main()
