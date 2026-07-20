import os
from datetime import datetime, date
from calendar import monthrange

from flask import Flask, render_template, redirect, url_for, request, flash, send_file, jsonify
from flask_login import (
    LoginManager, login_user, logout_user, login_required, current_user
)
import plotly.graph_objs as go
import plotly.utils
import json

from config import Config, BASE_DIR
from models import db, User, Expense, Budget
from utils.predictor import predict_next_month, category_breakdown, build_monthly_series
from utils.export import generate_pdf_report, generate_excel_report


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    os.makedirs(os.path.join(BASE_DIR, "instance"), exist_ok=True)

    db.init_app(app)

    login_manager = LoginManager()
    login_manager.login_view = "login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    with app.app_context():
        db.create_all()

    register_routes(app)
    return app


def register_routes(app):

    # ---------- Auth ----------

    @app.route("/")
    def index():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm_password", "")

            if not username or not email or not password:
                flash("All fields are required.", "danger")
                return redirect(url_for("register"))
            if password != confirm:
                flash("Passwords do not match.", "danger")
                return redirect(url_for("register"))
            if len(password) < 6:
                flash("Password must be at least 6 characters.", "danger")
                return redirect(url_for("register"))
            if User.query.filter_by(username=username).first():
                flash("Username already taken.", "danger")
                return redirect(url_for("register"))
            if User.query.filter_by(email=email).first():
                flash("Email already registered.", "danger")
                return redirect(url_for("register"))

            user = User(username=username, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash("Account created! Please log in.", "success")
            return redirect(url_for("login"))

        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = User.query.filter_by(username=username).first()

            if user and user.check_password(password):
                login_user(user)
                flash(f"Welcome back, {user.username}!", "success")
                next_page = request.args.get("next")
                return redirect(next_page or url_for("dashboard"))
            flash("Invalid username or password.", "danger")

        return render_template("login.html")

    @app.route("/logout")
    @login_required
    def logout():
        logout_user()
        flash("You've been logged out.", "info")
        return redirect(url_for("login"))

    # ---------- Helpers ----------

    def get_user_expenses(user_id):
        expenses = Expense.query.filter_by(user_id=user_id).order_by(Expense.date.desc()).all()
        return [e.to_dict() for e in expenses]

    def current_month_range():
        today = date.today()
        start = date(today.year, today.month, 1)
        end = date(today.year, today.month, monthrange(today.year, today.month)[1])
        return start, end

    def compute_budget_alerts(user_id):
        start, end = current_month_range()
        month_expenses = Expense.query.filter(
            Expense.user_id == user_id, Expense.date >= start, Expense.date <= end
        ).all()

        overall_spend = sum(e.amount for e in month_expenses)
        cat_spend = {}
        for e in month_expenses:
            cat_spend[e.category] = cat_spend.get(e.category, 0) + e.amount

        budgets = Budget.query.filter_by(user_id=user_id).all()
        alerts = []
        for b in budgets:
            spend = overall_spend if b.category == "Overall" else cat_spend.get(b.category, 0)
            if b.monthly_limit <= 0:
                continue
            pct = spend / b.monthly_limit * 100
            if pct >= 100:
                alerts.append({"category": b.category, "level": "danger", "pct": round(pct, 1),
                                "spend": spend, "limit": b.monthly_limit})
            elif pct >= 80:
                alerts.append({"category": b.category, "level": "warning", "pct": round(pct, 1),
                                "spend": spend, "limit": b.monthly_limit})
        return alerts

    # ---------- Dashboard ----------

    @app.route("/dashboard")
    @login_required
    def dashboard():
        expenses = get_user_expenses(current_user.id)
        cat_totals = category_breakdown(expenses)
        monthly = build_monthly_series(expenses)
        prediction = predict_next_month(expenses)
        alerts = compute_budget_alerts(current_user.id)

        start, end = current_month_range()
        this_month_total = sum(e["amount"] for e in expenses if start.isoformat() <= e["date"] <= end.isoformat())
        total_all_time = sum(e["amount"] for e in expenses)

        # Plotly pie chart (category)
        pie_fig = go.Figure(data=[go.Pie(
            labels=list(cat_totals.keys()), values=list(cat_totals.values()), hole=0.4
        )])
        pie_fig.update_layout(margin=dict(l=10, r=10, t=30, b=10), title="Spending by Category")
        pie_json = json.dumps(pie_fig, cls=plotly.utils.PlotlyJSONEncoder)

        # Plotly line chart (monthly trend)
        months = [m.strftime("%Y-%m") for m in monthly.index] if len(monthly) else []
        values = list(monthly.values) if len(monthly) else []
        line_fig = go.Figure(data=[go.Scatter(x=months, y=values, mode="lines+markers", name="Actual")])
        if prediction["predicted_amount"] is not None and months:
            next_month_label = "Next Month"
            line_fig.add_trace(go.Scatter(
                x=[months[-1], next_month_label],
                y=[values[-1], prediction["predicted_amount"]],
                mode="lines+markers", name="Predicted", line=dict(dash="dash")
            ))
        line_fig.update_layout(margin=dict(l=10, r=10, t=30, b=10), title="Monthly Spending Trend")
        line_json = json.dumps(line_fig, cls=plotly.utils.PlotlyJSONEncoder)

        return render_template(
            "dashboard.html",
            this_month_total=this_month_total,
            total_all_time=total_all_time,
            expense_count=len(expenses),
            prediction=prediction,
            alerts=alerts,
            pie_json=pie_json,
            line_json=line_json,
            recent_expenses=expenses[:5],
        )

    # ---------- Expenses CRUD ----------

    @app.route("/expenses")
    @login_required
    def expenses_list():
        category_filter = request.args.get("category", "")
        month_filter = request.args.get("month", "")

        query = Expense.query.filter_by(user_id=current_user.id)
        if category_filter:
            query = query.filter_by(category=category_filter)
        if month_filter:
            try:
                y, m = map(int, month_filter.split("-"))
                start = date(y, m, 1)
                end = date(y, m, monthrange(y, m)[1])
                query = query.filter(Expense.date >= start, Expense.date <= end)
            except ValueError:
                pass

        expenses = query.order_by(Expense.date.desc()).all()
        total = sum(e.amount for e in expenses)

        return render_template(
            "expenses.html",
            expenses=expenses,
            categories=Config.CATEGORIES,
            total=total,
            category_filter=category_filter,
            month_filter=month_filter,
        )

    @app.route("/expenses/add", methods=["GET", "POST"])
    @login_required
    def add_expense():
        if request.method == "POST":
            try:
                amount = float(request.form.get("amount"))
                if amount <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                flash("Please enter a valid amount.", "danger")
                return redirect(url_for("add_expense"))

            category = request.form.get("category", "Other")
            description = request.form.get("description", "").strip()
            date_str = request.form.get("date")
            try:
                exp_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except (TypeError, ValueError):
                exp_date = date.today()

            expense = Expense(
                user_id=current_user.id, amount=amount, category=category,
                description=description, date=exp_date
            )
            db.session.add(expense)
            db.session.commit()
            flash("Expense added.", "success")
            return redirect(url_for("expenses_list"))

        return render_template("expense_form.html", categories=Config.CATEGORIES,
                                expense=None, today=date.today().isoformat())

    @app.route("/expenses/edit/<int:expense_id>", methods=["GET", "POST"])
    @login_required
    def edit_expense(expense_id):
        expense = Expense.query.filter_by(id=expense_id, user_id=current_user.id).first_or_404()

        if request.method == "POST":
            try:
                amount = float(request.form.get("amount"))
                if amount <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                flash("Please enter a valid amount.", "danger")
                return redirect(url_for("edit_expense", expense_id=expense_id))

            expense.amount = amount
            expense.category = request.form.get("category", expense.category)
            expense.description = request.form.get("description", "").strip()
            date_str = request.form.get("date")
            try:
                expense.date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except (TypeError, ValueError):
                pass

            db.session.commit()
            flash("Expense updated.", "success")
            return redirect(url_for("expenses_list"))

        return render_template("expense_form.html", categories=Config.CATEGORIES,
                                expense=expense, today=expense.date.isoformat())

    @app.route("/expenses/delete/<int:expense_id>", methods=["POST"])
    @login_required
    def delete_expense(expense_id):
        expense = Expense.query.filter_by(id=expense_id, user_id=current_user.id).first_or_404()
        db.session.delete(expense)
        db.session.commit()
        flash("Expense deleted.", "info")
        return redirect(url_for("expenses_list"))

    # ---------- Budgets ----------

    @app.route("/budget", methods=["GET", "POST"])
    @login_required
    def budget():
        if request.method == "POST":
            category = request.form.get("category", "Overall")
            try:
                limit = float(request.form.get("monthly_limit"))
                if limit <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                flash("Please enter a valid budget amount.", "danger")
                return redirect(url_for("budget"))

            existing = Budget.query.filter_by(user_id=current_user.id, category=category).first()
            if existing:
                existing.monthly_limit = limit
            else:
                db.session.add(Budget(user_id=current_user.id, category=category, monthly_limit=limit))
            db.session.commit()
            flash("Budget saved.", "success")
            return redirect(url_for("budget"))

        budgets = Budget.query.filter_by(user_id=current_user.id).all()
        return render_template("budget.html", budgets=budgets,
                                categories=["Overall"] + Config.CATEGORIES,
                                alerts=compute_budget_alerts(current_user.id))

    @app.route("/budget/delete/<int:budget_id>", methods=["POST"])
    @login_required
    def delete_budget(budget_id):
        b = Budget.query.filter_by(id=budget_id, user_id=current_user.id).first_or_404()
        db.session.delete(b)
        db.session.commit()
        flash("Budget removed.", "info")
        return redirect(url_for("budget"))

    # ---------- Reports ----------

    @app.route("/reports")
    @login_required
    def reports():
        expenses = get_user_expenses(current_user.id)
        cat_totals = category_breakdown(expenses)
        monthly = build_monthly_series(expenses)
        prediction = predict_next_month(expenses)

        months = [m.strftime("%Y-%m") for m in monthly.index] if len(monthly) else []
        values = list(monthly.values) if len(monthly) else []

        bar_fig = go.Figure(data=[go.Bar(x=list(cat_totals.keys()), y=list(cat_totals.values()))])
        bar_fig.update_layout(margin=dict(l=10, r=10, t=30, b=10), title="Category Totals")
        bar_json = json.dumps(bar_fig, cls=plotly.utils.PlotlyJSONEncoder)

        line_fig = go.Figure(data=[go.Scatter(x=months, y=values, mode="lines+markers")])
        line_fig.update_layout(margin=dict(l=10, r=10, t=30, b=10), title="Monthly Totals")
        line_json = json.dumps(line_fig, cls=plotly.utils.PlotlyJSONEncoder)

        return render_template(
            "reports.html",
            cat_totals=cat_totals,
            monthly_totals={m: round(v, 2) for m, v in zip(months, values)},
            prediction=prediction,
            bar_json=bar_json,
            line_json=line_json,
        )

    # ---------- Exports ----------

    @app.route("/export/pdf")
    @login_required
    def export_pdf():
        expenses = get_user_expenses(current_user.id)
        cat_totals = category_breakdown(expenses)
        monthly = build_monthly_series(expenses)
        monthly_totals = {m.strftime("%Y-%m"): round(float(v), 2) for m, v in monthly.items()}
        prediction = predict_next_month(expenses)

        buf = generate_pdf_report(current_user.username, expenses, cat_totals, monthly_totals, prediction)
        filename = f"expense_report_{current_user.username}_{date.today().isoformat()}.pdf"
        return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=filename)

    @app.route("/export/excel")
    @login_required
    def export_excel():
        expenses = get_user_expenses(current_user.id)
        cat_totals = category_breakdown(expenses)
        monthly = build_monthly_series(expenses)
        monthly_totals = {m.strftime("%Y-%m"): round(float(v), 2) for m, v in monthly.items()}

        buf = generate_excel_report(expenses, cat_totals, monthly_totals)
        filename = f"expense_report_{current_user.username}_{date.today().isoformat()}.xlsx"
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True, download_name=filename
        )


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
