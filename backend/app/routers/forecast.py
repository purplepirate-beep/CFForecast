import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..dependencies import verify_upload
from ..schemas import ForecastConfigItem, ForecastRequest
from ..services.forecasting import BS_METHODS, PNL_METHODS, REGISTRY

router = APIRouter(prefix="/api/v1/uploads", tags=["forecast"])


@router.get("/{upload_id}/forecast/methods")
def get_methods(
    upload_id: int,
    user: dict = Depends(get_current_user),
):
    return {"pnl": PNL_METHODS, "bs": BS_METHODS}


@router.get("/{upload_id}/forecast/config")
def get_forecast_config(
    upload_id: int = Depends(verify_upload),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        text(
            "SELECT report, line_item, method, params "
            "FROM forecast_configs WHERE upload_id = :upload_id"
        ),
        {"upload_id": upload_id},
    ).fetchall()

    return [
        {
            "report": r[0],
            "line_item": r[1],
            "method": r[2],
            "params": json.loads(r[3]) if r[3] else None,
        }
        for r in rows
    ]


@router.put("/{upload_id}/forecast/config")
def update_forecast_config(
    configs: list[ForecastConfigItem],
    upload_id: int = Depends(verify_upload),
    db: Session = Depends(get_db),
):
    for cfg in configs:
        if cfg.method not in REGISTRY:
            raise HTTPException(
                status_code=422, detail=f"Unknown method: {cfg.method}"
            )
        db.execute(
            text(
                "INSERT OR REPLACE INTO forecast_configs "
                "(upload_id, report, line_item, method, params) "
                "VALUES (:upload_id, :report, :line_item, :method, :params)"
            ),
            {
                "upload_id": upload_id,
                "report": cfg.report,
                "line_item": cfg.line_item,
                "method": cfg.method,
                "params": json.dumps(cfg.params) if cfg.params else None,
            },
        )
    db.commit()
    return {"detail": f"Saved {len(configs)} forecast configs"}


@router.post("/{upload_id}/forecast/run")
def run_forecast(
    body: ForecastRequest,
    upload_id: int = Depends(verify_upload),
    db: Session = Depends(get_db),
):
    # Load all configs
    configs = db.execute(
        text(
            "SELECT report, line_item, method, params "
            "FROM forecast_configs WHERE upload_id = :upload_id"
        ),
        {"upload_id": upload_id},
    ).fetchall()

    if not configs:
        raise HTTPException(
            status_code=422,
            detail="No forecast methods configured. Please select methods first.",
        )

    # Load all historical statements
    all_statements = db.execute(
        text(
            "SELECT report, line_item, year, quarter, amount "
            "FROM quarterly_statements WHERE upload_id = :upload_id "
            "ORDER BY year, quarter"
        ),
        {"upload_id": upload_id},
    ).fetchall()

    # Build lookups
    history_map: dict[tuple[str, str], list[tuple[int, int, float]]] = {}
    for r in all_statements:
        key = (r[0], r[1])
        if key not in history_map:
            history_map[key] = []
        history_map[key].append((r[2], r[3], r[4]))

    # Get revenue history for context
    revenue_keys = [k for k in history_map if k[0] == "PnL" and "Sales" in k[1]]
    revenue_history: list[tuple[int, int, float]] = []
    if revenue_keys:
        rev_by_quarter: dict[tuple[int, int], float] = {}
        for key in revenue_keys:
            for year, quarter, amount in history_map[key]:
                rev_by_quarter[(year, quarter)] = (
                    rev_by_quarter.get((year, quarter), 0.0) + amount
                )
        revenue_history = sorted(
            [(y, q, a) for (y, q), a in rev_by_quarter.items()]
        )

    # Run PnL forecasts first (BS methods may depend on revenue forecast)
    forecast_revenue = None
    pnl_results: dict[str, float] = {}
    bs_results: dict[str, float] = {}

    # Clear prior results for this target
    db.execute(
        text(
            "DELETE FROM forecast_results WHERE upload_id = :upload_id "
            "AND year = :year AND quarter = :quarter"
        ),
        {
            "upload_id": upload_id,
            "year": body.target_year,
            "quarter": body.target_quarter,
        },
    )

    # Sort configs: PnL first, then BS; revenue line items first within PnL
    pnl_configs = [(r[0], r[1], r[2], r[3]) for r in configs if r[0] == "PnL"]
    bs_configs = [(r[0], r[1], r[2], r[3]) for r in configs if r[0] == "BS"]
    pnl_revenue = [c for c in pnl_configs if "Sales" in c[1]]
    pnl_other = [c for c in pnl_configs if "Sales" not in c[1]]

    for report, line_item, method_id, params_json in pnl_revenue + pnl_other:
        history = history_map.get((report, line_item), [])
        strategy = REGISTRY.get(method_id)
        if not strategy:
            continue

        params = json.loads(params_json) if params_json else {}
        context = {
            "revenue_history": revenue_history,
            "forecast_revenue": forecast_revenue,
        }

        amount = strategy.forecast(history, params, context)
        pnl_results[line_item] = amount

        if "Sales" in line_item and forecast_revenue is None:
            forecast_revenue = amount

    # Calculate net income for retained earnings context
    forecast_net_income = sum(pnl_results.values())

    # Get dividend history for retained earnings
    dividend_history: list[tuple[int, int, float]] = []
    for k, v in history_map.items():
        if "Dividend" in k[1]:
            dividend_history.extend(v)

    for report, line_item, method_id, params_json in bs_configs:
        history = history_map.get((report, line_item), [])
        strategy = REGISTRY.get(method_id)
        if not strategy:
            continue

        params = json.loads(params_json) if params_json else {}
        context = {
            "revenue_history": revenue_history,
            "forecast_revenue": forecast_revenue,
            "forecast_net_income": forecast_net_income,
            "dividend_history": dividend_history,
        }

        amount = strategy.forecast(history, params, context)
        bs_results[line_item] = amount

    # Save results
    all_ordered_configs = pnl_revenue + pnl_other + bs_configs
    for line_item, amount in {**pnl_results, **bs_results}.items():
        report = "PnL" if line_item in pnl_results else "BS"
        method = next(
            (c[2] for c in all_ordered_configs if c[1] == line_item), "unknown"
        )
        db.execute(
            text(
                "INSERT INTO forecast_results "
                "(upload_id, year, quarter, report, line_item, amount, method) "
                "VALUES (:upload_id, :year, :quarter, :report, :line_item, :amount, :method)"
            ),
            {
                "upload_id": upload_id,
                "year": body.target_year,
                "quarter": body.target_quarter,
                "report": report,
                "line_item": line_item,
                "amount": amount,
                "method": method,
            },
        )
    db.commit()

    db.execute(
        text("UPDATE uploads SET status = 'forecast_ready' WHERE id = :id"),
        {"id": upload_id},
    )
    db.commit()

    def _get_prior(report: str, line_item: str) -> float | None:
        history = history_map.get((report, line_item), [])
        return history[-1][2] if history else None

    return {
        "PnL": [
            {
                "line_item": li,
                "amount": round(amt, 2),
                "method": next(
                    (c[2] for c in pnl_revenue + pnl_other if c[1] == li), "unknown"
                ),
                "prior_amount": _get_prior("PnL", li),
            }
            for li, amt in pnl_results.items()
        ],
        "BS": [
            {
                "line_item": li,
                "amount": round(amt, 2),
                "method": next(
                    (c[2] for c in bs_configs if c[1] == li), "unknown"
                ),
                "prior_amount": _get_prior("BS", li),
            }
            for li, amt in bs_results.items()
        ],
    }


@router.get("/{upload_id}/forecast/results")
def get_forecast_results(
    year: int | None = None,
    quarter: int | None = None,
    upload_id: int = Depends(verify_upload),
    db: Session = Depends(get_db),
):
    query = (
        "SELECT year, quarter, report, line_item, amount, method "
        "FROM forecast_results WHERE upload_id = :upload_id"
    )
    params: dict = {"upload_id": upload_id}

    if year:
        query += " AND year = :year"
        params["year"] = year
    if quarter:
        query += " AND quarter = :quarter"
        params["quarter"] = quarter

    query += " ORDER BY report, line_item"

    rows = db.execute(text(query), params).fetchall()

    result: dict = {"PnL": [], "BS": []}
    for r in rows:
        entry = {
            "year": r[0],
            "quarter": r[1],
            "line_item": r[3],
            "amount": r[4],
            "method": r[5],
        }
        if r[2] in result:
            result[r[2]].append(entry)

    return result
