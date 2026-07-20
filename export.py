import io
from datetime import datetime

import matplotlib
matplotlib.use("Agg")  # non-interactive backend, safe for server use
import matplotlib.pyplot as plt
import pandas as pd
from openpyxl.chart import BarChart, Reference
from openpyxl.utils.dataframe import dataframe_to_rows
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
)


def _category_pie_image(category_totals):
    """Render a category pie chart to an in-memory PNG buffer."""
    fig, ax = plt.subplots(figsize=(4.5, 4.5))
    if category_totals:
        labels = list(category_totals.keys())
        values = list(category_totals.values())
        ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90, textprops={"fontsize": 8})
        ax.set_title("Spending by Category")
    else:
        ax.text(0.5, 0.5, "No data", ha="center", va="center")
        ax.axis("off")
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    buf.seek(0)
    return buf


def generate_pdf_report(username, expenses, category_totals, monthly_totals, prediction):
    """
    expenses: list of dicts (id, amount, category, description, date)
    Returns BytesIO of the generated PDF.
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, topMargin=0.6 * inch, bottomMargin=0.6 * inch)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Title"], fontSize=20, spaceAfter=6)
    elements = []

    elements.append(Paragraph("Expense Report", title_style))
    elements.append(Paragraph(f"User: {username}", styles["Normal"]))
    elements.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", styles["Normal"]))
    elements.append(Spacer(1, 16))

    total_spend = sum(e["amount"] for e in expenses)
    elements.append(Paragraph(f"<b>Total Recorded Spend:</b> ${total_spend:,.2f}", styles["Normal"]))
    elements.append(Paragraph(f"<b>Number of Transactions:</b> {len(expenses)}", styles["Normal"]))
    if prediction.get("predicted_amount") is not None:
        method_label = "trend-based forecast" if prediction["method"] == "linear_regression" else "average estimate"
        elements.append(Paragraph(
            f"<b>Next Month Prediction:</b> ${prediction['predicted_amount']:,.2f} "
            f"({method_label}, trend: {prediction.get('trend', 'n/a')})",
            styles["Normal"]
        ))
    elements.append(Spacer(1, 16))

    # Category breakdown table + pie chart
    elements.append(Paragraph("Category Breakdown", styles["Heading2"]))
    if category_totals:
        cat_data = [["Category", "Amount", "% of Total"]]
        for cat, amt in category_totals.items():
            pct = (amt / total_spend * 100) if total_spend else 0
            cat_data.append([cat, f"${amt:,.2f}", f"{pct:.1f}%"])
        cat_table = Table(cat_data, colWidths=[2.5 * inch, 1.5 * inch, 1.5 * inch])
        cat_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2C3E50")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ]))
        elements.append(cat_table)
        elements.append(Spacer(1, 12))

        pie_buf = _category_pie_image(category_totals)
        elements.append(Image(pie_buf, width=4 * inch, height=4 * inch))
    else:
        elements.append(Paragraph("No expense data available.", styles["Normal"]))
    elements.append(Spacer(1, 16))

    # Monthly totals table
    elements.append(Paragraph("Monthly Totals", styles["Heading2"]))
    if monthly_totals:
        month_data = [["Month", "Total Spend"]]
        for month, amt in monthly_totals.items():
            month_data.append([month, f"${amt:,.2f}"])
        month_table = Table(month_data, colWidths=[2.5 * inch, 2.5 * inch])
        month_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2C3E50")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
        ]))
        elements.append(month_table)
    else:
        elements.append(Paragraph("No monthly data available.", styles["Normal"]))
    elements.append(Spacer(1, 16))

    # Transaction log (most recent 40, to keep the PDF readable)
    elements.append(Paragraph("Recent Transactions", styles["Heading2"]))
    if expenses:
        recent = sorted(expenses, key=lambda e: e["date"], reverse=True)[:40]
        tx_data = [["Date", "Category", "Description", "Amount"]]
        for e in recent:
            tx_data.append([e["date"], e["category"], (e.get("description") or "")[:30], f"${e['amount']:,.2f}"])
        tx_table = Table(tx_data, colWidths=[1 * inch, 1.5 * inch, 2.5 * inch, 1 * inch])
        tx_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2C3E50")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
        ]))
        elements.append(tx_table)

    doc.build(elements)
    buf.seek(0)
    return buf


def generate_excel_report(expenses, category_totals, monthly_totals):
    """Returns BytesIO of an .xlsx workbook with 3 sheets + a chart."""
    buf = io.BytesIO()

    df_expenses = pd.DataFrame(expenses) if expenses else pd.DataFrame(
        columns=["id", "amount", "category", "description", "date"]
    )
    df_category = pd.DataFrame(
        list(category_totals.items()), columns=["Category", "Total Amount"]
    )
    df_monthly = pd.DataFrame(
        list(monthly_totals.items()), columns=["Month", "Total Amount"]
    )

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_expenses.to_excel(writer, sheet_name="Expenses", index=False)
        df_category.to_excel(writer, sheet_name="Category Summary", index=False)
        df_monthly.to_excel(writer, sheet_name="Monthly Summary", index=False)

        # Add a bar chart to the Monthly Summary sheet
        if not df_monthly.empty:
            ws = writer.sheets["Monthly Summary"]
            chart = BarChart()
            chart.title = "Monthly Spending"
            chart.y_axis.title = "Amount"
            chart.x_axis.title = "Month"
            data = Reference(ws, min_col=2, min_row=1, max_row=len(df_monthly) + 1)
            cats = Reference(ws, min_col=1, min_row=2, max_row=len(df_monthly) + 1)
            chart.add_data(data, titles_from_data=True)
            chart.set_categories(cats)
            ws.add_chart(chart, "E2")

    buf.seek(0)
    return buf
