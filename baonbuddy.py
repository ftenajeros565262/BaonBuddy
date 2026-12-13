"""BaonBuddy: Student Allowance Survival Calculator (Python, PyQt6, SQLite)."""

import sqlite3
import sys
from abc import ABC, abstractmethod
from contextlib import closing
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

# The database file is kept in the same folder as this program.
DB_FILE = Path(__file__).with_name("baonbuddy.db")


# ---------- Model classes ----------
# ABSTRACTION: Expense is only a template for the two expense types.
class Expense(ABC):
    """One daily expense. Base class for the two kinds of expense."""

    def __init__(self, name, amount, expense_id=None):
        if not name.strip():
            raise ValueError("Expense name is required.")
        self.name = name.strip()
        self.expense_id = expense_id
        self.amount = amount          # goes through the setter below

    # ENCAPSULATION: the amount is private and checked before it changes.
    @property
    def amount(self):
        return self.__amount

    @amount.setter
    def amount(self, value):
        if not 0.01 <= value <= 100000:
            raise ValueError("Amount must be from 0.01 to 100000.")
        self.__amount = round(value, 2)

    @property
    @abstractmethod
    def kind(self):
        """Text saved in the database."""

    @abstractmethod
    def max_cut(self):
        """How many pesos Survival Mode may remove from this expense."""


# INHERITANCE: both classes below reuse everything in Expense.
# POLYMORPHISM: each one answers max_cut() in its own way.
class EssentialExpense(Expense):
    kind = "Essential"

    def max_cut(self):
        return 0.0                    # fare, lunch: never cut


class FlexibleExpense(Expense):
    kind = "Flexible"

    def max_cut(self):
        return self.amount            # snacks, drinks: may be reduced


# Turns the word saved in the database back into the right class.
EXPENSE_TYPES = {cls.kind: cls for cls in (EssentialExpense, FlexibleExpense)}


class SurvivalCalculator:
    """Business rules: budget, status and Survival Mode."""

    def __init__(self, money, days, expenses):
        if not 0 < money <= 10000000:
            raise ValueError("Money must be more than 0 and at most 10000000.")
        if not 0 < days <= 366:
            raise ValueError("Days must be from 1 to 366.")
        self.money, self.days, self.expenses = money, days, expenses

    # Add up what is spent in one day.
    def daily_total(self):
        return round(sum(e.amount for e in self.expenses), 2)

    # Money divided by days, rounded down to centavos.
    def safe_budget(self):
        return int(self.money * 100 // self.days) / 100      # rounded down

    # Number of full days the money can pay for.
    def days_lasting(self):
        total = self.daily_total()
        if total == 0:
            return self.days
        return int(round(self.money * 100) // round(total * 100))

    # Danger = over budget, Tight = above 90% of it, Safe = the rest.
    def status(self):
        total, safe = self.daily_total(), self.safe_budget()
        if total > safe:
            return "Danger"
        return "Tight" if total > safe * 0.9 else "Safe"

    # SURVIVAL MODE: cut the biggest flexible expense first.
    def suggest_cuts(self):
        """Return ([(expense, pesos_to_cut)], pesos_still_over_budget)."""
        excess = round(self.daily_total() - self.safe_budget(), 2)
        cuts = []
        for expense in sorted(self.expenses, key=lambda e: e.max_cut(), reverse=True):
            cut = round(min(excess, expense.max_cut()), 2)
            if cut > 0:
                cuts.append((expense, cut))
                excess = round(excess - cut, 2)
        return cuts, max(excess, 0.0)

    # Build the text shown on the screen.
    def report(self):
        lines = [
            f"Total daily spending: P{self.daily_total():.2f}",
            f"Safe daily budget: P{self.safe_budget():.2f}",
            f"Status: {self.status()}",
        ]
        lasting = self.days_lasting()
        if lasting >= self.days:
            lines.append(f"Your money will last all {self.days} days.")
        else:
            lines.append(f"Your money covers {lasting} full day(s) and "
                         f"runs out on day {lasting + 1}.")
            cuts, remaining = self.suggest_cuts()
            lines.append("SURVIVAL MODE")
            for expense, cut in cuts:
                lines.append(f"  Reduce {expense.name} by P{cut:.2f} per day")
            if remaining:
                lines.append(f"  Still short by P{remaining:.2f} per day. "
                             "Essential costs alone are too high; add money.")
        return "\n".join(lines)


# ---------- Database class ----------
class BaonRepository:
    """All SQLite work. Uses one row for the plan and many expense rows."""

    # Create the two tables the first time the app runs.
    def __init__(self, db_path=DB_FILE):
        self.db_path = db_path
        with closing(self._connect()) as conn, conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS plans (
                    plan_id INTEGER PRIMARY KEY,
                    money REAL NOT NULL CHECK (money > 0),
                    days INTEGER NOT NULL CHECK (days > 0)
                );
                CREATE TABLE IF NOT EXISTS expenses (
                    expense_id INTEGER PRIMARY KEY,
                    plan_id INTEGER NOT NULL
                        REFERENCES plans(plan_id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    amount REAL NOT NULL CHECK (amount > 0),
                    kind TEXT NOT NULL CHECK (kind IN ('Essential', 'Flexible'))
                );
            """)

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _write(self, sql, values):
        # "with conn" commits on success and rolls back on an error
        with closing(self._connect()) as conn, conn:
            conn.execute(sql, values)

    # Save the money and days (insert, or update if it exists).
    def save_plan(self, money, days):
        self._write(
            "INSERT INTO plans(plan_id, money, days) VALUES (1, ?, ?) "
            "ON CONFLICT(plan_id) DO UPDATE SET money = excluded.money, "
            "days = excluded.days", (money, days))

    def load_plan(self):
        with closing(self._connect()) as conn:
            return conn.execute(
                "SELECT money, days FROM plans WHERE plan_id = 1").fetchone()

    # CREATE
    def add_expense(self, expense):
        self._write(
            "INSERT INTO expenses(plan_id, name, amount, kind) VALUES (1, ?, ?, ?)",
            (expense.name, expense.amount, expense.kind))

    # READ
    def list_expenses(self):
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT expense_id, name, amount, kind FROM expenses "
                "ORDER BY expense_id").fetchall()
        return [EXPENSE_TYPES[kind](name, amount, expense_id)
                for expense_id, name, amount, kind in rows]

    # UPDATE
    def update_expense(self, expense):
        self._write(
            "UPDATE expenses SET name = ?, amount = ?, kind = ? WHERE expense_id = ?",
            (expense.name, expense.amount, expense.kind, expense.expense_id))

    # DELETE
    def delete_expense(self, expense_id):
        self._write("DELETE FROM expenses WHERE expense_id = ?", (expense_id,))

    def apply_cuts(self, cuts):
        """Apply every suggested cut in ONE transaction: all or nothing."""
        with closing(self._connect()) as conn, conn:
            for expense, cut in cuts:
                new_amount = round(expense.amount - cut, 2)
                if new_amount > 0:
                    conn.execute("UPDATE expenses SET amount = ? WHERE expense_id = ?",
                                 (new_amount, expense.expense_id))
                else:
                    conn.execute("DELETE FROM expenses WHERE expense_id = ?",
                                 (expense.expense_id,))


# Colors and shapes of the whole window (Qt style sheet).
STYLE = """
QWidget { background: #F3F7F5; color: #16302B; font-size: 14px; }
QFrame#card { background: white; border: 1px solid #DCE7E2; border-radius: 16px; }
QFrame#card QLabel { background: transparent; }
QLabel#title { font-size: 30px; font-weight: bold; color: #0F766E; }
QLabel#hint { color: #6B827C; }
QLabel#heading { font-size: 16px; font-weight: bold; }
QLineEdit, QComboBox { background: #F7FAF9; border: 1px solid #CBDAD4;
    border-radius: 10px; padding: 4px 10px; min-height: 24px; }
QLineEdit:focus, QComboBox:focus { border: 2px solid #0F766E; }
QComboBox::drop-down { border: none; width: 26px; }
QPushButton { background: #E6F0ED; border: none; border-radius: 10px;
    padding: 5px 14px; min-height: 24px; font-weight: bold; }
QPushButton:hover { background: #D3E6E0; }
QPushButton#primary { background: #0F766E; color: white; }
QPushButton#primary:hover { background: #0B5F59; }
QPushButton#warm { background: #F59E0B; color: white; }
QPushButton#warm:hover { background: #D98706; }
QPushButton#danger { background: #FDECEC; color: #B42318; }
QTableWidget { background: white; border: none; gridline-color: transparent;
    alternate-background-color: #F5F9F7; }
QTableWidget::item:selected { background: #CDEBE4; color: #16302B; }
QHeaderView::section { background: white; border: none; padding: 8px;
    border-bottom: 2px solid #DCE7E2; color: #6B827C; font-weight: bold; }
"""

# Banner colors and friendly message for each status.
STATUS_LOOK = {
    "Safe": ("#DCFCE7", "#166534", "SAFE  -  Your baon will last. Nice!"),
    "Tight": ("#FEF3C7", "#92400E", "TIGHT  -  It will last, but be careful."),
    "Danger": ("#FEE2E2", "#991B1B", "DANGER  -  Your baon will run out early."),
}


def label(text, name=None):
    widget = QLabel(text)
    widget.setWordWrap(True)
    if name:
        widget.setObjectName(name)
    return widget


def make_card():
    """A white rounded box and the layout inside it."""
    frame = QFrame()
    frame.setObjectName("card")
    box = QVBoxLayout(frame)
    box.setContentsMargins(16, 10, 16, 12)
    box.setSpacing(5)
    return frame, box


# ---------- GUI class ----------
# The window: input boxes, buttons, table and results.
class BaonWindow(QWidget):
    def __init__(self, repository):
        super().__init__()
        self.repo = repository
        self.expenses = []
        self.setWindowTitle("BaonBuddy - Allowance Survival Calculator")
        self.setStyleSheet(STYLE)
        self.resize(1000, 620)
        self.build_ui()

        plan = self.repo.load_plan()
        if plan:
            self.money_input.setText(f"{plan[0]:g}")
            self.days_input.setText(str(plan[1]))
        self.refresh_table()

    # Show the saved expenses in the table.
    def button(self, text, handler, style=None):
        button = QPushButton(text)
        if style:
            button.setObjectName(style)
        button.clicked.connect(handler)              # signal -> slot
        return button

    def build_ui(self):
        """Left side: what you type. Right side: what you get."""
        self.money_input, self.days_input = QLineEdit(), QLineEdit()
        self.name_input, self.amount_input = QLineEdit(), QLineEdit()
        self.money_input.setPlaceholderText("Example: 700")
        self.days_input.setPlaceholderText("Example: 7")
        self.name_input.setPlaceholderText("Example: Fare")
        self.amount_input.setPlaceholderText("Example: 40")
        self.kind_input = QComboBox()
        self.kind_input.addItems(list(EXPENSE_TYPES))
        self.amount_input.returnPressed.connect(self.on_add)        # Enter = Add
        self.days_input.returnPressed.connect(self.on_calculate)

        page = QVBoxLayout(self)
        page.setContentsMargins(20, 8, 20, 14)
        page.addWidget(label("BaonBuddy", "title"))
        page.addWidget(label("Will your baon last? Find out in three steps.", "hint"))
        columns = QHBoxLayout()
        columns.setSpacing(16)
        page.addLayout(columns, 1)

        left = QVBoxLayout()
        columns.addLayout(left, 2)
        card, box = make_card()
        box.addWidget(label("1. Your baon", "heading"))
        row = QHBoxLayout()                  # money and days side by side
        for text, field in (("Money on hand (P)", self.money_input),
                            ("Days it must last", self.days_input)):
            column = QVBoxLayout()
            column.addWidget(label(text, "hint"))
            column.addWidget(field)
            row.addLayout(column)
        box.addLayout(row)
        left.addWidget(card)

        card, box = make_card()
        box.addWidget(label("2. Daily expenses", "heading"))
        for text, field in (("Expense name", self.name_input),
                            ("Amount per day (P)", self.amount_input),
                            ("Type (Essential is never cut)", self.kind_input)):
            box.addWidget(label(text, "hint"))
            box.addWidget(field)
        box.addWidget(self.button("Add", self.on_add, "primary"))
        row = QHBoxLayout()
        row.addWidget(self.button("Update", self.on_update))
        row.addWidget(self.button("Delete", self.on_delete, "danger"))
        box.addLayout(row)
        left.addWidget(card)
        left.addStretch()

        right = QVBoxLayout()
        columns.addLayout(right, 3)
        card, box = make_card()
        box.addWidget(label("Your expenses", "heading"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Expense", "Per day (P)", "Type"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.on_select)
        box.addWidget(self.table)
        right.addWidget(card, 1)

        card, box = make_card()
        box.addWidget(label("3. See if it lasts", "heading"))
        row = QHBoxLayout()
        row.addWidget(self.button("Calculate", self.on_calculate, "primary"))
        row.addWidget(self.button("Apply Survival Cuts", self.on_apply, "warm"))
        box.addLayout(row)
        self.banner = label("")
        box.addWidget(self.banner)
        self.result = label("")
        self.result.setMinimumHeight(115)
        box.addWidget(self.result)
        right.addWidget(card)
        self.reset_banner()
        self.result.setText("Add your expenses, then click Calculate.")

    def paint_banner(self, background, color, text):
        self.banner.setText(text)
        self.banner.setStyleSheet(
            f"background: {background}; color: {color}; border-radius: 10px;"
            "padding: 12px; font-size: 17px; font-weight: bold;")

    def reset_banner(self):
        self.paint_banner("#EDF2F0", "#6B827C", "Waiting for your numbers")

    def show_result(self, calc, prefix=""):
        """Color the banner by status and show the report."""
        self.paint_banner(*STATUS_LOOK[calc.status()])
        self.result.setText(prefix + calc.report())

    def refresh_table(self):
        self.reset_banner()          # old result is outdated once data changes
        self.expenses = self.repo.list_expenses()
        self.table.clearSelection()
        self.table.setRowCount(len(self.expenses))
        for row, e in enumerate(self.expenses):
            for col, text in enumerate((e.name, f"{e.amount:.2f}", e.kind)):
                self.table.setItem(row, col, QTableWidgetItem(text))

    def selected(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            raise ValueError("Select an expense in the table first.")
        return self.expenses[rows[0].row()]

    def read_number(self, field, label, number_type=float):
        try:
            return number_type(field.text().strip())
        except ValueError:
            raise ValueError(f"{label} must be a number"
                             + (" (whole days)." if number_type is int else ".")) from None

    def read_expense(self, expense_id=None):
        amount = self.read_number(self.amount_input, "Amount")
        cls = EXPENSE_TYPES[self.kind_input.currentText()]
        return cls(self.name_input.text(), amount, expense_id)

    # Read the inputs and prepare the calculation.
    def make_calculator(self):
        calc = SurvivalCalculator(
            self.read_number(self.money_input, "Money"),
            self.read_number(self.days_input, "Days", int),
            self.repo.list_expenses())
        if not calc.expenses:
            raise ValueError("Add at least one expense first.")
        self.repo.save_plan(calc.money, calc.days)
        return calc

    def show_error(self, message):
        QMessageBox.warning(self, "BaonBuddy", message)

    # Show a warning box instead of crashing.
    def run_safely(self, action):
        try:
            action()
        except ValueError as error:
            self.show_error(str(error))
        except sqlite3.Error as error:
            self.show_error(f"Database error: {error}")

    def ensure_plan(self):
        if not self.repo.load_plan():
            calc = SurvivalCalculator(
                self.read_number(self.money_input, "Money"),
                self.read_number(self.days_input, "Days", int), [])
            self.repo.save_plan(calc.money, calc.days)

    # These on_... methods run when a button is clicked.
    def on_add(self):
        def action():
            expense = self.read_expense()
            self.ensure_plan()
            self.repo.add_expense(expense)
            self.refresh_table()
            self.name_input.clear()
            self.amount_input.clear()
            self.result.setText(f"Added {expense.name}.")
        self.run_safely(action)

    def on_select(self):
        if self.table.selectionModel().selectedRows():
            e = self.selected()
            self.name_input.setText(e.name)
            self.amount_input.setText(f"{e.amount:g}")
            self.kind_input.setCurrentText(e.kind)

    def on_update(self):
        def action():
            self.repo.update_expense(self.read_expense(self.selected().expense_id))
            self.refresh_table()
            self.result.setText("Expense updated.")
        self.run_safely(action)

    def on_delete(self):
        def action():
            expense = self.selected()
            self.repo.delete_expense(expense.expense_id)
            self.refresh_table()
            self.result.setText(f"Deleted {expense.name}.")
        self.run_safely(action)

    def on_calculate(self):
        self.run_safely(lambda: self.show_result(self.make_calculator()))

    def on_apply(self):
        def action():
            cuts, _ = self.make_calculator().suggest_cuts()
            if not cuts:
                raise ValueError("There are no cuts to apply.")
            self.repo.apply_cuts(cuts)
            self.refresh_table()
            self.show_result(self.make_calculator(), "Cuts applied.\n")
        self.run_safely(action)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")          # same look on Windows and Mac
    window = BaonWindow(BaonRepository())
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()