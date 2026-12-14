from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import DateTime, String, func, ForeignKey, Numeric, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, server_default=func.current_timestamp()
    )

    def get_report_data(self, db: Session) -> dict:
        """Generate report statistics for all user's calculations.
        
        Args:
            db: Database session
            
        Returns:
            Dictionary containing calculation statistics
        """
        from sqlalchemy import func as sql_func
        
        calculations = db.query(Calculation).filter(Calculation.user_id == self.id).all()
        
        if not calculations:
            return {
                "total_calculations": 0,
                "operation_stats": {},
                "average_operand_a": 0,
                "average_operand_b": 0,
                "recent_calculations": []
            }
        
        # Count by operation type
        operation_counts = {}
        for calc in calculations:
            operation_counts[calc.type] = operation_counts.get(calc.type, 0) + 1
        
        # Calculate averages
        avg_a = sum(float(calc.a) for calc in calculations) / len(calculations)
        avg_b = sum(float(calc.b) for calc in calculations) / len(calculations)
        
        # Get recent calculations (last 10)
        # Sort by created_at DESC, then by ID DESC as tiebreaker
        recent = sorted(
            calculations,
            key=lambda x: (x.created_at or datetime.min, x.id),
            reverse=True
        )[:10]
        recent_data = [
            {
                "id": calc.id,
                "a": float(calc.a),
                "b": float(calc.b),
                "type": calc.type,
                "result": float(calc.result) if calc.result else None,
                "created_at": calc.created_at.isoformat() if calc.created_at else None
            }
            for calc in recent
        ]
        
        return {
            "total_calculations": len(calculations),
            "operation_stats": operation_counts,
            "average_operand_a": round(avg_a, 2),
            "average_operand_b": round(avg_b, 2),
            "recent_calculations": recent_data
        }


class CalculationType(str, Enum):
    """Enum for supported calculation types."""
    ADD = "Add"
    SUBTRACT = "Sub"
    MULTIPLY = "Multiply"
    DIVIDE = "Divide"


class Calculation(Base):
    """SQLAlchemy Calculation model for storing calculation records.
    
    Stores calculation operations with their operands and optional results.
    Optionally references a User for tracking calculation history by user.
    """
    __tablename__ = "calculations"

    id: Mapped[int] = mapped_column(primary_key=True)
    a: Mapped[float] = mapped_column(Numeric(precision=15, scale=4), nullable=False)
    b: Mapped[float] = mapped_column(Numeric(precision=15, scale=4), nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    result: Mapped[Optional[float]] = mapped_column(Numeric(precision=15, scale=4), nullable=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, server_default=func.current_timestamp()
    )
