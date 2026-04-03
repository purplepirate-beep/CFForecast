from sqlalchemy import text
from sqlalchemy.orm import Session


def aggregate(upload_id: int, quarters: list[dict], db: Session) -> list[dict]:
    # Save selected quarters
    db.execute(
        text("DELETE FROM selected_quarters WHERE upload_id = :upload_id"),
        {"upload_id": upload_id},
    )
    for q in quarters:
        db.execute(
            text(
                "INSERT INTO selected_quarters (upload_id, year, quarter) "
                "VALUES (:upload_id, :year, :quarter)"
            ),
            {"upload_id": upload_id, "year": q["year"], "quarter": q["quarter"]},
        )
    db.commit()

    # Clear prior results
    db.execute(
        text("DELETE FROM quarterly_statements WHERE upload_id = :upload_id"),
        {"upload_id": upload_id},
    )

    # Build quarter filter
    quarter_conditions = " OR ".join(
        f"(CAST(strftime('%Y', gl.date) AS INTEGER) = {q['year']} "
        f"AND CAST((CAST(strftime('%m', gl.date) AS INTEGER) - 1) / 3 + 1 AS INTEGER) = {q['quarter']})"
        for q in quarters
    )

    query = f"""
        INSERT INTO quarterly_statements (upload_id, year, quarter, report, line_item, amount)
        SELECT
            gl.upload_id,
            CAST(strftime('%Y', gl.date) AS INTEGER) as year,
            CAST((CAST(strftime('%m', gl.date) AS INTEGER) - 1) / 3 + 1 AS INTEGER) as quarter,
            am.report,
            am.line_item,
            SUM(gl.amount) as amount
        FROM gl_entries gl
        JOIN account_mappings am ON gl.upload_id = am.upload_id AND gl.account_key = am.account_key
        WHERE gl.upload_id = :upload_id AND ({quarter_conditions})
        GROUP BY gl.upload_id, year, quarter, am.report, am.line_item
    """

    db.execute(text(query), {"upload_id": upload_id})
    db.commit()

    rows = db.execute(
        text(
            "SELECT year, quarter, report, line_item, amount "
            "FROM quarterly_statements WHERE upload_id = :upload_id "
            "ORDER BY report, line_item, year, quarter"
        ),
        {"upload_id": upload_id},
    ).fetchall()

    return [
        {
            "year": r[0],
            "quarter": r[1],
            "report": r[2],
            "line_item": r[3],
            "amount": r[4],
        }
        for r in rows
    ]
