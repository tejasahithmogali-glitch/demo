import os

os.environ.setdefault("CANTEEN_SCHEDULER_ENABLED", "false")
os.environ.setdefault("CANTEEN_AUTO_CREATE_TABLES", "false")
os.environ.setdefault("CANTEEN_DATABASE_URL", "sqlite:///./pytest_placeholder.db")
os.environ.setdefault("CANTEEN_JWT_SECRET", "test-secret-key-at-least-32-bytes-long")

from types import SimpleNamespace  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.db import Base, get_db  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import MenuItem, User, UserRole  # noqa: E402


@pytest.fixture()
def db(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = test_session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db):
    def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        test_client.close()
        app.dependency_overrides.clear()


@pytest.fixture()
def base_data(db):
    admin = User(
        name="Admin",
        email="admin@test.local",
        password_hash=hash_password("Admin@123"),
        role=UserRole.admin,
    )
    manager = User(
        name="Manager",
        email="manager@test.local",
        password_hash=hash_password("Manager@123"),
        role=UserRole.manager,
    )
    staff = User(
        name="Staff",
        email="staff@test.local",
        password_hash=hash_password("Staff@123"),
        role=UserRole.staff,
    )
    dosa = MenuItem(name="Masala Dosa", category="breakfast", unit="plate", shelf_life_days=1)
    chai = MenuItem(name="Masala Chai", category="beverage", unit="cup", shelf_life_days=1)
    db.add_all([admin, manager, staff, dosa, chai])
    db.commit()
    return SimpleNamespace(
        admin=admin, manager=manager, staff=staff, dosa=dosa, chai=chai
    )


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def headers(client, base_data):
    return {
        "admin": _login(client, "admin@test.local", "Admin@123"),
        "manager": _login(client, "manager@test.local", "Manager@123"),
        "staff": _login(client, "staff@test.local", "Staff@123"),
    }
