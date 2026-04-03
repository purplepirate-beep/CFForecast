from .base import ForecastStrategy
from .debt_interest import DebtInterestStrategy
from .dso_ap_days import DSOAPDaysStrategy
from .fixed_asset import FixedAssetScheduleStrategy
from .linear_regression import (
    MultipleLinearRegressionStrategy,
    SimpleLinearRegressionStrategy,
)
from .moving_average import MovingAverageStrategy
from .pct_of_revenue import PctOfRevenueStrategy
from .retained_earnings import RetainedEarningsStrategy
from .straight_line import StraightLineStrategy
from .top_down_bottom_up import BottomUpStrategy, TopDownStrategy

REGISTRY: dict[str, ForecastStrategy] = {
    s.METHOD_ID: s
    for s in [
        StraightLineStrategy(),
        MovingAverageStrategy(),
        SimpleLinearRegressionStrategy(),
        MultipleLinearRegressionStrategy(),
        TopDownStrategy(),
        BottomUpStrategy(),
        PctOfRevenueStrategy(),
        DSOAPDaysStrategy(),
        FixedAssetScheduleStrategy(),
        DebtInterestStrategy(),
        RetainedEarningsStrategy(),
    ]
}

PNL_METHODS = [s.describe() for s in REGISTRY.values() if "PnL" in s.REPORT_TYPES]
BS_METHODS = [s.describe() for s in REGISTRY.values() if "BS" in s.REPORT_TYPES]
