import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(BASE_DIR, "instance", "expenses.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Default expense categories
    CATEGORIES = [
        "Food & Dining",
        "Transportation",
        "Housing & Rent",
        "Utilities",
        "Entertainment",
        "Shopping",
        "Healthcare",
        "Education",
        "Travel",
        "Other",
    ]
