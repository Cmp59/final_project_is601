"""
Integration tests for the reports API endpoint.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User, Calculation
from app.security import hash_password, create_access_token


@pytest.fixture
def authenticated_client(client: TestClient):
    """Fixture for an authenticated client with a test user."""
    # Use the same db_session that the client is using
    db_session = client.db_session
    
    user = User(
        username="test_user",
        email="test@example.com",
        password_hash=hash_password("testpassword123")
    )
    db_session.add(user)
    db_session.commit()

    token = create_access_token(user.id, user.email)
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client, user, token


class TestReportsEndpoint:
    """Test the GET /api/reports/summary endpoint."""

    def test_reports_endpoint_no_auth(self, client: TestClient):
        """Test that endpoint requires authentication."""
        response = client.get("/api/reports/summary")
        assert response.status_code == 401

    def test_reports_endpoint_invalid_token(self, client: TestClient):
        """Test that endpoint rejects invalid tokens."""
        client.headers.update({"Authorization": "Bearer invalid_token"})
        response = client.get("/api/reports/summary")
        assert response.status_code == 401

    def test_reports_endpoint_no_calculations(self, authenticated_client):
        """Test report endpoint when user has no calculations."""
        client, user, token = authenticated_client
        
        response = client.get("/api/reports/summary")
        
        assert response.status_code == 200
        data = response.json()
        assert data["total_calculations"] == 0
        assert data["operation_stats"] == {}
        assert data["average_operand_a"] == 0
        assert data["average_operand_b"] == 0
        assert data["recent_calculations"] == []

    def test_reports_endpoint_with_calculations(self, authenticated_client):
        """Test report endpoint with user's calculations."""
        client, user, token = authenticated_client
        
        # Create calculations using the same db_session that the client is using
        from app.models import Calculation
        
        calculations_data = [
            (10.0, 5.0, "Add", 15.0),
            (20.0, 8.0, "Sub", 12.0),
            (4.0, 3.0, "Multiply", 12.0),
        ]

        for a, b, op_type, result in calculations_data:
            calc = Calculation(
                a=a,
                b=b,
                type=op_type,
                result=result,
                user_id=user.id
            )
            client.db_session.add(calc)
        client.db_session.commit()

        response = client.get("/api/reports/summary")
        
        assert response.status_code == 200
        data = response.json()
        assert data["total_calculations"] == 3
        assert data["operation_stats"]["Add"] == 1
        assert data["operation_stats"]["Sub"] == 1
        assert data["operation_stats"]["Multiply"] == 1

    def test_reports_endpoint_response_schema(self, authenticated_client):
        """Test that response matches UserReportRead schema."""
        client, user, token = authenticated_client
        
        # Create a calculation
        calc = Calculation(
            a=5.0,
            b=3.0,
            type="Add",
            result=8.0,
            user_id=user.id
        )
        client.db_session.add(calc)
        client.db_session.commit()

        response = client.get("/api/reports/summary")
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify schema
        assert "total_calculations" in data
        assert "operation_stats" in data
        assert "average_operand_a" in data
        assert "average_operand_b" in data
        assert "recent_calculations" in data
        
        # Verify types
        assert isinstance(data["total_calculations"], int)
        assert isinstance(data["operation_stats"], dict)
        assert isinstance(data["average_operand_a"], (int, float))
        assert isinstance(data["average_operand_b"], (int, float))
        assert isinstance(data["recent_calculations"], list)

    def test_reports_isolation_between_users(self, client: TestClient, db_session: Session):
        """Test that users only see their own calculations."""
        # Create two users
        user1 = User(
            username="user1",
            email="user1@example.com",
            password_hash=hash_password("password123")
        )
        user2 = User(
            username="user2",
            email="user2@example.com",
            password_hash=hash_password("password123")
        )
        db_session.add(user1)
        db_session.add(user2)
        db_session.commit()

        # Create calculations for user1
        for i in range(3):
            calc = Calculation(
                a=float(i),
                b=float(i + 1),
                type="Add",
                result=float(2 * i + 1),
                user_id=user1.id
            )
            db_session.add(calc)

        # Create calculations for user2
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

        # Get report as user1
        token1 = create_access_token(user1.id, user1.email)
        client.headers.update({"Authorization": f"Bearer {token1}"})
        response1 = client.get("/api/reports/summary")
        data1 = response1.json()
        
        assert data1["total_calculations"] == 3
        assert data1["operation_stats"].get("Add") == 3
        assert data1["operation_stats"].get("Sub", 0) == 0

        # Get report as user2
        token2 = create_access_token(user2.id, user2.email)
        client.headers.update({"Authorization": f"Bearer {token2}"})
        response2 = client.get("/api/reports/summary")
        data2 = response2.json()
        
        assert data2["total_calculations"] == 5
        assert data2["operation_stats"].get("Sub") == 5
        assert data2["operation_stats"].get("Add", 0) == 0

    def test_reports_stats_accuracy(self, authenticated_client):
        """Test that statistics are calculated correctly."""
        client, user, token = authenticated_client
        
        # Create exactly 5 calculations
        calculations_data = [
            (10.0, 5.0, "Add", 15.0),
            (20.0, 8.0, "Add", 28.0),
            (4.0, 3.0, "Multiply", 12.0),
            (10.0, 2.0, "Divide", 5.0),
            (7.0, 3.0, "Sub", 4.0),
        ]

        for a, b, op_type, result in calculations_data:
            calc = Calculation(
                a=a,
                b=b,
                type=op_type,
                result=result,
                user_id=user.id
            )
            client.db_session.add(calc)
        client.db_session.commit()

        response = client.get("/api/reports/summary")
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify counts
        assert data["total_calculations"] == 5
        assert data["operation_stats"]["Add"] == 2
        assert data["operation_stats"]["Multiply"] == 1
        assert data["operation_stats"]["Divide"] == 1
        assert data["operation_stats"]["Sub"] == 1
        
        # Verify averages
        expected_avg_a = (10 + 20 + 4 + 10 + 7) / 5  # 10.2
        expected_avg_b = (5 + 8 + 3 + 2 + 3) / 5  # 4.2
        
        assert abs(data["average_operand_a"] - expected_avg_a) < 0.01
        assert abs(data["average_operand_b"] - expected_avg_b) < 0.01

    def test_reports_recent_calculations_order(self, authenticated_client):
        """Test that recent calculations are in correct order."""
        client, user, token = authenticated_client
        
        # Create calculations with delays to ensure different timestamps
        calc1 = Calculation(
            a=1.0,
            b=1.0,
            type="Add",
            result=2.0,
            user_id=user.id
        )
        client.db_session.add(calc1)
        client.db_session.commit()

        calc2 = Calculation(
            a=2.0,
            b=2.0,
            type="Add",
            result=4.0,
            user_id=user.id
        )
        client.db_session.add(calc2)
        client.db_session.commit()

        response = client.get("/api/reports/summary")
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["recent_calculations"]) == 2
        # Most recent should be first
        assert data["recent_calculations"][0]["result"] == 4.0
        assert data["recent_calculations"][1]["result"] == 2.0

    def test_reports_endpoint_response_content_type(self, authenticated_client):
        """Test that response has correct content type."""
        client, user, token = authenticated_client
        
        response = client.get("/api/reports/summary")
        
        assert response.status_code == 200
        assert "application/json" in response.headers["content-type"]

    def test_reports_with_expired_token(self, client: TestClient, db_session: Session):
        """Test that endpoint rejects expired tokens."""
        user = User(
            username="test_user",
            email="test@example.com",
            password_hash=hash_password("testpassword123")
        )
        db_session.add(user)
        db_session.commit()

        # Create a token with negative expiration (already expired)
        from datetime import datetime, timedelta, timezone
        from app.security import JWT_SECRET, JWT_ALGORITHM
        import jwt

        payload = {
            "sub": str(user.id),
            "email": user.email,
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) - timedelta(hours=1),  # Expired
        }
        expired_token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
        
        client.headers.update({"Authorization": f"Bearer {expired_token}"})
        response = client.get("/api/reports/summary")
        
        assert response.status_code == 401
