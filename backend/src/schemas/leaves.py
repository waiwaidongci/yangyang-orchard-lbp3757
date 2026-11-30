from pydantic import BaseModel, ConfigDict, Field


class WithdrawalInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    leaf: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    reason: str = Field(min_length=8, max_length=300)
