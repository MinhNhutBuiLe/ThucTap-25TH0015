import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

TEST_DIRECTORY = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(TEST_DIRECTORY.name) / 'test.sqlite3'}"

import app.main as main_module  # noqa: E402

from app.main import ENGINE, FOREIGN_KEYS, PRIMARY_KEYS, TABLE_COLUMNS, app, quote_identifier  # noqa: E402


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
def client():
    create_test_schema()
    test_client = TestClient(app)
    test_client.__enter__()
    yield test_client
    test_client.__exit__(None, None, None)
    TEST_DIRECTORY.cleanup()


def test_demo_and_data_apis_work_without_login(client):
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="app-shell" class="app-shell"' in page.text
    assert 'id="auth-screen"' not in page.text
    assert client.get("/api/tables/Products").json()["total"] == 1
    assert client.get("/api/tables/Orders").json()["total"] == 1
    assert client.get("/api/reports").status_code == 200
    assert client.get("/api/assistant-config").status_code == 200

    with ENGINE.connect() as connection:
        tables = set(main_module.inspect(connection).get_table_names())
    assert "users" not in tables
    assert "sessions" not in tables


def test_login_and_account_routes_are_removed(client):
    assert client.post("/api/login", json={}).status_code == 404
    assert client.post("/api/setup", json={}).status_code == 404
    assert client.post("/api/logout").status_code == 404
    assert client.get("/api/me").status_code == 404
    assert client.get("/api/accounts").status_code == 404


def test_binary_image_columns_are_excluded_from_table_responses(client):
    with ENGINE.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE Employees SET Photo = ? WHERE EmployeeID = ?", (b"\xff\x00", "1")
        )
        connection.exec_driver_sql(
            "UPDATE Categories SET Picture = ? WHERE CategoryID = ?", (b"\x00\xff", "1")
        )

    employees = client.get("/api/tables/Employees?q=Test").json()
    categories = client.get("/api/tables/Categories").json()
    assert "Photo" not in employees["columns"]
    assert "Photo" not in employees["rows"][0]
    assert "Picture" not in categories["columns"]
    assert "Picture" not in categories["rows"][0]


def test_sqlserver_dialect_generates_sqlserver_queries(monkeypatch):
    from sqlalchemy.dialects import mssql

    monkeypatch.setattr(main_module, "ENGINE", SimpleNamespace(dialect=mssql.dialect()))
    assert main_module.quote_identifier("Order Details") == "[Order Details]"
    assert main_module.top_clause(10) == "TOP (10) "
    assert main_module.limit_suffix(10) == ""
    assert main_module.text_cast("Notes") == "CAST([Notes] AS NVARCHAR(MAX))"
    assert main_module.nullable_value(0) == 0
    assert "OUTPUT INSERTED.[CustomerID] VALUES" in main_module.returning_identity(
        "INSERT INTO [dbo].[Customers] ([CustomerID]) VALUES (?)", "CustomerID"
    )


def test_tables_without_primary_keys_are_not_updated_or_deleted(client):
    created = client.post(
        "/api/tables/Region",
        json={"values": {"RegionID": "1", "RegionDescription": "Vùng thử nghiệm"}},
    )
    assert created.status_code == 201
    update = client.put(
        "/api/tables/Region",
        json={"primary_key": {"RegionID": "1"}, "values": {"RegionDescription": "Đã sửa"}},
    )
    assert update.status_code == 409
    delete = client.request(
        "DELETE",
        "/api/tables/Region",
        json={"primary_key": {"RegionID": "1"}, "values": {}},
    )
    assert delete.status_code == 409


def test_all_business_tables_can_be_read_and_written_without_login(client):
    tables = client.get("/api/tables").json()
    assert {item["name"] for item in tables} == set(TABLE_COLUMNS)
    created = client.post(
        "/api/tables/Customers",
        json={"values": {"CustomerID": "TST01", "CompanyName": "Công ty thử nghiệm"}},
    )
    assert created.status_code == 201
    updated = client.put(
        "/api/tables/Customers",
        json={
            "primary_key": {"CustomerID": "TST01"},
            "values": {"CompanyName": "Công ty đã cập nhật"},
        },
    )
    assert updated.status_code == 200
    deleted = client.request(
        "DELETE",
        "/api/tables/Customers",
        json={"primary_key": {"CustomerID": "TST01"}, "values": {}},
    )
    assert deleted.status_code == 200


def test_new_orders_do_not_require_an_employee_login(client):
    response = client.post(
        "/api/orders",
        json={"customer_id": "VINET", "items": [{"product_id": "1", "quantity": 2}]},
    )
    assert response.status_code == 201, response.text
    assert response.json()["total"] == 36
    with ENGINE.connect() as connection:
        employee_id = connection.exec_driver_sql(
            "SELECT EmployeeID FROM Orders WHERE OrderID = ?",
            (response.json()["order_id"],),
        ).scalar_one()
    assert employee_id is None
    products = client.get("/api/tables/Products?q=Chai").json()["rows"]
    assert int(products[0]["UnitsInStock"]) == 37


def test_reports_include_all_orders_and_respect_relationships(client):
    response = client.request(
        "DELETE",
        "/api/tables/Customers",
        json={"primary_key": {"CustomerID": "VINET"}, "values": {}},
    )
    assert response.status_code == 409
    reports = client.get("/api/reports")
    assert reports.status_code == 200
    assert reports.json()["orders"] >= 1
    assert any(row["year"] == "1996" for row in reports.json()["yearly"])


def test_erp_dashboard_and_drilldown_apis_use_northwind_relationships(client):
    dashboard = client.get("/api/erp/dashboard")
    assert dashboard.status_code == 200, dashboard.text
    data = dashboard.json()
    assert data["active_customers"] == 1
    assert data["pending_orders"] >= 1
    assert data["categories"][0]["category"] == "Đồ uống"
    assert data["top_products"][0]["product"] == "Chai"
    assert any(row["year"] == "1996" and row["quarter"] == 3 for row in data["quarterly"])

    orders = client.get("/api/erp/orders")
    assert orders.status_code == 200
    assert orders.json()[0]["CompanyName"] == "Vins et alcools Chevalier"
    details = client.get("/api/erp/orders/10248")
    assert details.status_code == 200
    assert details.json()["items"][0]["ProductName"] == "Chai"
    assert float(details.json()["items"][0]["line_total"]) == 18

    customer = client.get("/api/erp/customers/VINET")
    assert customer.status_code == 200
    assert customer.json()["order_count"] >= 1
    assert customer.json()["lifetime_value"] >= 18
    assert client.get("/api/erp/territories").status_code == 200


def test_assistant_reports_missing_gemini_configuration(client, monkeypatch):
    monkeypatch.setenv("AI_CLOUD_API_KEY", "")
    monkeypatch.setenv("AI_CLOUD_MODEL", "gemini-2.5-flash")
    response = client.post(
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


def test_local_ai_does_not_fall_back_to_cloud(client, monkeypatch):
    monkeypatch.delenv("AI_LOCAL_MODEL", raising=False)
    monkeypatch.setenv("AI_CLOUD_API_KEY", "configured-cloud-key")
    monkeypatch.setenv("AI_CLOUD_MODEL", "configured-cloud-model")
    response = client.post(
        "/api/assistant",
        json={"provider": "local", "message": "Tra cứu sản phẩm Chai"},
    )
    assert response.status_code == 503
    assert "AI_LOCAL_MODEL" in response.json()["detail"]


def test_assistant_searches_products_by_northwind_category_and_orders_by_customer(client):
    products = main_module.execute_assistant_tool("search_products", {"query": "Đồ uống"})
    assert products["products"][0]["ProductName"] == "Chai"
    assert products["products"][0]["CategoryName"] == "Đồ uống"

    orders = main_module.execute_assistant_tool("search_orders", {"query": "Vins et alcools"})
    order = next(row for row in orders["orders"] if row["OrderID"] == "10248")
    assert order["total"] == 18


def test_local_assistant_prompt_matches_northwind_schema(client, monkeypatch):
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="Có một đơn hàng.", tool_calls=None)
                    )
                ]
            )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    monkeypatch.setattr("app.main.build_ai_client", lambda _: (fake_client, "test-model"))
    response = client.post(
        "/api/assistant",
        json={"provider": "local", "message": "Có đơn nào của Vins et alcools không?"},
    )

    assert response.status_code == 200
    system_prompt = captured["messages"][0]["content"]
    assert "Northwind" in system_prompt
    assert all(name in system_prompt for name in ("Customers", "Products", "Orders", "Order Details"))
    assert "USD" in system_prompt
    assert "dữ liệu mẫu" in system_prompt
    assert {tool["function"]["name"] for tool in captured["tools"]} == {
        "search_products",
        "search_customers",
        "search_orders",
        "get_sales_summary",
    }


def test_cloud_ai_receives_only_fixed_task_and_aggregate_data(client, monkeypatch):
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

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    monkeypatch.setenv("AI_CLOUD_API_KEY", "test-key")
    monkeypatch.setenv("AI_CLOUD_MODEL", "test-model")
    monkeypatch.setattr("app.main.build_ai_client", lambda _: (fake_client, "test-model"))
    response = client.post(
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
