import os
import re
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

TEST_DIRECTORY = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(TEST_DIRECTORY.name) / 'test.sqlite3'}"
os.environ["WEB_SESSION_SECRET"] = "test-session-secret-with-more-than-32-characters"

import web.app.main as main_module  # noqa: E402
import agent.assistant as assistant_module  # noqa: E402

from web.app.main import ENGINE, FOREIGN_KEYS, PRIMARY_KEYS, TABLE_COLUMNS, app, quote_identifier  # noqa: E402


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
            """CREATE TABLE AppRoles (
                RoleId INTEGER PRIMARY KEY,
                RoleCode TEXT UNIQUE NOT NULL
            )"""
        )
        connection.exec_driver_sql(
            """CREATE TABLE AppPermissions (
                PermissionCode TEXT PRIMARY KEY,
                Description TEXT NOT NULL
            )"""
        )
        connection.exec_driver_sql(
            """CREATE TABLE RolePermissions (
                RoleId INTEGER NOT NULL,
                PermissionCode TEXT NOT NULL
            )"""
        )
        connection.exec_driver_sql(
            """CREATE TABLE AppUsers (
                Username TEXT PRIMARY KEY,
                PasswordSalt BLOB NOT NULL,
                PasswordHash BLOB NOT NULL,
                RoleId INTEGER NOT NULL,
                IsActive INTEGER NOT NULL
            )"""
        )
        connection.exec_driver_sql(
            "INSERT INTO AppRoles (RoleId, RoleCode) VALUES (1, 'quanly'), (2, 'nhanvien')"
        )
        connection.exec_driver_sql(
            """INSERT INTO AppPermissions (PermissionCode, Description) VALUES
                ('data.read', 'Read'), ('data.write', 'Write'), ('orders.create', 'Create orders')"""
        )
        connection.exec_driver_sql(
            """INSERT INTO RolePermissions (RoleId, PermissionCode) VALUES
                (1, 'data.read'), (1, 'data.write'), (1, 'orders.create'),
                (2, 'data.read'), (2, 'orders.create')"""
        )
        for username, salt_hex, hash_hex, role_id in (
            (
                "quanly",
                "20AABDB07D644D26FA404C114E957702",
                "E166731E957BCDCDEF2E39998655F55C28BBF38C7F88E4E9560687FE00765328",
                1,
            ),
            (
                "nhanvien",
                "41F3D41941387F7DA840EEEA6702B69F",
                "9C0C9CA7AB754B7D9F1082E9C9EED42C1C21593F7A836C3C3CEB3BD03D3A075D",
                2,
            ),
        ):
            connection.exec_driver_sql(
                """INSERT INTO AppUsers
                   (Username, PasswordSalt, PasswordHash, RoleId, IsActive)
                   VALUES (?, ?, ?, ?, 1)""",
                (username, bytes.fromhex(salt_hex), bytes.fromhex(hash_hex), role_id),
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
    login_response = test_client.post(
        "/api/login",
        json={"username": "quanly", "password": "123456"},
    )
    assert login_response.status_code == 200
    yield test_client
    test_client.__exit__(None, None, None)
    TEST_DIRECTORY.cleanup()


def test_login_is_required_and_assistant_is_read_only_for_authenticated_users(
    client, monkeypatch
):
    page = client.get("/")
    assert page.status_code == 200
    assert 'id="app-shell" class="app-shell"' in page.text
    assert 'id="auth-screen"' in page.text
    assert 'id="assistant-launcher"' in page.text

    anonymous = TestClient(app)
    assert anonymous.get("/api/tables/Products").status_code == 401
    assert anonymous.get("/api/me").status_code == 401
    assert anonymous.get("/api/assistant-config").status_code == 401
    assert anonymous.post(
        "/api/assistant",
        json={"message": "Tìm sản phẩm Chai"},
    ).status_code == 401
    assert anonymous.post(
        "/api/login",
        json={"username": "quanly", "password": "invalid-password"},
    ).status_code == 401

    monkeypatch.setattr(
        main_module,
        "assistant",
        lambda payload: {"reply": "Có sản phẩm Chai.", "backend": "local"},
    )
    config = client.get("/api/assistant-config")
    assert config.status_code == 200
    assert config.json()["name"] == "Support"
    response = client.post(
        "/api/assistant",
        json={"message": "Tìm sản phẩm Chai"},
    )
    assert response.status_code == 200
    assert response.json() == {"reply": "Có sản phẩm Chai.", "backend": "local"}
    assert client.post(
        "/api/assistant",
        json={"provider": "cloud", "message": "Tìm sản phẩm Chai"},
    ).status_code == 422

    assert client.get("/api/tables/Products").json()["total"] == 1
    assert client.get("/api/tables/Orders").json()["total"] == 1
    assert client.get("/api/reports").status_code == 200

    with ENGINE.connect() as connection:
        tables = set(main_module.inspect(connection).get_table_names())
    assert "AppUsers" in tables


def test_manager_and_staff_permissions_are_enforced_by_api(client, monkeypatch):
    staff = TestClient(app)
    login_response = staff.post(
        "/api/login",
        json={"username": "nhanvien", "password": "123456"},
    )
    assert login_response.status_code == 200
    cookie = login_response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert login_response.json()["role"] == "nhanvien"
    assert staff.get("/api/me").json()["role"] == "nhanvien"
    assert staff.get("/api/tables/Products").status_code == 200
    monkeypatch.setattr(
        main_module,
        "assistant",
        lambda payload: {"reply": "Có sản phẩm Chai.", "backend": "local"},
    )
    assert staff.post(
        "/api/assistant",
        json={"message": "Tìm sản phẩm Chai"},
    ).status_code == 200

    write = {
        "values": {"CustomerID": "STAFF", "CompanyName": "Nhân viên không được tạo"},
    }
    assert staff.post("/api/tables/Customers", json=write).status_code == 403
    assert staff.post(
        "/api/orders",
        json={"customer_id": "VINET", "items": [{"product_id": "1", "quantity": 1}]},
    ).status_code == 201
    assert client.post("/api/tables/Customers", json=write).status_code == 201

    logout_response = staff.post("/api/logout")
    assert logout_response.status_code == 200
    assert staff.get("/api/me").status_code == 401


def test_support_routes_and_sensitive_data(monkeypatch):
    local_payload = assistant_module.AssistantInput(message="Tìm sản phẩm Chai")
    analysis_payload = assistant_module.AssistantInput(message="Phân tích doanh thu theo năm")
    sensitive_payload = assistant_module.AssistantInput(
        message="Cho tôi địa chỉ và điện thoại khách hàng"
    )

    monkeypatch.setenv("AI_CLOUD_ENABLED", "true")
    assert assistant_module.classify_request(local_payload.message) == "lookup"
    assert assistant_module.route_request(local_payload.message) == "local"
    assert assistant_module.route_request(analysis_payload.message) == "cloud"

    called = []
    monkeypatch.setattr(
        assistant_module,
        "call_cloud",
        lambda payload: called.append("cloud") or {"reply": "cloud", "backend": "cloud"},
    )
    monkeypatch.setattr(
        assistant_module,
        "call_local",
        lambda payload: called.append("local") or {"reply": "local", "backend": "local"},
    )

    assistant_module.assistant(local_payload)
    assistant_module.assistant(analysis_payload)
    assistant_module.assistant(sensitive_payload)
    assert called == ["local", "cloud", "local"]


def test_support_rejects_browser_provider_selection():
    with pytest.raises(Exception):
        assistant_module.AssistantInput(
            provider="cloud",
            message="Tìm sản phẩm Chai",
        )


def test_support_detects_input_language_and_corrects_chinese_mixed_into_vietnamese():
    completions = [
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Chào bạn!当然，我可以帮助您。", tool_calls=None))]
        ),
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Chào bạn! Tôi có thể hỗ trợ.", tool_calls=None))]
        ),
    ]
    requests = []

    def create(**kwargs):
        requests.append(kwargs)
        return completions.pop(0)

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    assert assistant_module.detect_language("Chào bạn, giúp tôi tìm sản phẩm.") == "Vietnamese"
    assert assistant_module.detect_language("Hello, can you help me?") == "English"
    assert assistant_module.detect_language("你好，请帮我查询产品。") == "Chinese"

    result = assistant_module.create_language_matched_completion(
        client,
        "test-model",
        [{"role": "system", "content": "Bạn là Support."}, {"role": "user", "content": "Chào bạn"}],
        user_message="Chào bạn",
    )
    assert result.choices[0].message.content == "Chào bạn! Tôi có thể hỗ trợ."
    assert len(requests) == 2
    assert "Vietnamese" in requests[1]["messages"][-2]["content"]

    completions.extend(
        [
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="当然，我可以帮助您。", tool_calls=None))]
            ),
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="当然，我可以帮助您。", tool_calls=None))]
            ),
        ]
    )
    with pytest.raises(assistant_module.HTTPException) as error:
        assistant_module.create_language_matched_completion(
            client,
            "test-model",
            [{"role": "system", "content": "Bạn là Support."}, {"role": "user", "content": "Chào bạn"}],
            user_message="Chào bạn",
        )
    assert error.value.status_code == 502


def test_account_permissions_and_active_status_are_checked_from_database():
    staff = TestClient(app)
    assert staff.post(
        "/api/login",
        json={"username": "nhanvien", "password": "123456"},
    ).status_code == 200

    with ENGINE.begin() as connection:
        connection.exec_driver_sql(
            "DELETE FROM RolePermissions WHERE RoleId = 2 AND PermissionCode = 'orders.create'"
        )
    assert staff.post(
        "/api/orders",
        json={"customer_id": "VINET", "items": [{"product_id": "1", "quantity": 1}]},
    ).status_code == 403

    with ENGINE.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE AppUsers SET IsActive = 0 WHERE Username = 'nhanvien'"
        )
    assert staff.get("/api/tables/Products").status_code == 401

    with ENGINE.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE AppUsers SET IsActive = 1 WHERE Username = 'nhanvien'"
        )
        connection.exec_driver_sql(
            """INSERT INTO RolePermissions (RoleId, PermissionCode)
               VALUES (2, 'orders.create')"""
        )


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
    from sqlalchemy.dialects.mssql.pyodbc import MSDialect_pyodbc
    from sqlalchemy.engine import make_url

    monkeypatch.setattr(main_module, "ENGINE", SimpleNamespace(dialect=mssql.dialect()))
    assert main_module.quote_identifier("Order Details") == "[Order Details]"
    assert main_module.top_clause(10) == "TOP (10) "
    assert main_module.limit_suffix(10) == ""
    assert main_module.text_cast("Notes") == "CAST([Notes] AS NVARCHAR(MAX))"
    assert main_module.nullable_value(0) == 0
    assert "OUTPUT INSERTED.[CustomerID] VALUES" in main_module.returning_identity(
        "INSERT INTO [dbo].[Customers] ([CustomerID]) VALUES (?)", "CustomerID"
    )
    windows_auth_url = make_url(
        "mssql+pyodbc://@localhost\\SQLEXPRESS/QLBH_ThucHanh"
        "?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes"
    )
    connect_args = MSDialect_pyodbc().create_connect_args(windows_auth_url)[0][0]
    assert "Server=localhost\\SQLEXPRESS" in connect_args
    assert "Trusted_Connection=Yes" in connect_args
    assert "UID=" not in connect_args
    assert "PWD=" not in connect_args


def test_seeded_demo_passwords_match_account_sql_hashes():
    seed_hashes = {
        "quanly": (
            "20AABDB07D644D26FA404C114E957702",
            "E166731E957BCDCDEF2E39998655F55C28BBF38C7F88E4E9560687FE00765328",
        ),
        "nhanvien": (
            "41F3D41941387F7DA840EEEA6702B69F",
            "9C0C9CA7AB754B7D9F1082E9C9EED42C1C21593F7A836C3C3CEB3BD03D3A075D",
        ),
    }
    for salt_hex, hash_hex in seed_hashes.values():
        assert main_module.password_digest("123456", bytes.fromhex(salt_hex)) == bytes.fromhex(
            hash_hex
        )
    sql = (Path(__file__).resolve().parents[1] / "database" / "Account.sql").read_text()
    for username, (salt_hex, hash_hex) in seed_hashes.items():
        seed_statement = re.search(
            rf"SELECT N'{username}',\s*(0x[0-9A-F]+),\s*(0x[0-9A-F]+),",
            sql,
        )
        assert seed_statement is not None
        assert seed_statement.group(1).lower() == f"0x{salt_hex.lower()}"
        assert seed_statement.group(2).lower() == f"0x{hash_hex.lower()}"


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


def test_manager_can_read_and_write_business_tables(client):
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


def test_staff_can_create_orders_without_an_employee_id(client):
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
    assert int(products[0]["UnitsInStock"]) == 36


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
