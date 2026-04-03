from pydantic import BaseModel, EmailStr


class AuthRequest(BaseModel):
    email: str
    password: str


class AuthResponse(BaseModel):
    access_token: str
    email: str


class UploadResponse(BaseModel):
    id: int
    filename: str
    status: str
    created_at: str


class QuarterInfo(BaseModel):
    year: int
    quarter: int
    label: str


class AccountMapping(BaseModel):
    account_key: int
    sub_account: str
    report: str
    line_item: str
    class_name: str | None = None
    sub_class: str | None = None
    is_customized: bool = False


class MappingUpdate(BaseModel):
    account_key: int
    report: str
    line_item: str
    class_name: str | None = None
    sub_class: str | None = None


class MappingsResponse(BaseModel):
    accounts: list[AccountMapping]
    line_items: dict[str, list[str]]


class AnalyzeRequest(BaseModel):
    quarters: list[QuarterInfo]


class StatementRow(BaseModel):
    line_item: str
    class_name: str | None = None
    sub_class: str | None = None
    amount: float


class ForecastConfigItem(BaseModel):
    report: str
    line_item: str
    method: str
    params: dict | None = None


class ForecastRequest(BaseModel):
    target_year: int
    target_quarter: int


class ForecastResultRow(BaseModel):
    line_item: str
    amount: float
    method: str
    prior_amount: float | None = None
