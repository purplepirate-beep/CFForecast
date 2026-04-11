"""
Unit tests for the flexible Excel parser.
Uses openpyxl to build in-memory workbooks — no real file needed.
"""
import io
import pytest
import openpyxl
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import os
os.environ.setdefault("DATABASE_PATH", ":memory:")
os.environ.setdefault("JWT_SECRET", "test-secret")

from app.database import SCHEMA
from app.services.excel_parser import (
    parse_upload, _infer_report, _classify_from_accounting, _find_col, _norm
)


# ---------------------------------------------------------------------------
# DB fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Session = sessionmaker(bind=engine)
    with engine.connect() as conn:
        for stmt in SCHEMA.strip().split(";"):
            stmt = stmt.strip()
            if stmt:
                conn.execute(text(stmt))
        conn.commit()
    session = Session()
    yield session
    session.close()


# ---------------------------------------------------------------------------
# Helper: build a workbook in memory and return a file-like path
# ---------------------------------------------------------------------------

def _make_workbook(coa_rows: list[list], gl_rows: list[list],
                   coa_name="Chart of Accounts", gl_name="GL") -> str:
    """Write a workbook to a temp file and return its path."""
    import tempfile, os
    wb = openpyxl.Workbook()
    # Remove default sheet
    wb.remove(wb.active)

    ws_coa = wb.create_sheet(coa_name)
    for row in coa_rows:
        ws_coa.append(row)

    ws_gl = wb.create_sheet(gl_name)
    for row in gl_rows:
        ws_gl.append(row)

    tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
    wb.save(tmp.name)
    tmp.close()
    return tmp.name


# ---------------------------------------------------------------------------
# Sample data helpers
# ---------------------------------------------------------------------------

NUMERIC_COA = [
    ["account_key", "report", "class", "sub_class", "account"],
    [1001, "Balance Sheet", "Assets", "Current Assets", "Cash"],
    [2001, "P&L", "Revenue", "Sales", "Product Revenue"],
    [3001, "Profit & Loss", "Expenses", "COGS", "Cost of Goods"],
]

ALPHANUMERIC_COA = [
    ["account_key", "report", "class", "sub_class", "account"],
    ["acc_000001", "Balance Sheet", "Assets", "Current", "Cash"],
    ["acc_000002", "Income Statement", "Revenue", "Sales", "Revenue"],
    ["acc_000003", "PnL", "Expenses", "Operating", "Wages"],
]

def _gl_rows_for(account_keys):
    rows = [["entry_no", "date", "territory_key", "account_key", "details", "amount"]]
    for i, key in enumerate(account_keys):
        rows.append([f"E{i+1}", "2024-03-31", "T1", key, f"Detail {i}", (i + 1) * 100.0])
        rows.append([f"E{i+2}", "2023-12-31", "T1", key, f"Detail {i}", (i + 1) * 50.0])
    return rows


# ---------------------------------------------------------------------------
# _infer_report — explicit report column values
# ---------------------------------------------------------------------------

class TestInferReportExplicit:
    @pytest.mark.parametrize("raw,expected", [
        ("Balance Sheet", "BS"),
        ("balance sheet", "BS"),
        ("BS", "BS"),
        ("b.s.", "BS"),
        ("P&L", "PnL"),
        ("p&l", "PnL"),
        ("Income Statement", "PnL"),
        ("Profit & Loss", "PnL"),
        ("PnL", "PnL"),
        (None, "PnL"),   # no report column → falls through to default
        ("", "PnL"),
    ])
    def test_explicit_report_column(self, raw, expected):
        assert _infer_report(raw, None, None, None) == expected


# ---------------------------------------------------------------------------
# _classify_from_accounting — accounting-class knowledge
# ---------------------------------------------------------------------------

class TestClassifyFromAccounting:
    @pytest.mark.parametrize("text,expected", [
        # Balance sheet — assets
        ("Assets", "BS"),
        ("Current Assets", "BS"),
        ("Fixed Assets", "BS"),
        ("Non-current Assets", "BS"),
        ("Long-term Assets", "BS"),
        ("Property, Plant & Equipment", "BS"),
        ("Intangibles", "BS"),
        ("Goodwill", "BS"),
        ("Receivables", "BS"),
        ("Accounts Receivable", "BS"),
        ("Inventory", "BS"),
        ("Inventories", "BS"),
        ("Cash", "BS"),
        ("Bank", "BS"),
        ("Prepayments", "BS"),
        ("Investments", "BS"),
        # Balance sheet — liabilities
        ("Liabilities", "BS"),
        ("Current Liabilities", "BS"),
        ("Non-current Liabilities", "BS"),
        ("Payables", "BS"),
        ("Accounts Payable", "BS"),
        ("Accruals", "BS"),
        ("Deferred Revenue", "BS"),
        ("Loans", "BS"),
        ("Debt", "BS"),
        ("Bonds", "BS"),
        # Balance sheet — equity
        ("Equity", "BS"),
        ("Share Capital", "BS"),
        ("Retained Earnings", "BS"),
        ("Reserves", "BS"),
        # Income statement — revenue
        ("Revenue", "PnL"),
        ("Sales", "PnL"),
        ("Turnover", "PnL"),
        ("Income", "PnL"),
        ("Other Income", "PnL"),
        ("Interest Income", "PnL"),
        ("Gains", "PnL"),
        # Income statement — costs & expenses
        ("Cost of Goods Sold", "PnL"),
        ("Cost of Sales", "PnL"),
        ("COGS", "PnL"),
        ("Direct Costs", "PnL"),
        ("Expenses", "PnL"),
        ("Operating Expenses", "PnL"),
        ("Selling", "PnL"),
        ("General and Admin", "PnL"),
        ("SG&A", "PnL"),
        ("Depreciation", "PnL"),
        ("Amortization", "PnL"),
        ("Wages", "PnL"),
        ("Salaries", "PnL"),
        ("Payroll", "PnL"),
        ("Interest Expense", "PnL"),
        ("Finance Costs", "PnL"),
        ("Income Tax", "PnL"),
        ("Tax Expense", "PnL"),
    ])
    def test_accounting_classification(self, text, expected):
        assert _classify_from_accounting(text) == expected


# ---------------------------------------------------------------------------
# _infer_report — class-based fallback (no report column)
# ---------------------------------------------------------------------------

class TestInferReportFromClass:
    def test_assets_class_gives_bs(self):
        assert _infer_report(None, "Assets", None, None) == "BS"

    def test_liabilities_class_gives_bs(self):
        assert _infer_report(None, "Liabilities", None, None) == "BS"

    def test_equity_class_gives_bs(self):
        assert _infer_report(None, "Equity", None, None) == "BS"

    def test_revenue_class_gives_pnl(self):
        assert _infer_report(None, "Revenue", None, None) == "PnL"

    def test_expenses_class_gives_pnl(self):
        assert _infer_report(None, "Expenses", None, None) == "PnL"

    def test_explicit_bs_overrides_pnl_class(self):
        # Report column says BS even though class looks like revenue
        assert _infer_report("Balance Sheet", "Revenue", None, None) == "BS"

    def test_sub_class_used_when_class_is_absent(self):
        assert _infer_report(None, None, "Current Assets", None) == "BS"

    def test_account_name_used_as_last_resort(self):
        assert _infer_report(None, None, None, "Cash at Bank") == "BS"

    def test_unknown_text_defaults_to_pnl(self):
        assert _infer_report(None, "Miscellaneous", None, None) == "PnL"


# ---------------------------------------------------------------------------
# Sheet auto-detection
# ---------------------------------------------------------------------------

class TestSheetDetection:
    def test_standard_sheet_names(self, db, tmp_path):
        path = _make_workbook(NUMERIC_COA, _gl_rows_for([1001, 2001, 3001]))
        parse_upload(path, 1, db)
        rows = db.execute(text("SELECT account_key FROM chart_of_accounts WHERE upload_id=1")).fetchall()
        assert len(rows) == 3

    def test_alternate_coa_name(self, db):
        path = _make_workbook(NUMERIC_COA, _gl_rows_for([1001, 2001, 3001]),
                               coa_name="CoA", gl_name="General Ledger")
        parse_upload(path, 2, db)
        rows = db.execute(text("SELECT account_key FROM chart_of_accounts WHERE upload_id=2")).fetchall()
        assert len(rows) == 3

    def test_transactions_sheet_name(self, db):
        path = _make_workbook(NUMERIC_COA, _gl_rows_for([1001, 2001, 3001]),
                               gl_name="Transactions")
        parse_upload(path, 3, db)
        rows = db.execute(text("SELECT count(*) FROM gl_entries WHERE upload_id=3")).fetchone()
        assert rows[0] == 6  # 2 rows per account × 3 accounts


# ---------------------------------------------------------------------------
# Alphanumeric account keys
# ---------------------------------------------------------------------------

class TestAlphanumericAccountKeys:
    def test_string_keys_stored_correctly(self, db):
        path = _make_workbook(
            ALPHANUMERIC_COA,
            _gl_rows_for(["acc_000001", "acc_000002", "acc_000003"]),
        )
        parse_upload(path, 4, db)
        keys = {r[0] for r in db.execute(
            text("SELECT account_key FROM chart_of_accounts WHERE upload_id=4")
        ).fetchall()}
        assert keys == {"acc_000001", "acc_000002", "acc_000003"}

    def test_gl_joins_string_keys(self, db):
        path = _make_workbook(
            ALPHANUMERIC_COA,
            _gl_rows_for(["acc_000001", "acc_000002", "acc_000003"]),
        )
        parse_upload(path, 5, db)
        # account_mappings should have entries because CoA→GL keys match
        count = db.execute(
            text("SELECT count(*) FROM account_mappings WHERE upload_id=5")
        ).fetchone()[0]
        assert count == 3


# ---------------------------------------------------------------------------
# Report-type detection in CoA
# ---------------------------------------------------------------------------

class TestReportTypeDetection:
    def test_bs_accounts_classified_correctly(self, db):
        path = _make_workbook(NUMERIC_COA, _gl_rows_for([1001, 2001, 3001]))
        parse_upload(path, 6, db)
        bs = db.execute(
            text("SELECT account_key FROM chart_of_accounts WHERE upload_id=6 AND report='BS'")
        ).fetchall()
        assert len(bs) == 1
        assert bs[0][0] == "1001"

    def test_pnl_accounts_classified_correctly(self, db):
        path = _make_workbook(NUMERIC_COA, _gl_rows_for([1001, 2001, 3001]))
        parse_upload(path, 7, db)
        pnl = db.execute(
            text("SELECT count(*) FROM chart_of_accounts WHERE upload_id=7 AND report='PnL'")
        ).fetchone()[0]
        assert pnl == 2


# ---------------------------------------------------------------------------
# Default mappings
# ---------------------------------------------------------------------------

class TestDefaultMappings:
    def test_mappings_created_for_every_coa_account(self, db):
        path = _make_workbook(NUMERIC_COA, _gl_rows_for([1001, 2001, 3001]))
        parse_upload(path, 8, db)
        mappings = db.execute(
            text("SELECT count(*) FROM account_mappings WHERE upload_id=8")
        ).fetchone()[0]
        assert mappings == 3

    def test_mapping_line_item_uses_account_name(self, db):
        path = _make_workbook(NUMERIC_COA, _gl_rows_for([1001]))
        parse_upload(path, 9, db)
        row = db.execute(
            text("SELECT line_item FROM account_mappings WHERE upload_id=9 AND account_key='1001'")
        ).fetchone()
        assert row is not None
        assert "Cash" in row[0]


# ---------------------------------------------------------------------------
# Files with no explicit report column (class-name only)
# ---------------------------------------------------------------------------

CLASS_ONLY_COA = [
    # No "report" column — class names carry the BS/PnL signal
    ["account_key", "class", "sub_class", "account"],
    [1001, "Assets",      "Current Assets",    "Cash"],
    [1002, "Assets",      "Current Assets",    "Accounts Receivable"],
    [2001, "Liabilities", "Current Liabilities","Accounts Payable"],
    [3001, "Equity",      "Share Capital",     "Common Stock"],
    [4001, "Revenue",     "Sales",             "Product Revenue"],
    [5001, "Expenses",    "Operating Expenses","Wages"],
    [6001, "Expenses",    "Cost of Sales",     "COGS"],
]


class TestNoReportColumn:
    def test_bs_accounts_detected_from_class(self, db):
        path = _make_workbook(CLASS_ONLY_COA, _gl_rows_for([1001, 2001, 3001, 4001, 5001, 6001]))
        parse_upload(path, 20, db)
        bs = {r[0] for r in db.execute(
            text("SELECT account_key FROM chart_of_accounts WHERE upload_id=20 AND report='BS'")
        ).fetchall()}
        assert bs == {"1001", "1002", "2001", "3001"}

    def test_pnl_accounts_detected_from_class(self, db):
        path = _make_workbook(CLASS_ONLY_COA, _gl_rows_for([4001, 5001, 6001]))
        parse_upload(path, 21, db)
        pnl = {r[0] for r in db.execute(
            text("SELECT account_key FROM chart_of_accounts WHERE upload_id=21 AND report='PnL'")
        ).fetchall()}
        assert pnl == {"4001", "5001", "6001"}


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

class TestErrorHandling:
    def test_missing_required_gl_columns_raises(self, db, tmp_path):
        # GL with no amount column
        bad_gl = [
            ["entry_no", "date", "account_key"],
            ["E1", "2024-03-31", "1001"],
        ]
        path = _make_workbook(NUMERIC_COA, bad_gl)
        with pytest.raises(ValueError, match="missing required columns"):
            parse_upload(path, 10, db)

    def test_coa_with_class_but_no_report_column_is_valid(self, db):
        # class='Assets' is sufficient — no explicit report column needed
        coa = [
            ["account_key", "class", "account"],
            [1001, "Assets", "Cash"],
        ]
        path = _make_workbook(coa, _gl_rows_for([1001]))
        parse_upload(path, 12, db)  # must not raise
        row = db.execute(
            text("SELECT report FROM chart_of_accounts WHERE upload_id=12")
        ).fetchone()
        assert row[0] == "BS"

    def test_unknown_sheet_name_raises(self, db):
        path = _make_workbook(
            NUMERIC_COA, _gl_rows_for([1001]),
            coa_name="random_sheet_xyz",
            gl_name="GL",
        )
        with pytest.raises(ValueError):
            parse_upload(path, 12, db)
