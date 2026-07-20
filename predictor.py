"""
Simple expense prediction using linear regression over historical monthly totals.
Falls back to a trailing average when there isn't enough history for a trend fit.
"""
import numpy as np
import pandas as pd


def build_monthly_series(expenses):
    """expenses: list of dicts with 'date' (iso str) and 'amount'."""
    if not expenses:
        return pd.Series(dtype=float)

    df = pd.DataFrame(expenses)
    df["date"] = pd.to_datetime(df["date"])
    df["month"] = df["date"].dt.to_period("M")
    monthly = df.groupby("month")["amount"].sum()
    monthly.index = monthly.index.to_timestamp()
    return monthly.sort_index()


def predict_next_month(expenses):
    """
    Returns dict: {
        'predicted_amount': float or None,
        'method': 'linear_regression' | 'average' | 'insufficient_data',
        'monthly_totals': {month_str: amount, ...},
        'trend': 'increasing' | 'decreasing' | 'stable' | None
    }
    """
    monthly = build_monthly_series(expenses)

    result = {
        "predicted_amount": None,
        "method": "insufficient_data",
        "monthly_totals": {str(k.strftime("%Y-%m")): round(float(v), 2) for k, v in monthly.items()},
        "trend": None,
    }

    if len(monthly) == 0:
        return result

    if len(monthly) == 1:
        result["predicted_amount"] = round(float(monthly.iloc[0]), 2)
        result["method"] = "average"
        result["trend"] = "stable"
        return result

    if len(monthly) < 3:
        # Not enough points for a stable regression; use average of available months
        avg = float(monthly.mean())
        result["predicted_amount"] = round(avg, 2)
        result["method"] = "average"
        result["trend"] = "stable"
        return result

    # Linear regression: x = month index, y = total spend
    x = np.arange(len(monthly))
    y = monthly.values.astype(float)

    slope, intercept = np.polyfit(x, y, 1)
    next_x = len(monthly)
    prediction = slope * next_x + intercept
    prediction = max(prediction, 0)  # never predict negative spend

    if slope > y.mean() * 0.02:
        trend = "increasing"
    elif slope < -y.mean() * 0.02:
        trend = "decreasing"
    else:
        trend = "stable"

    result["predicted_amount"] = round(float(prediction), 2)
    result["method"] = "linear_regression"
    result["trend"] = trend
    return result


def category_breakdown(expenses):
    """Returns dict {category: total_amount} sorted descending."""
    if not expenses:
        return {}
    df = pd.DataFrame(expenses)
    totals = df.groupby("category")["amount"].sum().sort_values(ascending=False)
    return {k: round(float(v), 2) for k, v in totals.items()}
