"""
Unit tests for the reports module - calculation statistics and aggregation logic.
"""
import pytest
from datetime import datetime
from sqlalchemy.orm import Session

from app.models import User, Calculation
from app.database import get_db
from app.factory import CalculationFactory


class TestReportAggregation:
    """Test calculation aggregation logic."""

    def test_get_report_data_no_calculations(self, db_session: Session):
        """Test report data when user has no calculations."""
        user = User(
            username="test_user",
            email="test@example.com",
            password_hash="hashed_password"
        )
        db_session.add(user)
        db_session.commit()

        report_data = user.get_report_data(db_session)

        assert report_data["total_calculations"] == 0
        assert report_data["operation_stats"] == {}
        assert report_data["average_operand_a"] == 0
        assert report_data["average_operand_b"] == 0
        assert report_data["recent_calculations"] == []

    def test_get_report_data_single_calculation(self, db_session: Session):
        """Test report data with a single calculation."""
        user = User(
            username="test_user",
            email="test@example.com",
            password_hash="hashed_password"
        )
        db_session.add(user)
        db_session.commit()

        calc = Calculation(
            a=5.0,
            b=3.0,
            type="Add",
            result=8.0,
            user_id=user.id
        )
        db_session.add(calc)
        db_session.commit()

        report_data = user.get_report_data(db_session)

        assert report_data["total_calculations"] == 1
        assert report_data["operation_stats"]["Add"] == 1
        assert report_data["average_operand_a"] == 5.0
        assert report_data["average_operand_b"] == 3.0
        assert len(report_data["recent_calculations"]) == 1
        assert report_data["recent_calculations"][0]["result"] == 8.0

    def test_get_report_data_multiple_calculations(self, db_session: Session):
        """Test report data with multiple calculations."""
        user = User(
            username="test_user",
            email="test@example.com",
            password_hash="hashed_password"
        )
        db_session.add(user)
        db_session.commit()

        calculations_data = [
            (10.0, 5.0, "Add", 15.0),
            (20.0, 8.0, "Sub", 12.0),
            (4.0, 3.0, "Multiply", 12.0),
            (10.0, 2.0, "Divide", 5.0),
        ]

        for a, b, op_type, result in calculations_data:
            calc = Calculation(
                a=a,
                b=b,
                type=op_type,
                result=result,
                user_id=user.id
            )
            db_session.add(calc)
        db_session.commit()

        report_data = user.get_report_data(db_session)

        assert report_data["total_calculations"] == 4
        assert report_data["operation_stats"]["Add"] == 1
        assert report_data["operation_stats"]["Sub"] == 1
        assert report_data["operation_stats"]["Multiply"] == 1
        assert report_data["operation_stats"]["Divide"] == 1

    def test_get_report_data_average_calculation(self, db_session: Session):
        """Test that averages are calculated correctly."""
        user = User(
            username="test_user",
            email="test@example.com",
            password_hash="hashed_password"
        )
        db_session.add(user)
        db_session.commit()

        calculations_data = [
            (10.0, 20.0, "Add", 30.0),
            (20.0, 30.0, "Add", 50.0),
            (30.0, 40.0, "Add", 70.0),
        ]

        for a, b, op_type, result in calculations_data:
            calc = Calculation(
                a=a,
                b=b,
                type=op_type,
                result=result,
                user_id=user.id
            )
            db_session.add(calc)
        db_session.commit()

        report_data = user.get_report_data(db_session)

        expected_avg_a = (10.0 + 20.0 + 30.0) / 3  # 20.0
        expected_avg_b = (20.0 + 30.0 + 40.0) / 3  # 30.0

        assert report_data["average_operand_a"] == pytest.approx(expected_avg_a, rel=0.01)
        assert report_data["average_operand_b"] == pytest.approx(expected_avg_b, rel=0.01)

    def test_get_report_data_operation_breakdown(self, db_session: Session):
        """Test operation breakdown counts."""
        user = User(
            username="test_user",
            email="test@example.com",
            password_hash="hashed_password"
        )
        db_session.add(user)
        db_session.commit()

        for i in range(3):
            calc = Calculation(
                a=float(i),
                b=float(i + 1),
                type="Add",
                result=float(2 * i + 1),
                user_id=user.id
            )
            db_session.add(calc)

        for i in range(2):
            calc = Calculation(
                a=float(i),
                b=float(i + 1),
                type="Sub",
                result=float(i - (i + 1)),
                user_id=user.id
            )
            db_session.add(calc)

        db_session.commit()

        report_data = user.get_report_data(db_session)

        assert report_data["operation_stats"]["Add"] == 3
        assert report_data["operation_stats"]["Sub"] == 2
        assert report_data["operation_stats"].get("Multiply", 0) == 0
        assert report_data["operation_stats"].get("Divide", 0) == 0

    def test_get_report_data_recent_calculations_limit(self, db_session: Session):
        """Test that only last 10 calculations are returned."""
        user = User(
            username="test_user",
            email="test@example.com",
            password_hash="hashed_password"
        )
        db_session.add(user)
        db_session.commit()

        for i in range(15):
            calc = Calculation(
                a=float(i),
                b=float(i + 1),
                type="Add",
                result=float(2 * i + 1),
                user_id=user.id
            )
            db_session.add(calc)
        db_session.commit()

        report_data = user.get_report_data(db_session)

        assert report_data["total_calculations"] == 15
        assert len(report_data["recent_calculations"]) == 10

    def test_get_report_data_isolation_between_users(self, db_session: Session):
        """Test that users only see their own calculations in reports."""
        user1 = User(
            username="user1",
            email="user1@example.com",
            password_hash="hashed_password"
        )
        user2 = User(
            username="user2",
            email="user2@example.com",
            password_hash="hashed_password"
        )
        db_session.add(user1)
        db_session.add(user2)
        db_session.commit()

        # Add calculations for user1
        for i in range(3):
            calc = Calculation(
                a=float(i),
                b=float(i + 1),
                type="Add",
                result=float(2 * i + 1),
                user_id=user1.id
            )
            db_session.add(calc)

        # Add calculations for user2
        for i in range(5):
            calc = Calculation(
                a=float(i * 10),
                b=float(i * 10 + 1),
                type="Sub",
                result=float(i * 10 - (i * 10 + 1)),
                user_id=user2.id
            )
            db_session.add(calc)

        db_session.commit()

        # Get report for user1
        report1 = user1.get_report_data(db_session)
        assert report1["total_calculations"] == 3
        assert report1["operation_stats"].get("Add") == 3
        assert report1["operation_stats"].get("Sub", 0) == 0

        # Get report for user2
        report2 = user2.get_report_data(db_session)
        assert report2["total_calculations"] == 5
        assert report2["operation_stats"].get("Sub") == 5
        assert report2["operation_stats"].get("Add", 0) == 0

    def test_get_report_data_with_null_result(self, db_session: Session):
        """Test handling of calculations with null results."""
        user = User(
            username="test_user",
            email="test@example.com",
            password_hash="hashed_password"
        )
        db_session.add(user)
        db_session.commit()

        calc1 = Calculation(
            a=5.0,
            b=3.0,
            type="Add",
            result=8.0,
            user_id=user.id
        )
        calc2 = Calculation(
            a=10.0,
            b=2.0,
            type="Divide",
            result=None,  # Null result
            user_id=user.id
        )
        db_session.add(calc1)
        db_session.add(calc2)
        db_session.commit()

        report_data = user.get_report_data(db_session)

        assert report_data["total_calculations"] == 2
        assert len(report_data["recent_calculations"]) == 2
        # Most recent (calc2) should be first
        assert report_data["recent_calculations"][0]["result"] is None
        # Older (calc1) should be second
        assert report_data["recent_calculations"][1]["result"] == 8.0
