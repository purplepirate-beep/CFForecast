from .base import ForecastStrategy


class DSOAPDaysStrategy(ForecastStrategy):
    METHOD_ID = "dso_ap_days"
    METHOD_NAME = "DSO / AP Days"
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

        # Calculate average days ratio
        # days = (balance / revenue) * 90 (quarterly)
        rev_lookup = {(r[0], r[1]): r[2] for r in revenue_history}
        days_list = []
        for h in history:
            rev = rev_lookup.get((h[0], h[1]))
            if rev and rev != 0:
                days = abs(h[2] / rev) * 90
                days_list.append(days)

        if not days_list:
            return history[-1][2]

        avg_days = sum(days_list) / len(days_list)
        # Forecast: balance = (days / 90) * forecast_revenue
        return (avg_days / 90) * forecast_revenue
