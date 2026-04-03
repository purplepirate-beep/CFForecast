from .base import ForecastStrategy


class DebtInterestStrategy(ForecastStrategy):
    METHOD_ID = "debt_interest"
    METHOD_NAME = "Debt / Interest Modeling"
    REPORT_TYPES = ["BS"]

    def forecast(
        self,
        history: list[tuple[int, int, float]],
        params: dict,
        context: dict,
    ) -> float:
        if not history:
            return 0.0

        last_balance = history[-1][2]

        # Calculate average quarterly change in debt
        if len(history) >= 2:
            changes = [
                history[i][2] - history[i - 1][2] for i in range(1, len(history))
            ]
            avg_change = sum(changes) / len(changes)
        else:
            avg_change = 0.0

        return last_balance + avg_change
