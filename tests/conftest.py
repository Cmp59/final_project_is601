# tests/conftest.py

import subprocess
import sys
import time
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright
import requests
import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from app.database import get_db

BASE_URL = "http://localhost:8000"

@pytest.fixture(scope='session')
def fastapi_server():
    """
    Fixture to start the FastAPI server before E2E tests and stop it after tests complete.
    """
    # Get the project root (two levels up from tests/ directory)
    project_root = Path(__file__).resolve().parents[1]
    
    # Set environment variables for the server
    env = os.environ.copy()
    database_url = env.get('TEST_DATABASE_URL', 'postgresql+psycopg://postgres:postgres@localhost:5432/fastapi_test')
    env['TEST_DATABASE_URL'] = database_url
    env['DATABASE_URL'] = database_url
    
    # Import and clear the get_engine cache to ensure it uses the new environment
    # This must be done BEFORE starting the server
    try:
        from app.database import get_engine
        get_engine.cache_clear()
    except (ImportError, AttributeError):
        pass
    
    # Start FastAPI server using uvicorn
    fastapi_process = subprocess.Popen(
        [sys.executable, '-m', 'uvicorn', 'main:app', '--host', '0.0.0.0', '--port', '8000'],
        cwd=project_root,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    
    # Define the URL to check if the server is up
    server_url = 'http://localhost:8000/health'
    
    # Wait for the server to start by polling the health endpoint
    timeout = 60  # seconds - increased timeout
    start_time = time.time()
    server_up = False
    attempts = 0
    
    print("Starting FastAPI server...")
    
    while time.time() - start_time < timeout:
        attempts += 1
        try:
            response = requests.get(server_url, timeout=2)
            # Accept 200 (OK) or 503 (Service Unavailable due to DB not ready)
            if response.status_code in [200, 503]:
                server_up = True
                print(f"FastAPI server is responding (status: {response.status_code})")
                # For 503, wait a bit more for DB to become ready
                if response.status_code == 503:
                    print("Database not ready yet, waiting...")
                    time.sleep(3)
                break
        except requests.exceptions.ConnectionError as e:
            if attempts % 10 == 0:
                print(f"Waiting for server to start... (attempt {attempts})")
        except requests.exceptions.Timeout:
            if attempts % 10 == 0:
                print(f"Server timeout, retrying... (attempt {attempts})")
        except Exception as e:
            if attempts % 10 == 0:
                print(f"Error checking server: {e}")
        
        time.sleep(1)
    
    if not server_up:
        # Read process output for debugging
        stdout, stderr = fastapi_process.communicate(timeout=5)
        print("Server startup failed!")
        print("STDOUT:", stdout.decode() if stdout else "None")
        print("STDERR:", stderr.decode() if stderr else "None")
        fastapi_process.terminate()
        raise RuntimeError(f"FastAPI server failed to start within {timeout} seconds")
    
    # Wait for database to be truly ready by checking if we can query the users table
    db_ready = False
    db_attempts = 0
    db_start = time.time()
    db_timeout = 30
    
    while time.time() - db_start < db_timeout:
        db_attempts += 1
        try:
            engine = create_engine(database_url)
            with Session(engine) as session:
                session.execute(text("SELECT 1"))
                session.commit()
                db_ready = True
                print("Database is ready for queries")
                break
        except Exception as e:
            if db_attempts % 5 == 0:
                print(f"Waiting for database readiness... (attempt {db_attempts}): {e}")
            time.sleep(1)
    
    if not db_ready:
        print("Database failed to become ready!")
        fastapi_process.terminate()
        raise RuntimeError(f"Database failed to become ready within {db_timeout} seconds")
    
    print("FastAPI server and database are ready for E2E tests")
    
    yield
    
    # Terminate FastAPI server
    print("Shutting down FastAPI server...")
    fastapi_process.terminate()
    try:
        fastapi_process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        fastapi_process.kill()
    print("FastAPI server has been terminated.")

@pytest.fixture(scope="session")
def playwright_instance_fixture():
    """
    Fixture to manage Playwright's lifecycle.
    """
    with sync_playwright() as p:
        yield p

@pytest.fixture(scope="session")
def browser(playwright_instance_fixture, fastapi_server):
    """
    Fixture to launch a browser instance.
    Depends on fastapi_server to ensure server is running before browser tests.
    """
    browser = playwright_instance_fixture.chromium.launch(headless=True)
    yield browser
    browser.close()

@pytest.fixture(scope="function")
def page(browser):
    """
    Fixture to create a new page for each test.
    """
    page = browser.new_page()
    yield page
    page.close()

@pytest.fixture(scope="function")
def db_session(monkeypatch, tmp_path):
    """
    Fixture to provide a database session for unit and integration tests.
    Creates a fresh database session for each test and rolls back changes after.
    """
    from app.database import get_engine
    from app.models import Base
    
    # Create a file-based SQLite database for testing (avoids threading issues)
    db_file = tmp_path / "test.db"
    test_db_url = f"sqlite:///{db_file}"
    
    # Set environment variable before importing app to control get_engine
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    monkeypatch.setenv("TEST_DATABASE_URL", test_db_url)
    
    # Clear the get_engine cache to force a new engine for this test
    get_engine.cache_clear()
    
    # Now get the engine which will use our database URL
    engine = get_engine()
    
    # Create all tables
    Base.metadata.create_all(bind=engine)
    
    # Create a session
    session = Session(engine)
    
    yield session
    
    # Rollback any pending transactions and close the session
    session.rollback()
    session.close()
    
    # Drop all tables after test
    Base.metadata.drop_all(bind=engine)
    
    # Clear the cache again after the test
    get_engine.cache_clear()

@pytest.fixture(scope="function")
def client(db_session: Session):
    """
    Fixture to provide a FastAPI TestClient with mocked database dependency.
    Uses the db_session fixture for all database operations.
    """
    from fastapi.testclient import TestClient
    from main import app
    
    # Store the original override
    original_override = app.dependency_overrides.get(get_db)
    
    # Override the get_db dependency to use our test session
    def override_get_db():
        try:
            yield db_session
        finally:
            pass  # Don't close the session, let the fixture handle it
    
    app.dependency_overrides[get_db] = override_get_db
    
    client = TestClient(app)
    
    # Store the db_session in the client for access in fixtures
    client.db_session = db_session
    
    yield client
    
    # Restore original override or clear
    if original_override:
        app.dependency_overrides[get_db] = original_override
    else:
        app.dependency_overrides.pop(get_db, None)

@pytest.fixture(scope="function")
def authenticated_page(page):
    """Create an authenticated page by logging in a test user."""
    import uuid
    
    # Register a new user
    unique_email = f"testuser_{uuid.uuid4().hex[:8]}@test.com"
    password = "SecurePassword123!"
    
    # Register via API
    register_response = requests.post(
        f"{BASE_URL}/register",
        json={
            "email": unique_email,
            "password": password
        }
    )
    
    if register_response.status_code not in [201, 200]:
        # Try login if already exists
        login_response = requests.post(
            f"{BASE_URL}/login",
            json={
                "email": unique_email,
                "password": password
            }
        )
        if login_response.status_code != 200:
            raise Exception(f"Failed to register/login user: {register_response.text}")
        token = login_response.json().get("access_token")
        user_id = login_response.json().get("user_id")
    else:
        token = register_response.json().get("access_token")
        user_id = register_response.json().get("user_id")
    
    # Navigate to login page
    page.goto(f"http://localhost:8000/login")
    
    # Fill in login form
    page.fill("input[name='email']", unique_email)
    page.fill("input[name='password']", password)
    
    # Submit login
    page.click("button[type='submit']")
    
    # Wait for redirect to calculations dashboard
    page.wait_for_url("http://localhost:8000/calculations-dashboard", timeout=5000)
    
    return page, token, unique_email
