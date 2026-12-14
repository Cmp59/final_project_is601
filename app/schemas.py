from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class CalculationType(str, Enum):
    """Supported calculation types."""
    ADD = "Add"
    SUBTRACT = "Sub"
    MULTIPLY = "Multiply"
    DIVIDE = "Divide"


class UserRegister(BaseModel):
    """Schema for user registration."""
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=8, max_length=255, repr=False, description="Password must be at least 8 characters")

    @field_validator("email")
    @classmethod
    def email_fits_database(cls, value: str) -> str:
        if len(value) > 100:
            raise ValueError("Email must be at most 100 characters")
        return value


class UserLogin(BaseModel):
    """Schema for user login."""
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(repr=False)


class Token(BaseModel):
    """Schema for JWT token response."""
    access_token: str
    token_type: str = "bearer"
    user_id: int | None = None
    email: str | None = None


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=50)
    email: EmailStr
    password: str = Field(min_length=1, repr=False)

    @field_validator("email")
    @classmethod
    def email_fits_database(cls, value: str) -> str:
        if len(value) > 100:
            raise ValueError("Email must be at most 100 characters")
        return value


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    created_at: datetime | None


class CalculationCreate(BaseModel):
    """Schema for creating a new calculation."""
    model_config = ConfigDict(extra="forbid")

    a: float = Field(..., description="First operand")
    b: float = Field(..., description="Second operand")
    type: str = Field(..., description="Calculation type: Add, Sub, Multiply, Divide")
    user_id: int | None = Field(None, description="Optional user ID")

    @field_validator("type")
    @classmethod
    def validate_type(cls, value: str) -> str:
        """Validate that type is a supported operation."""
        valid_types = {item.value for item in CalculationType}
        if value not in valid_types:
            raise ValueError(f"Type must be one of {valid_types}")
        return value

    @model_validator(mode="after")
    def validate_no_divide_by_zero(self) -> "CalculationCreate":
        """Prevent division by zero."""
        if self.type == CalculationType.DIVIDE.value and self.b == 0:
            raise ValueError("Cannot divide by zero")
        return self


class CalculationRead(BaseModel):
    """Schema for reading a calculation record."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    a: float
    b: float
    type: str
    result: float | None
    user_id: int | None
    created_at: datetime | None


class RecentCalculationRead(BaseModel):
    """Schema for recent calculation in report."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    a: float
    b: float
    type: str
    result: float | None
    created_at: datetime | None


class OperationStats(BaseModel):
    """Schema for operation type statistics."""
    model_config = ConfigDict(extra="forbid")

    operation: str = Field(..., description="Operation type (Add, Sub, Multiply, Divide)")
    count: int = Field(..., description="Number of times operation was performed")


class UserReportRead(BaseModel):
    """Schema for user calculation report."""
    model_config = ConfigDict(extra="forbid")

    total_calculations: int = Field(..., description="Total number of calculations")
    operation_stats: dict = Field(..., description="Count of calculations by operation type")
    average_operand_a: float = Field(..., description="Average value of first operand")
    average_operand_b: float = Field(..., description="Average value of second operand")
    recent_calculations: list[RecentCalculationRead] = Field(..., description="Last 10 calculations")
