from .base import ForecastStrategy


class PctOfRevenueStrategy(ForecastStrategy):
    METHOD_ID = "pct_of_revenue"
    METHOD_NAME = "% of Revenue"
    REPORT_TYPES = ["BS"]

    def forecast(
        self,
        history: list[tuple[int, int, float]],
        params: dict,
        context: dict,
    ) -> float:
        revenue_history = context.get("revenue_history", [])
        forecast_revenue = context.get("forecast_revenue")

        if not revenue_history or forecast_revenue is None or not history:
            return history[-1][2] if history else 0.0

        rev_lookup = {(r[0], r[1]): r[2] for r in revenue_history}
        ratios = []
        for h in history:
            rev = rev_lookup.get((h[0], h[1]))
            if rev and rev != 0:
                ratios.append(h[2] / rev)

        if not ratios:
            return history[-1][2]

        avg_ratio = sum(ratios) / len(ratios)
        return avg_ratio * forecast_revenue
