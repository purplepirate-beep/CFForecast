"""
Flexible Excel parser for General Ledger uploads.

Design principles:
  - Auto-detect sheet names for Chart of Accounts and GL transactions.
  - Auto-detect column positions by scanning the header row.
  - account_key is stored as TEXT so numeric IDs, codes, and alphanumeric
    identifiers (e.g. 'acc_000001') all work equally well.
  - Report type (BS / PnL) uses a three-layer decision:
      1. Explicit report/type column value (if present)
      2. Accounting knowledge applied to class, sub_class, account name
      3. Hard-coded fallback: PnL
    This means files with no report column (only account classes like
    "Assets", "Liabilities", "Revenue", "Expenses") are handled correctly
    without any configuration.
"""

from __future__ import annotations

import re
from typing import Optional

import openpyxl
from sqlalchemy import text
from sqlalchemy.orm import Session

# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def parse_upload(file_path: str, upload_id: int, db: Session):
    wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    try:
        coa_ws = _find_sheet(wb, _COA_PATTERNS, "Chart of Accounts")
        gl_ws = _find_sheet(wb, _GL_PATTERNS, "GL / Transactions")

        _parse_chart_of_accounts(coa_ws, upload_id, db)
        _parse_gl_entries(gl_ws, upload_id, db)
        _create_default_mappings(upload_id, db)
    finally:
        wb.close()


# ---------------------------------------------------------------------------
# Sheet name patterns  (checked case-insensitively against each sheet name)
# ---------------------------------------------------------------------------

_COA_PATTERNS = [
    r"chart.of.accounts?",
    r"\bcoa\b",
    r"^accounts?$",
    r"account.list",
    r"account.master",
]

_GL_PATTERNS = [
    r"^gl$",
    r"general.ledger",
    r"transactions?",
    r"journal.entries",
    r"ledger",
    r"entries",
]


def _find_sheet(wb: openpyxl.Workbook, patterns: list[str], label: str):
    sheet_names = wb.sheetnames
    for pattern in patterns:
        for name in sheet_names:
            if re.search(pattern, name, re.IGNORECASE):
                return wb[name]
    # If nothing matched, pick the sheet whose header row best matches
    best = _heuristic_sheet(wb, patterns, label)
    if best:
        return best
    raise ValueError(
        f"Could not find the {label} sheet. "
        f"Available sheets: {sheet_names}. "
        f"Rename one to match: {_COA_PATTERNS if label != 'GL / Transactions' else _GL_PATTERNS}"
    )


def _heuristic_sheet(wb, patterns, label):
    """Last-resort: return the only sheet that isn't the other type."""
    if len(wb.sheetnames) == 1:
        return wb[wb.sheetnames[0]]
    return None


# ---------------------------------------------------------------------------
# Column header → index helpers
# ---------------------------------------------------------------------------

def _header_map(ws) -> dict[str, int]:
    """Return {normalised_header: 0-based column index} from the first non-empty row."""
    for row in ws.iter_rows(min_row=1, max_row=10, values_only=True):
        if any(c is not None for c in row):
            return {_norm(str(c)): i for i, c in enumerate(row) if c is not None}
    return {}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _find_col(hmap: dict[str, int], *candidates: str) -> Optional[int]:
    """Return the first column index that matches any of the candidate names."""
    for c in candidates:
        key = _norm(c)
        if key in hmap:
            return hmap[key]
    # Partial-match fallback
    for c in candidates:
        key = _norm(c)
        for hkey, idx in hmap.items():
            if key in hkey or hkey in key:
                return idx
    return None


# ---------------------------------------------------------------------------
# Report-type classification
# ---------------------------------------------------------------------------

# Patterns that unambiguously indicate Balance Sheet accounts
_BS_EXPLICIT = re.compile(
    r"\bbalance.?sheet\b"
    r"|\bb\.?s\.?\b",
    re.IGNORECASE,
)

# Patterns that unambiguously indicate Income Statement / P&L accounts
_PNL_EXPLICIT = re.compile(
    r"\bp\.?&?n?\.?l\.?\b"
    r"|\bincome.?statement\b"
    r"|\bprofit.?and.?loss\b"
    r"|\bpnl\b"
    r"|\bp\.?l\.?\b",
    re.IGNORECASE,
)

# Accounting class names that belong to the Balance Sheet
_BS_CLASS_KEYWORDS = re.compile(
    r"\bassets?\b"
    r"|\bfixed.?assets?\b"
    r"|\bcurrent.?assets?\b"
    r"|\bnon.?current.?assets?\b"
    r"|\blong.?term.?assets?\b"
    r"|\bintangibles?\b"
    r"|\bgoodwill\b"
    r"|\bproperty\b"
    r"|\bplant\b"
    r"|\bequipment\b"
    r"|\bppe\b"
    r"|\breceivables?\b"
    r"|\baccounts?.?receivable\b"
    r"|\btrade.?receivables?\b"
    r"|\bnotes?.?receivable\b"
    r"|\binventor(y|ies)\b"
    r"|\bstock\b"               # inventory context
    r"|\bprepayments?\b"
    r"|\bprepaids?\b"
    r"|\bcash\b"
    r"|\bbank\b"
    r"|\bdeposits?\b"
    r"|\binvestments?\b"
    r"|\bliabilit(y|ies)\b"
    r"|\bcurrent.?liabilit(y|ies)\b"
    r"|\bnon.?current.?liabilit(y|ies)\b"
    r"|\blong.?term.?liabilit(y|ies)\b"
    r"|\bpayables?\b"
    r"|\baccounts?.?payable\b"
    r"|\btrade.?payables?\b"
    r"|\bnotes?.?payable\b"
    r"|\baccru(al|ed|als)\b"
    r"|\bdeferred.?revenue\b"
    r"|\bdeferred.?tax\b"
    r"|\bloans?\b"
    r"|\bborrowing\b"
    r"|\bdebt\b"
    r"|\bbonds?\b"
    r"|\bmortgage\b"
    r"|\blease.?liabilit(y|ies)\b"
    r"|\bequity\b"
    r"|\bshareholders?.?equity\b"
    r"|\bstockholders?.?equity\b"
    r"|\bowners?.?equity\b"
    r"|\bshare.?capital\b"
    r"|\bpaid.?in.?capital\b"
    r"|\bretained.?earnings?\b"
    r"|\breserves?\b"
    r"|\bsurplus\b"
    r"|\btreasury.?stock\b",
    re.IGNORECASE,
)

# Accounting class names that belong to the Income Statement
_PNL_CLASS_KEYWORDS = re.compile(
    r"\brevenue\b"
    r"|\brevenues\b"
    r"|\bsales\b"
    r"|\bturnover\b"
    r"|\bincome\b"           # generic income — but not "income tax" (handled separately)
    r"|\bservice.?revenue\b"
    r"|\bother.?income\b"
    r"|\binterest.?income\b"
    r"|\bgains?\b"
    r"|\bcost.?of.?(goods|sales|revenue)\b"
    r"|\bcogs\b"
    r"|\bdirect.?costs?\b"
    r"|\bdirect.?materials?\b"
    r"|\bexpenses?\b"
    r"|\bopex\b"
    r"|\boperating.?expenses?\b"
    r"|\bselling\b"
    r"|\bgeneral.?and.?admin\b"
    r"|\bsg&?a\b"
    r"|\badministrat(ive|ion)\b"
    r"|\bdepreciation\b"
    r"|\bamortization\b"
    r"|\bwages?\b"
    r"|\bsalaries\b"
    r"|\bpayroll\b"
    r"|\brent.?expense\b"
    r"|\butilities\b"
    r"|\bmarketing\b"
    r"|\badvertising\b"
    r"|\bresearch.?(and|&).?development\b"
    r"|\br&d\b"
    r"|\bbad.?debts?\b"
    r"|\blosses?\b"
    r"|\binterest.?expense\b"
    r"|\bfinance.?costs?\b"
    r"|\bfinancial.?costs?\b"
    r"|\bincome.?tax\b"
    r"|\btax.?expense\b"
    r"|\bprovision.?for.?tax\b",
    re.IGNORECASE,
)


def _classify_from_accounting(text: str) -> Optional[str]:
    """Return 'BS' or 'PnL' if the text matches known accounting class names, else None."""
    if _BS_CLASS_KEYWORDS.search(text):
        return "BS"
    if _PNL_CLASS_KEYWORDS.search(text):
        return "PnL"
    return None


def _infer_report(raw_report, class_val, sub_class_val, account_val) -> str:
    """
    Three-layer decision for BS vs PnL:
      1. Explicit report column — check for 'balance sheet', 'BS', 'P&L', etc.
      2. Accounting knowledge applied to class → sub_class → account name.
      3. Fallback: PnL (most unrecognised accounts are expense-type).
    """
    # Layer 1: explicit report column
    if raw_report is not None:
        s = str(raw_report).strip()
        if _BS_EXPLICIT.search(s) or s.upper() in ("B", "BS"):
            return "BS"
        if _PNL_EXPLICIT.search(s) or s.upper() in ("P", "I", "PL"):
            return "PnL"

    # Layer 2: infer from accounting class hierarchy
    for val in (class_val, sub_class_val, account_val):
        if val:
            result = _classify_from_accounting(str(val))
            if result:
                return result

    # Layer 3: fallback
    return "PnL"


# ---------------------------------------------------------------------------
# Chart of Accounts
# ---------------------------------------------------------------------------

def _parse_chart_of_accounts(ws, upload_id: int, db: Session):
    hmap = _header_map(ws)

    col_key    = _find_col(hmap, "account_key", "account key", "accountkey",
                            "account id", "accountid", "account no", "accountno",
                            "account code", "accountcode", "code", "acc_key",
                            "acckey", "acct no", "acctno", "number", "no")
    col_report = _find_col(hmap, "report", "statement type", "statementtype",
                            "financial statement", "bs/pl", "bspl", "type")
    col_cls    = _find_col(hmap, "class", "category", "group", "major class")
    col_sub    = _find_col(hmap, "sub_class", "subclass", "sub class", "sub-class",
                            "sub group", "subgroup")
    col_sub2   = _find_col(hmap, "sub_class2", "subclass2", "sub class 2",
                            "sub-class2", "sub class2", "sub group 2")
    col_acc    = _find_col(hmap, "account", "account name", "accountname", "name")
    col_sub_acc= _find_col(hmap, "sub_account", "sub account", "subaccount",
                            "sub-account", "detail", "description")

    if col_key is None:
        raise ValueError(
            f"Chart of Accounts sheet is missing required columns. "
            f"Need an account-key column. "
            f"Found headers: {list(hmap.keys())}"
        )

    # col_report is optional — if absent we fall back to accounting-class inference
    if col_report is None and col_cls is None and col_acc is None:
        raise ValueError(
            f"Chart of Accounts sheet has no usable classification columns. "
            f"Need at least one of: a report/type column (BS/P&L), a class column "
            f"(Assets/Liabilities/Revenue/Expenses…), or an account name column. "
            f"Found headers: {list(hmap.keys())}"
        )

    batch = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        raw_key = row[col_key] if col_key < len(row) else None
        if raw_key is None or str(raw_key).strip() == "":
            continue

        account_key = str(raw_key).strip()

        def _get(col):
            if col is None or col >= len(row):
                return None
            v = row[col]
            return str(v).strip() if v is not None else None

        raw_report  = _get(col_report)
        class_val   = _get(col_cls)
        sub_cls_val = _get(col_sub)
        acc_val     = _get(col_acc)

        report = _infer_report(raw_report, class_val, sub_cls_val, acc_val)

        batch.append({
            "upload_id":  upload_id,
            "account_key": account_key,
            "report":     report,
            "class":      class_val,
            "sub_class":  sub_cls_val,
            "sub_class2": _get(col_sub2),
            "account":    acc_val,
            "sub_account": _get(col_sub_acc),
        })

    if not batch:
        raise ValueError("Chart of Accounts sheet has no data rows.")

    db.execute(
        text(
            "INSERT INTO chart_of_accounts "
            "(upload_id, account_key, report, class, sub_class, sub_class2, account, sub_account) "
            "VALUES (:upload_id, :account_key, :report, :class, :sub_class, :sub_class2, :account, :sub_account)"
        ),
        batch,
    )
    db.commit()


# ---------------------------------------------------------------------------
# GL Entries
# ---------------------------------------------------------------------------

def _parse_gl_entries(ws, upload_id: int, db: Session):
    hmap = _header_map(ws)

    col_entry   = _find_col(hmap, "entry_no", "entry no", "entryno", "entry",
                             "reference", "ref no", "refno", "journal no",
                             "journalno", "trans no", "transno", "doc no", "docno")
    col_date    = _find_col(hmap, "date", "transaction date", "transactiondate",
                             "trans date", "transdate", "posting date", "postingdate",
                             "value date", "valuedate")
    col_terr    = _find_col(hmap, "territory_key", "territory", "location",
                             "branch", "region", "territory key", "territorykey")
    col_key     = _find_col(hmap, "account_key", "account key", "accountkey",
                             "account id", "accountid", "account no", "accountno",
                             "account code", "accountcode", "code", "acc_key",
                             "acckey", "acct no", "acctno", "account", "number")
    col_details = _find_col(hmap, "details", "description", "narration",
                             "memo", "remarks", "remark", "particulars", "notes")
    col_amount  = _find_col(hmap, "amount", "net amount", "netamount",
                             "debit/credit", "debitcredit", "value", "net", "balance")

    if col_date is None or col_key is None or col_amount is None:
        raise ValueError(
            f"GL sheet is missing required columns (date, account key, amount). "
            f"Found headers: {list(hmap.keys())}"
        )

    batch: list[dict] = []
    batch_size = 1000

    for row in ws.iter_rows(min_row=2, values_only=True):
        # Skip completely empty rows
        if all(c is None for c in row):
            continue

        # Date
        raw_date = row[col_date] if col_date < len(row) else None
        if raw_date is None:
            continue
        if hasattr(raw_date, "strftime"):
            date_str = raw_date.strftime("%Y-%m-%d")
        else:
            date_str = str(raw_date).strip()
            if not date_str:
                continue

        # Account key — store as string
        raw_key = row[col_key] if col_key < len(row) else None
        if raw_key is None or str(raw_key).strip() == "":
            continue
        account_key = str(raw_key).strip()

        # Amount
        raw_amount = row[col_amount] if col_amount < len(row) else None
        if raw_amount is None:
            continue
        try:
            amount = float(raw_amount)
        except (ValueError, TypeError):
            continue

        # Optional fields
        entry_no = str(row[col_entry]).strip() if col_entry is not None and col_entry < len(row) and row[col_entry] is not None else None
        territory = str(row[col_terr]).strip() if col_terr is not None and col_terr < len(row) and row[col_terr] is not None else None
        details   = str(row[col_details]).strip() if col_details is not None and col_details < len(row) and row[col_details] is not None else None

        batch.append({
            "upload_id":     upload_id,
            "entry_no":      entry_no,
            "date":          date_str,
            "territory_key": territory,
            "account_key":   account_key,
            "details":       details,
            "amount":        amount,
        })

        if len(batch) >= batch_size:
            _insert_gl_batch(db, batch)
            batch = []

    if batch:
        _insert_gl_batch(db, batch)


def _insert_gl_batch(db: Session, batch: list[dict]):
    db.execute(
        text(
            "INSERT INTO gl_entries "
            "(upload_id, entry_no, date, territory_key, account_key, details, amount) "
            "VALUES (:upload_id, :entry_no, :date, :territory_key, :account_key, :details, :amount)"
        ),
        batch,
    )
    db.commit()


# ---------------------------------------------------------------------------
# Default mappings from CoA
# ---------------------------------------------------------------------------

def _create_default_mappings(upload_id: int, db: Session):
    rows = db.execute(
        text(
            "SELECT account_key, report, class, sub_class, sub_class2, account, sub_account "
            "FROM chart_of_accounts WHERE upload_id = :upload_id"
        ),
        {"upload_id": upload_id},
    ).fetchall()

    batch = []
    for r in rows:
        account_key, report, cls, sub_cls, sub_cls2, account, sub_account = r
        # Build a human-readable line item from available CoA columns
        name_parts = [p for p in (sub_cls2, account, sub_account) if p]
        line_item = " > ".join(name_parts) if name_parts else account_key
        batch.append({
            "upload_id":    upload_id,
            "account_key":  account_key,
            "report":       report,
            "line_item":    line_item,
            "class":        cls,
            "sub_class":    sub_cls,
            "is_customized": 0,
        })

    if batch:
        db.execute(
            text(
                "INSERT OR REPLACE INTO account_mappings "
                "(upload_id, account_key, report, line_item, class, sub_class, is_customized) "
                "VALUES (:upload_id, :account_key, :report, :line_item, :class, :sub_class, :is_customized)"
            ),
            batch,
        )
        db.commit()
