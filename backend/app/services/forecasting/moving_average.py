from .base import ForecastStrategy


class MovingAverageStrategy(ForecastStrategy):
    METHOD_ID = "moving_average"
    METHOD_NAME = "Moving Average"
    REPORT_TYPES = ["PnL"]

    def forecast(
        self,
        history: list[tuple[int, int, float]],
        params: dict,
        context: dict,
    ) -> float:
        n = params.get("periods", 4)
        amounts = [h[2] for h in history]

        if not amounts:
            return 0.0

        window = amounts[-n:] if len(amounts) >= n else amounts
        return sum(window) / len(window)
