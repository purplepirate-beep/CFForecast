from .base import ForecastStrategy


class StraightLineStrategy(ForecastStrategy):
    METHOD_ID = "straight_line"
    METHOD_NAME = "Straight-Line (Historical Growth)"
    REPORT_TYPES = ["PnL", "BS"]

    def forecast(
        self,
        history: list[tuple[int, int, float]],
        params: dict,
        context: dict,
    ) -> float:
        if len(history) < 2:
            return history[-1][2] if history else 0.0

        amounts = [h[2] for h in history]

        # Calculate average period-over-period growth rate
        growth_rates = []
        for i in range(1, len(amounts)):
            if amounts[i - 1] != 0:
                rate = (amounts[i] - amounts[i - 1]) / abs(amounts[i - 1])
                growth_rates.append(rate)

        if not growth_rates:
            return amounts[-1]

        avg_growth = sum(growth_rates) / len(growth_rates)
        return amounts[-1] * (1 + avg_growth)
