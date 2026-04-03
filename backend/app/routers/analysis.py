from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import verify_upload
from ..schemas import AnalyzeRequest
from ..services.aggregator import aggregate

router = APIRouter(prefix="/api/v1/uploads", tags=["analysis"])


@router.post("/{upload_id}/analyze")
def analyze(
    body: AnalyzeRequest,
    upload_id: int = Depends(verify_upload),
    db: Session = Depends(get_db),
):
    quarters = [{"year": q.year, "quarter": q.quarter} for q in body.quarters]
    if not quarters:
        raise HTTPException(status_code=422, detail="No quarters selected")

    results = aggregate(upload_id, quarters, db)

    db.execute(
        text("UPDATE uploads SET status = 'analyzed' WHERE id = :id"),
        {"id": upload_id},
    )
    db.commit()

    return {"detail": f"Analyzed {len(results)} line items", "count": len(results)}


@router.get("/{upload_id}/statements")
def get_statements(
    report: str | None = None,
    year: int | None = None,
    quarter: int | None = None,
    upload_id: int = Depends(verify_upload),
    db: Session = Depends(get_db),
):
    query = (
        "SELECT qs.year, qs.quarter, qs.report, qs.line_item, qs.amount, "
        "am.class, am.sub_class "
        "FROM quarterly_statements qs "
        "LEFT JOIN account_mappings am ON qs.upload_id = am.upload_id "
        "AND qs.line_item = am.line_item AND qs.report = am.report "
        "WHERE qs.upload_id = :upload_id"
    )
    params: dict = {"upload_id": upload_id}

    if report:
        query += " AND qs.report = :report"
        params["report"] = report
    if year:
        query += " AND qs.year = :year"
        params["year"] = year
    if quarter:
        query += " AND qs.quarter = :quarter"
        params["quarter"] = quarter

    query += " GROUP BY qs.year, qs.quarter, qs.report, qs.line_item"
    query += " ORDER BY qs.report, am.class, am.sub_class, qs.line_item"

    rows = db.execute(text(query), params).fetchall()

    return [
        {
            "year": r[0],
            "quarter": r[1],
            "report": r[2],
            "line_item": r[3],
            "amount": r[4],
            "class_name": r[5],
            "sub_class": r[6],
        }
        for r in rows
    ]


@router.get("/{upload_id}/statements/trend")
def get_trend(
    report: str,
    line_item: str,
    upload_id: int = Depends(verify_upload),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        text(
            "SELECT year, quarter, amount FROM quarterly_statements "
            "WHERE upload_id = :upload_id AND report = :report AND line_item = :line_item "
            "ORDER BY year, quarter"
        ),
        {"upload_id": upload_id, "report": report, "line_item": line_item},
    ).fetchall()

    return [{"year": r[0], "quarter": r[1], "amount": r[2]} for r in rows]
