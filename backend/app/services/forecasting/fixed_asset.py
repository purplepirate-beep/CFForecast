from .base import ForecastStrategy


class FixedAssetScheduleStrategy(ForecastStrategy):
    METHOD_ID = "fixed_asset_schedule"
    METHOD_NAME = "Fixed Asset (PP&E) Schedule"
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

        # Estimate capex as average quarter-over-quarter increase
        increases = []
        for i in range(1, len(history)):
            diff = history[i][2] - history[i - 1][2]
            if diff > 0:
                increases.append(diff)

        avg_capex = sum(increases) / len(increases) if increases else 0.0

        # Estimate depreciation as average quarter-over-quarter decrease
        decreases = []
        for i in range(1, len(history)):
            diff = history[i - 1][2] - history[i][2]
            if diff > 0:
                decreases.append(diff)

        avg_depreciation = sum(decreases) / len(decreases) if decreases else 0.0

        return last_balance + avg_capex - avg_depreciation
