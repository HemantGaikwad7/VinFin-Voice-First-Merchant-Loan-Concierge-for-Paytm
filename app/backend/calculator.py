"""Deterministic loan maths. Every rupee figure the assistant speaks comes from here.

Two repayment frequencies [C4]:
  daily   — equal daily instalments auto-deducted from Paytm settlements; interest computed daily
  monthly — equal monthly EMIs collected by e-mandate every 30 days; interest computed monthly
"""
import math

RATE = 0.24            # 24% p.a., reducing balance                     [C2]
FEE_PCT = 0.02         # 2% processing fee                              [C3]
GST = 0.18
TENURES = [90, 180, 270, 365]
LATE_FEE = 50          # per day after the grace period                 [C5]
LATE_CAP = 1500        # per month
GRACE_DAYS = 3
FORECLOSE_PCT = 2      # % of outstanding principal                     [C6]
FORECLOSE_MIN_DAY = 31  # foreclosure allowed after 30 days             [C6]
MIN_AMOUNT = 10000
MIN_PREPAY = 1000
FREQS = ("daily", "monthly")
PERIOD_DAYS = {"daily": 1, "monthly": 30}
RECAP_DAY = {"daily": 21, "monthly": 60}   # demo "weekly / monthly update" point


def snap_tenure(days: int) -> int:
    return min(TENURES, key=lambda t: abs(t - days))


def clamp_amount(amount: int, limit: int) -> int:
    amount = int(round(amount / 1000.0)) * 1000
    return max(MIN_AMOUNT, min(amount, limit))


def _periods(days: int, freq: str) -> int:
    return days if freq == "daily" else max(1, round(days / 30))


def _rate(freq: str) -> float:
    return RATE / 365 if freq == "daily" else RATE / 12


def _instalment(amount: float, n: int, freq: str) -> int:
    r = _rate(freq)
    return math.ceil(amount * r / (1 - (1 + r) ** -n))


def _apr(net: float, inst: int, n: int, freq: str) -> float:
    """Periodic IRR of (receive net today, pay `inst` for `n` periods), annualised."""
    lo, hi = 1e-9, 0.5
    for _ in range(200):
        mid = (lo + hi) / 2
        pv = inst * (1 - (1 + mid) ** -n) / mid
        if pv > net:
            lo = mid
        else:
            hi = mid
    per_year = 365 if freq == "daily" else 12
    return round(mid * per_year * 100, 1)


def _simulate(amount: int, days: int, freq: str = "daily", extra: float = 0, extra_day: int = 0,
              close_day: int = 0, mode: str = "tenure") -> dict:
    """Period-by-period amortisation on the reducing balance [C2][C4]. Part-prepayment is free and is
    applied with the next instalment; foreclosure costs 2% of outstanding principal + GST, with interest
    accrued daily up to the closure day [C6]."""
    p = PERIOD_DAYS[freq]
    n = _periods(days, freq)
    r = _rate(freq)
    inst_amt = _instalment(amount, n, freq)
    extra_period = math.ceil(extra_day / p) if extra_day else 0
    bal = float(amount)
    rows = []
    k = 0
    while bal > 0.005 and k < n + 5:
        k += 1
        due = k * p
        opening = bal
        if close_day and close_day <= due:
            accrued = bal * RATE / 365 * (close_day - (k - 1) * p)
            fee = bal * FORECLOSE_PCT / 100 * (1 + GST)
            rows.append({"period": k, "day": close_day, "opening": opening, "instalment": 0.0, "interest": accrued,
                         "principal": bal, "extra": bal + accrued, "fee": fee, "closing": 0.0})
            bal = 0
            break
        interest = bal * r
        inst = min(inst_amt, bal + interest)
        principal = inst - interest
        bal -= principal
        pre = 0.0
        if extra and k == extra_period and bal > 0:
            pre = min(extra, bal)
            bal -= pre
            if mode == "emi" and bal > 0.005 and n - k > 0:
                inst_amt = math.ceil(bal * r / (1 - (1 + r) ** -(n - k)))
        rows.append({"period": k, "day": due, "opening": opening, "instalment": inst, "interest": interest,
                     "principal": principal, "extra": pre, "fee": 0.0, "closing": max(bal, 0.0)})
    return {
        "rows": rows,
        "days": rows[-1]["day"] if rows else 0,
        "interest": sum(x["interest"] for x in rows),
        "fee": sum(x["fee"] for x in rows),
        "paid": sum(x["instalment"] + x["extra"] + x["fee"] for x in rows),
        "inst_end": inst_amt,
    }


def quote(amount: int, days: int, avg_daily_sales: int, freq: str = "daily") -> dict:
    freq = freq if freq in FREQS else "daily"
    days = snap_tenure(days)
    n = _periods(days, freq)
    inst = _instalment(amount, n, freq)
    total = round(_simulate(amount, days, freq)["paid"])  # exact schedule (last instalment is smaller)
    fee = round(amount * FEE_PCT * (1 + GST))
    net = amount - fee
    period_sales = avg_daily_sales * PERIOD_DAYS[freq]
    return {
        "amount": amount,
        "freq": freq,
        "tenure_days": days,
        "months": round(days / 30),
        "periods": n,
        "instalment": inst,
        "total": total,
        "interest": total - amount,
        "fee": fee,
        "net": net,
        "cost": total - net,
        "apr": _apr(net, inst, n, freq),
        "pct": round(inst / period_sales * 100, 1) if period_sales else None,
        "rate": int(RATE * 100),
    }


def suggest_amount(avg_daily_sales: int, limit: int, days: int = 180, share: float = 0.05) -> int:
    """A comfortable amount: repayment around 5% of sales."""
    r = RATE / 365
    principal = avg_daily_sales * share * (1 - (1 + r) ** -days) / r
    principal = int(principal // 5000 * 5000)
    return max(MIN_AMOUNT, min(principal, limit))


def _monthly(rows: list) -> list:
    """Groups schedule rows into 30-day months (works for daily rows and monthly EMI rows)."""
    groups: dict[int, list] = {}
    for x in rows:
        groups.setdefault((x["day"] - 1) // 30, []).append(x)
    out = []
    for idx in sorted(groups):
        chunk = groups[idx]
        out.append({
            "month": idx + 1, "from_day": idx * 30 + 1, "to_day": chunk[-1]["day"],
            "instalments": round(sum(x["instalment"] for x in chunk)),
            "interest": round(sum(x["interest"] for x in chunk)),
            "principal": round(sum(x["principal"] for x in chunk if x["instalment"])),
            "extra": round(sum(x["extra"] for x in chunk)),
            "fee": round(sum(x["fee"] for x in chunk)),
            "closing": round(chunk[-1]["closing"]),
        })
    return out


def plan(amount: int, days: int, kind: str = "none", extra: int = 0, after_day: int = 0, mode: str = "tenure",
         freq: str = "daily") -> dict:
    """Original schedule vs a schedule with an extra payment ('part') or early closure ('close').

    Raises ValueError with a merchant-friendly reason when the request isn't allowed.
    """
    freq = freq if freq in FREQS else "daily"
    days = snap_tenure(days)
    base = _simulate(amount, days, freq)
    fee_upfront = round(amount * FEE_PCT * (1 + GST))
    result = {"kind": kind, "mode": mode, "freq": freq, "processing_fee": fee_upfront, "tenure_days": days,
              "instalment": _instalment(amount, _periods(days, freq), freq),
              "base": {"interest": round(base["interest"]), "paid": round(base["paid"]), "days": base["days"],
                       "monthly": _monthly(base["rows"])}}
    if kind == "none":
        result["monthly"] = result["base"]["monthly"]
        result["rows"] = _round_rows(base["rows"])
        return result

    after_day = int(after_day)
    if not 1 <= after_day < days:
        raise ValueError("after_day_range")
    if kind == "part":
        extra = int(extra)
        if extra < MIN_PREPAY:
            raise ValueError("extra_too_small")
        k = min(math.ceil(after_day / PERIOD_DAYS[freq]), len(base["rows"]))
        outstanding = base["rows"][k - 1]["closing"]
        if extra >= outstanding:  # paying everything off is a foreclosure [C6]
            kind = "close"
            result["converted_to_close"] = True
    if kind == "close":
        if after_day < FORECLOSE_MIN_DAY:
            raise ValueError("close_too_early")
        scen = _simulate(amount, days, freq, close_day=after_day + 1)
    else:
        scen = _simulate(amount, days, freq, extra=extra, extra_day=after_day, mode=mode)

    saved = base["interest"] - scen["interest"]
    result.update({
        "kind": kind, "extra": extra if kind == "part" else 0, "after_day": after_day,
        "scenario": {"interest": round(scen["interest"]), "paid": round(scen["paid"]), "days": scen["days"],
                     "fee": round(scen["fee"]), "inst_after": scen["inst_end"]},
        "interest_saved": round(saved),
        "foreclosure_fee": round(scen["fee"]),
        "net_saving": round(saved - scen["fee"]),
        "days_saved": base["days"] - scen["days"],
        "payoff": round(scen["rows"][-1]["extra"]) if kind == "close" else None,
        "monthly": _monthly(scen["rows"]),
        "rows": _round_rows(scen["rows"]),
    })
    return result


def _round_rows(rows: list) -> list:
    return [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in x.items()} for x in rows]


def recap(q: dict) -> dict:
    """Progress at the demo recap point: day 21 for daily repayment, after 2 EMIs for monthly."""
    day = RECAP_DAY[q["freq"]]
    paid_periods = day // PERIOD_DAYS[q["freq"]]
    paid = q["instalment"] * paid_periods
    return {"paid": paid, "remaining": q["total"] - paid, "days_left": q["tenure_days"] - day,
            "paid_periods": paid_periods, "periods_left": q["periods"] - paid_periods}
