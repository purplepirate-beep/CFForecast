from abc import ABC, abstractmethod


class ForecastStrategy(ABC):
    METHOD_ID: str
    METHOD_NAME: str
    REPORT_TYPES: list[str]  # ["PnL"], ["BS"], or ["PnL", "BS"]

    @abstractmethod
    def forecast(
        self,
        history: list[tuple[int, int, float]],  # [(year, quarter, amount)]
        params: dict,
        context: dict,  # e.g. {"revenue_history": [...], "forecast_revenue": float}
    ) -> float:
        ...

    def describe(self) -> dict:
        return {
            "id": self.METHOD_ID,
            "name": self.METHOD_NAME,
            "report_types": self.REPORT_TYPES,
        }
