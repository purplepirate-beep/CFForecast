from .base import ForecastStrategy


class TopDownStrategy(ForecastStrategy):
    METHOD_ID = "top_down"
    METHOD_NAME = "Top-Down (% of Total)"
    REPORT_TYPES = ["PnL"]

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

        # Calculate average ratio to revenue across historical periods
        ratios = []
        rev_lookup = {(r[0], r[1]): r[2] for r in revenue_history}
        for h in history:
            rev = rev_lookup.get((h[0], h[1]))
            if rev and rev != 0:
                ratios.append(h[2] / rev)

        if not ratios:
            return history[-1][2]

        avg_ratio = sum(ratios) / len(ratios)
        return avg_ratio * forecast_revenue


class BottomUpStrategy(ForecastStrategy):
    METHOD_ID = "bottom_up"
    METHOD_NAME = "Bottom-Up (Sum of Components)"
    REPORT_TYPES = ["PnL"]

    def forecast(
        self,
        history: list[tuple[int, int, float]],
        params: dict,
        context: dict,
    ) -> float:
        # Bottom-up sums child forecasts provided in context
        child_forecasts = context.get("child_forecasts", [])
        if child_forecasts:
            return sum(child_forecasts)
        # Fallback: use last known value
        return history[-1][2] if history else 0.0
