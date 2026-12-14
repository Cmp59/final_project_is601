"""
Report routes for calculation statistics and history.
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import User
from app.schemas import UserReportRead


async def get_user_report(
    current_user: User,
    db: Session
) -> dict:
    """
    Get calculation report summary for the authenticated user.
    
    Args:
        current_user: The authenticated user from JWT token
        db: Database session
    
    Returns:
        UserReportRead: Report with calculation statistics
        - total_calculations: Total number of calculations
        - operation_stats: Breakdown by operation type
        - average_operand_a: Average value of first operand
        - average_operand_b: Average value of second operand
        - recent_calculations: Last 10 calculations
    
    Raises:
        HTTPException: If user is not authenticated
    """
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    report_data = current_user.get_report_data(db)
    return report_data


