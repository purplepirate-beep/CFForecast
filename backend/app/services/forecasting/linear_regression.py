import numpy as np
from scipy import stats

from .base import ForecastStrategy


class SimpleLinearRegressionStrategy(ForecastStrategy):
    METHOD_ID = "simple_linear_regression"
    METHOD_NAME = "Simple Linear Regression"
    REPORT_TYPES = ["PnL"]

    def forecast(
        self,
        history: list[tuple[int, int, float]],
        params: dict,
        context: dict,
    ) -> float:
        if len(history) < 2:
            return history[-1][2] if history else 0.0

        x = np.arange(len(history), dtype=float)
        y = np.array([h[2] for h in history], dtype=float)

        slope, intercept, _, _, _ = stats.linregress(x, y)
        next_x = len(history)
        return float(slope * next_x + intercept)


class MultipleLinearRegressionStrategy(ForecastStrategy):
    METHOD_ID = "multiple_linear_regression"
    METHOD_NAME = "Multiple Linear Regression"
    REPORT_TYPES = ["PnL"]

    def forecast(
        self,
        history: list[tuple[int, int, float]],
        params: dict,
        context: dict,
    ) -> float:
        if len(history) < 3:
            return history[-1][2] if history else 0.0

        # Use time index and quarter seasonality as features
        n = len(history)
        time_idx = np.arange(n, dtype=float)
        quarter_sin = np.array(
            [np.sin(2 * np.pi * h[1] / 4) for h in history], dtype=float
        )
        quarter_cos = np.array(
            [np.cos(2 * np.pi * h[1] / 4) for h in history], dtype=float
        )

        X = np.column_stack([time_idx, quarter_sin, quarter_cos, np.ones(n)])
        y = np.array([h[2] for h in history], dtype=float)

        # Least squares fit
        coeffs, _, _, _ = np.linalg.lstsq(X, y, rcond=None)

        # Predict next period
        next_year, next_quarter = _next_quarter(history[-1][0], history[-1][1])
        next_x = np.array(
            [
                n,
                np.sin(2 * np.pi * next_quarter / 4),
                np.cos(2 * np.pi * next_quarter / 4),
                1.0,
            ]
        )
        return float(next_x @ coeffs)


def _next_quarter(year: int, quarter: int) -> tuple[int, int]:
    if quarter == 4:
        return year + 1, 1
    return year, quarter + 1
