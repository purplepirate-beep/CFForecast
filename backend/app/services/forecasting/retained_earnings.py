from .base import ForecastStrategy


class RetainedEarningsStrategy(ForecastStrategy):
    METHOD_ID = "retained_earnings"
    METHOD_NAME = "Retained Earnings Calculation"
    REPORT_TYPES = ["BS"]

    def forecast(
        self,
        history: list[tuple[int, int, float]],
        params: dict,
        context: dict,
    ) -> float:
        if not history:
            return 0.0

        last_re = history[-1][2]
        forecast_net_income = context.get("forecast_net_income", 0.0)

        # Estimate dividends from history
        dividend_history = context.get("dividend_history", [])
        if dividend_history:
            avg_dividends = sum(d[2] for d in dividend_history) / len(dividend_history)
        else:
            avg_dividends = 0.0

        return last_re + forecast_net_income - abs(avg_dividends)
