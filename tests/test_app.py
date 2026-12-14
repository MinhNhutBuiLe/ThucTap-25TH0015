import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

TEST_DIRECTORY = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(TEST_DIRECTORY.name) / 'test.sqlite3'}"

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def clients():
    manager = TestClient(app)
    manager.__enter__()
    setup = manager.post(
        "/api/setup",
        json={
            "username": "manager",
            "password": "secure-manager-password",
            "full_name": "Quản lý thử nghiệm",
        },
    )
    assert setup.status_code == 200
    employee_account = manager.post(
        "/api/accounts",
        json={
            "username": "employee",
            "password": "secure-employee-password",
            "full_name": "Nhân viên thử nghiệm",
            "role": "employee",
            "employee_id": "1",
        },
    )
    assert employee_account.status_code == 201
    employee = TestClient(app)
    employee.__enter__()
    login = employee.post(
        "/api/login",
        json={"username": "employee", "password": "secure-employee-password"},
    )
    assert login.status_code == 200
    yield manager, employee
    employee.__exit__(None, None, None)
    manager.__exit__(None, None, None)
    TEST_DIRECTORY.cleanup()


def test_csv_data_is_imported_once(clients):
    manager, _ = clients
    assert manager.get("/api/tables/Products").json()["total"] == 77
    assert manager.get("/api/tables/Orders").json()["total"] == 830


def test_employee_can_read_allowed_data_but_not_manage_or_report(clients):
    _, employee = clients
    assert employee.get("/api/tables/Customers").status_code == 200
    assert employee.get("/api/tables/Products").status_code == 200
    assert employee.get("/api/tables/Employees").status_code == 403
    assert employee.get("/api/reports").status_code == 403
    assert employee.post(
        "/api/tables/Customers",
        json={"values": {"CustomerID": "TST01", "CompanyName": "Thử nghiệm"}},
    ).status_code == 403


def test_employee_creates_an_order_and_stock_is_decremented(clients):
    _, employee = clients
    response = employee.post(
        "/api/orders",
        json={"customer_id": "VINET", "items": [{"product_id": "1", "quantity": 2}]},
    )
    assert response.status_code == 201, response.text
    assert response.json()["total"] == 36
    products = employee.get("/api/tables/Products?q=Chai").json()["rows"]
    assert products[0]["UnitsInStock"] == 37
    own_orders = employee.get("/api/tables/Orders").json()["rows"]
    assert any(row["OrderID"] == response.json()["order_id"] for row in own_orders)


def test_manager_can_create_update_and_delete_business_data(clients):
    manager, _ = clients
    created = manager.post(
        "/api/tables/Customers",
        json={"values": {"CustomerID": "TST01", "CompanyName": "Công ty thử nghiệm"}},
    )
    assert created.status_code == 201, created.text
    updated = manager.put(
        "/api/tables/Customers",
        json={
            "primary_key": {"CustomerID": "TST01"},
            "values": {"CompanyName": "Công ty đã cập nhật"},
        },
    )
    assert updated.status_code == 200
    deleted = manager.request(
        "DELETE",
        "/api/tables/Customers",
        json={"primary_key": {"CustomerID": "TST01"}, "values": {}},
    )
    assert deleted.status_code == 200


def test_manager_delete_respects_relationships_and_can_view_reports(clients):
    manager, _ = clients
    response = manager.request(
        "DELETE",
        "/api/tables/Customers",
        json={"primary_key": {"CustomerID": "VINET"}, "values": {}},
    )
    assert response.status_code == 409
    reports = manager.get("/api/reports")
    assert reports.status_code == 200
    assert reports.json()["orders"] >= 830
    assert any(row["year"] == "1996" for row in reports.json()["yearly"])


def test_first_manager_setup_cannot_be_repeated(clients):
    manager, _ = clients
    response = manager.post(
        "/api/setup",
        json={
            "username": "second-manager",
            "password": "another-secure-password",
            "full_name": "Quản lý thứ hai",
        },
    )
    assert response.status_code == 409


def test_assistant_reports_missing_provider_configuration(clients, monkeypatch):
    manager, _ = clients
    monkeypatch.delenv("AI_CLOUD_API_KEY", raising=False)
    monkeypatch.delenv("AI_CLOUD_MODEL", raising=False)
    response = manager.post(
        "/api/assistant",
        json={"provider": "cloud", "task": "sales_overview"},
    )
    assert response.status_code == 503
    assert "AI_CLOUD_API_KEY" in response.json()["detail"]


def test_local_ai_does_not_fall_back_to_cloud(clients, monkeypatch):
    manager, _ = clients
    monkeypatch.delenv("AI_LOCAL_MODEL", raising=False)
    monkeypatch.setenv("AI_CLOUD_API_KEY", "configured-cloud-key")
    monkeypatch.setenv("AI_CLOUD_MODEL", "configured-cloud-model")
    response = manager.post(
        "/api/assistant",
        json={"provider": "local", "message": "Tra cứu sản phẩm Chai"},
    )
    assert response.status_code == 503
    assert "AI_LOCAL_MODEL" in response.json()["detail"]


def test_cloud_ai_receives_only_fixed_task_and_aggregate_data(clients, monkeypatch):
    manager, _ = clients
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="Phân tích tổng hợp.", tool_calls=None)
                    )
                ]
            )

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions())
    )
    monkeypatch.setenv("AI_CLOUD_API_KEY", "test-key")
    monkeypatch.setenv("AI_CLOUD_MODEL", "test-model")
    monkeypatch.setattr("app.main.build_ai_client", lambda _: (client, "test-model"))
    response = manager.post(
        "/api/assistant",
        json={
            "provider": "cloud",
            "task": "sales_overview",
            "message": "Không được gửi tên khách hàng: VINET",
            "history": [{"role": "user", "content": "Thông tin cá nhân nhạy cảm"}],
        },
    )
    assert response.status_code == 200
    serialized_prompt = str(captured["messages"])
    assert "VINET" not in serialized_prompt
    assert "Thông tin cá nhân nhạy cảm" not in serialized_prompt
    assert "Tóm tắt tình hình bán hàng" in serialized_prompt
    assert "tools" not in captured
