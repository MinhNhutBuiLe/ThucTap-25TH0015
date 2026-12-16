import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

TEST_DIRECTORY = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(TEST_DIRECTORY.name) / 'test.sqlite3'}"

import app.main as main_module  # noqa: E402

from app.main import (  # noqa: E402
    ENGINE,
    FOREIGN_KEYS,
    PRIMARY_KEYS,
    TABLE_COLUMNS,
    app,
    quote_identifier,
)


def create_test_schema():
    with ENGINE.begin() as connection:
        for table, columns in TABLE_COLUMNS.items():
            definitions = [f"{quote_identifier(column)} TEXT" for column in columns]
            if PRIMARY_KEYS[table]:
                key = ", ".join(quote_identifier(column) for column in PRIMARY_KEYS[table])
                definitions.append(f"PRIMARY KEY ({key})")
            for (child_table, column), (parent_table, parent_column) in FOREIGN_KEYS.items():
                if child_table == table:
                    definitions.append(
                        f"FOREIGN KEY ({quote_identifier(column)}) "
                        f"REFERENCES {quote_identifier(parent_table)}"
                        f"({quote_identifier(parent_column)})"
                    )
            connection.exec_driver_sql(
                f"CREATE TABLE {quote_identifier(table)} ({', '.join(definitions)})"
            )

        connection.exec_driver_sql(
            """INSERT INTO Employees (EmployeeID, LastName, FirstName)
               VALUES ('1', 'Test', 'Employee')"""
        )
        connection.exec_driver_sql(
            """INSERT INTO Categories (CategoryID, CategoryName)
               VALUES ('1', 'Đồ uống')"""
        )
        connection.exec_driver_sql(
            """INSERT INTO Customers (CustomerID, CompanyName, City)
               VALUES ('VINET', 'Vins et alcools Chevalier', 'Reims')"""
        )
        connection.exec_driver_sql(
            """INSERT INTO Products
               (ProductID, ProductName, CategoryID, UnitPrice, UnitsInStock,
                UnitsOnOrder, ReorderLevel, Discontinued)
               VALUES ('1', 'Chai', '1', '18', '39', '0', '10', '0')"""
        )
        connection.exec_driver_sql(
            """INSERT INTO Orders (OrderID, CustomerID, EmployeeID, OrderDate)
               VALUES ('10248', 'VINET', '1', '1996-07-04')"""
        )
        connection.exec_driver_sql(
            """INSERT INTO "Order Details" (OrderID, ProductID, UnitPrice, Quantity, Discount)
               VALUES ('10248', '1', '18', '1', '0')"""
        )


@pytest.fixture(scope="module")
def clients():
    create_test_schema()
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


def test_app_reads_existing_database_data_without_csv_import(clients):
    manager, _ = clients
    assert manager.get("/api/tables/Products").json()["total"] == 1
    assert manager.get("/api/tables/Orders").json()["total"] == 1
    table_keys = {
        table["name"]: table["primary_key"]
        for table in manager.get("/api/tables").json()
    }
    assert table_keys["Region"] == []


def test_binary_image_columns_are_excluded_from_table_responses(clients):
    manager, _ = clients
    with ENGINE.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE Employees SET Photo = ? WHERE EmployeeID = ?", (b"\xff\x00", "1")
        )
        connection.exec_driver_sql(
            "UPDATE Categories SET Picture = ? WHERE CategoryID = ?", (b"\x00\xff", "1")
        )

    employees = manager.get("/api/tables/Employees?q=Test").json()
    categories = manager.get("/api/tables/Categories").json()
    assert "Photo" not in employees["columns"]
    assert "Photo" not in employees["rows"][0]
    assert "Picture" not in categories["columns"]
    assert "Picture" not in categories["rows"][0]


def test_sqlserver_dialect_generates_sqlserver_schema_and_queries(monkeypatch):
    from sqlalchemy.dialects import mssql

    monkeypatch.setattr(main_module, "ENGINE", SimpleNamespace(dialect=mssql.dialect()))
    assert main_module.quote_identifier("Order Details") == "[Order Details]"
    assert main_module.top_clause(10) == "TOP (10) "
    assert main_module.limit_suffix(10) == ""
    assert main_module.text_cast("Notes") == "CAST([Notes] AS NVARCHAR(MAX))"
    assert main_module.nullable_value(0) == 0
    assert "OUTPUT INSERTED.id VALUES" in main_module.returning_identity(
        "INSERT INTO [dbo].[users] ([username]) VALUES (?)", "id"
    )

    class CaptureConnection:
        statements = []

        def execute(self, sql, parameters=()):
            self.statements.append(sql)

    connection = CaptureConnection()
    main_module.create_app_tables(connection)
    assert any("IDENTITY(1,1)" in statement for statement in connection.statements)
    assert any("DATETIME2" in statement for statement in connection.statements)


def test_tables_without_primary_keys_are_not_updated_or_deleted(clients):
    manager, _ = clients
    created = manager.post(
        "/api/tables/Region",
        json={"values": {"RegionID": "1", "RegionDescription": "Vùng thử nghiệm"}},
    )
    assert created.status_code == 201
    update = manager.put(
        "/api/tables/Region",
        json={"primary_key": {"RegionID": "1"}, "values": {"RegionDescription": "Đã sửa"}},
    )
    assert update.status_code == 409
    delete = manager.request(
        "DELETE",
        "/api/tables/Region",
        json={"primary_key": {"RegionID": "1"}, "values": {}},
    )
    assert delete.status_code == 409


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
    assert int(products[0]["UnitsInStock"]) == 37
    own_orders = employee.get("/api/tables/Orders").json()["rows"]
    assert any(str(row["OrderID"]) == str(response.json()["order_id"]) for row in own_orders)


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
    assert reports.json()["orders"] >= 1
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
    monkeypatch.setenv("AI_CLOUD_API_KEY", "")
    monkeypatch.setenv("AI_CLOUD_MODEL", "gemini-2.5-flash")
    config = manager.get("/api/assistant-config")
    assert config.status_code == 200
    assert config.json()["cloud_enabled"] is False
    assert config.json()["cloud_model"] == "gemini-2.5-flash"
    response = manager.post(
        "/api/assistant",
        json={"provider": "cloud", "task": "sales_overview"},
    )
    assert response.status_code == 503
    assert "AI_CLOUD_API_KEY" in response.json()["detail"]


def test_cloud_client_defaults_to_google_gemini_endpoint(monkeypatch):
    monkeypatch.setenv("AI_CLOUD_API_KEY", "test-key")
    monkeypatch.setenv("AI_CLOUD_MODEL", "gemini-2.5-flash")
    monkeypatch.delenv("AI_CLOUD_BASE_URL", raising=False)

    client, model = main_module.build_ai_client("cloud")

    assert str(client.base_url) == "https://generativelanguage.googleapis.com/v1beta/openai/"
    assert model == "gemini-2.5-flash"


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
