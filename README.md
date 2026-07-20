# Ledger — Smart Expense Tracker

A full-stack Flask expense tracker with authentication, analytics, expense
forecasting, budget alerts, and PDF/Excel export.

## Features

- **User authentication** — register/login/logout (Flask-Login, hashed passwords)
- **Expense CRUD** — add, edit, delete, filter by category/month
- **Dashboard** — this-month total, all-time total, category pie chart,
  monthly trend line chart (Plotly)
- **Expense prediction** — forecasts next month's spend using linear
  regression over monthly totals (falls back to an average with <3 months
  of data)
- **Category-wise graphs** — pie and bar charts by category
- **Budget alerts** — set an overall or per-category monthly limit; banners
  appear at 80% (warning) and 100%+ (over budget)
- **Export PDF** — polished report with summary, category breakdown +
  chart, monthly totals, and recent transactions (ReportLab + Matplotlib)
- **Export Excel** — multi-sheet workbook (Expenses / Category Summary /
  Monthly Summary) with an embedded bar chart (pandas + openpyxl)

## Tech Stack

Python · Flask · Flask-SQLAlchemy · Flask-Login · SQLite · Pandas · NumPy ·
Plotly · Matplotlib · ReportLab · openpyxl

## Setup

```bash
# 1. Create a virtual environment (recommended)
python3 -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the app
python app.py
```

The app starts at **http://localhost:5000**. The SQLite database is created
automatically at `instance/expenses.db` on first run.

## Project Structure

```
expense_tracker/
├── app.py                 # Flask app + all routes
├── config.py               # App config, category list
├── models.py                # SQLAlchemy models: User, Expense, Budget
├── requirements.txt
├── utils/
│   ├── predictor.py         # Monthly aggregation + linear regression forecast
│   └── export.py            # PDF (ReportLab) and Excel (openpyxl) generation
├── templates/               # Jinja2 templates
├── static/css/style.css     # Styling
└── instance/                # SQLite DB lives here (auto-created)
```

## Notes on the prediction model

`utils/predictor.py` groups expenses by calendar month and fits a simple
linear regression (`numpy.polyfit`, degree 1) over the monthly totals to
project next month's spend, and classifies the trend as increasing,
decreasing, or stable. With fewer than 3 months of history it falls back to
a plain average, since a 1–2 point regression isn't a meaningful trend.

## Security notes for production use

This is built for local/learning use. Before deploying publicly:
- Set a real `SECRET_KEY` via environment variable (already read from
  `os.environ`, currently defaults to a dev key)
- Switch `SQLALCHEMY_DATABASE_URI` to Postgres for concurrent users
- Turn off `debug=True` in `app.run()`
- Add HTTPS and rate limiting on login/register
