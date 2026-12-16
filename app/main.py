from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from decimal import Decimal
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Iterator, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
STATIC_DIR = Path(__file__).resolve().parent / "static"
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("Set DATABASE_URL to a SQL Server connection string before starting the app.")
ENGINE: Engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SESSION_COOKIE = "qlbh_session"
SESSION_HOURS = 12

PRIMARY_KEYS: dict[str, tuple[str, ...]] = {
    "Employees": ("EmployeeID",),
    "Categories": ("CategoryID",),
    "Customers": ("CustomerID",),
    "Shippers": ("ShipperID",),
    "Suppliers": ("SupplierID",),
    "Orders": ("OrderID",),
    "Products": ("ProductID",),
    "Order Details": ("OrderID", "ProductID"),
    "CustomerCustomerDemo": (),
    "CustomerDemographics": (),
    "Region": (),
    "Territories": (),
    "EmployeeTerritories": (),
}
INTEGER_KEYS = {
    "Employees": "EmployeeID",
    "Categories": "CategoryID",
    "Shippers": "ShipperID",
    "Suppliers": "SupplierID",
    "Orders": "OrderID",
    "Products": "ProductID",
    "Region": "RegionID",
}
FOREIGN_KEYS = {
    ("Employees", "ReportsTo"): ("Employees", "EmployeeID"),
    ("Orders", "CustomerID"): ("Customers", "CustomerID"),
    ("Orders", "EmployeeID"): ("Employees", "EmployeeID"),
    ("Orders", "ShipVia"): ("Shippers", "ShipperID"),
    ("Products", "SupplierID"): ("Suppliers", "SupplierID"),
    ("Products", "CategoryID"): ("Categories", "CategoryID"),
    ("Order Details", "OrderID"): ("Orders", "OrderID"),
    ("Order Details", "ProductID"): ("Products", "ProductID"),
    ("Territories", "RegionID"): ("Region", "RegionID"),
    ("EmployeeTerritories", "EmployeeID"): ("Employees", "EmployeeID"),
    ("EmployeeTerritories", "TerritoryID"): ("Territories", "TerritoryID"),
    ("CustomerCustomerDemo", "CustomerID"): ("Customers", "CustomerID"),
    ("CustomerCustomerDemo", "CustomerTypeID"): (
        "CustomerDemographics",
        "CustomerTypeID",
    ),
}
REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "Employees": ("LastName", "FirstName"),
    "Categories": ("CategoryName",),
    "Customers": ("CustomerID", "CompanyName"),
    "Shippers": ("CompanyName",),
    "Suppliers": ("CompanyName",),
    "Orders": (),
    "Products": ("ProductName",),
    "Order Details": ("OrderID", "ProductID", "UnitPrice", "Quantity", "Discount"),
    "CustomerCustomerDemo": ("CustomerID", "CustomerTypeID"),
    "CustomerDemographics": ("CustomerTypeID",),
    "Region": ("RegionID", "RegionDescription"),
    "Territories": ("TerritoryID", "TerritoryDescription", "RegionID"),
    "EmployeeTerritories": ("EmployeeID", "TerritoryID"),
}
EMPLOYEE_TABLES = {"Customers", "Products", "Orders"}
TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "Employees": (
        "EmployeeID", "LastName", "FirstName", "Title", "TitleOfCourtesy",
        "BirthDate", "HireDate", "Address", "City", "Region", "PostalCode",
        "Country", "HomePhone", "Extension", "Photo", "Notes", "ReportsTo",
        "PhotoPath",
    ),
    "Categories": ("CategoryID", "CategoryName", "Description", "Picture"),
    "Customers": (
        "CustomerID", "CompanyName", "ContactName", "ContactTitle", "Address",
        "City", "Region", "PostalCode", "Country", "Phone", "Fax",
    ),
    "Shippers": ("ShipperID", "CompanyName", "Phone"),
    "Suppliers": (
        "SupplierID", "CompanyName", "ContactName", "ContactTitle", "Address",
        "City", "Region", "PostalCode", "Country", "Phone", "Fax", "HomePage",
    ),
    "Orders": (
        "OrderID", "CustomerID", "EmployeeID", "OrderDate", "RequiredDate",
        "ShippedDate", "ShipVia", "Freight", "ShipName", "ShipAddress",
        "ShipCity", "ShipRegion", "ShipPostalCode", "ShipCountry",
    ),
    "Products": (
        "ProductID", "ProductName", "SupplierID", "CategoryID", "QuantityPerUnit",
        "UnitPrice", "UnitsInStock", "UnitsOnOrder", "ReorderLevel", "Discontinued",
    ),
    "Order Details": ("OrderID", "ProductID", "UnitPrice", "Quantity", "Discount"),
    "CustomerCustomerDemo": ("CustomerID", "CustomerTypeID"),
    "CustomerDemographics": ("CustomerTypeID", "CustomerDesc"),
    "Region": ("RegionID", "RegionDescription"),
    "Territories": ("TerritoryID", "TerritoryDescription", "RegionID"),
    "EmployeeTerritories": ("EmployeeID", "TerritoryID"),
}
BINARY_COLUMNS = {"Photo", "Picture"}


class DBRow(dict[str, Any]):
    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


class DBResult:
    def __init__(self, result: Any):
        self._result = result
        self.rowcount = result.rowcount
        self.lastrowid = result.lastrowid

    @staticmethod
    def _row(row: Any) -> DBRow | None:
        return DBRow(row._mapping) if row is not None else None

    def fetchone(self) -> DBRow | None:
        return self._row(self._result.fetchone())

    def fetchall(self) -> list[DBRow]:
        return [DBRow(row._mapping) for row in self._result.fetchall()]


class DBConnection:
    def __init__(self, connection: Connection):
        self._connection = connection

    @property
    def sqlalchemy_connection(self) -> Connection:
        return self._connection

    @staticmethod
    def _statement(sql: str, values: Any) -> tuple[Any, dict[str, Any] | list[dict[str, Any]]]:
        names: list[str] = []
        def bind_parameter(_: re.Match[str]) -> str:
            name = f"p{len(names)}"
            names.append(name)
            return f":{name}"

        statement = re.sub(r"\?", bind_parameter, sql)
        if values is None:
            return text(statement), {}
        if isinstance(values, dict):
            return text(statement), values
        if values and isinstance(values[0], (list, tuple)):
            return text(statement), [
                {name: row[index] for index, name in enumerate(names)} for row in values
            ]
        return text(statement), {name: values[index] for index, name in enumerate(names)}

    def execute(self, sql: str, parameters: Any = ()) -> DBResult:
        statement, values = self._statement(sql, parameters)
        return DBResult(self._connection.execute(statement, values))


def top_clause(limit: int) -> str:
    return f"TOP ({limit}) " if ENGINE.dialect.name == "mssql" else ""


def limit_suffix(limit: int) -> str:
    return "" if ENGINE.dialect.name == "mssql" else f" LIMIT {limit}"


def text_cast(identifier: str) -> str:
    data_type = "NVARCHAR(MAX)" if ENGINE.dialect.name == "mssql" else "TEXT"
    return f"CAST({quote_identifier(identifier)} AS {data_type})"


def nullable_value(value: Any) -> Any:
    return None if value is None or value == "" else value


def generated_id(result: DBResult, key: str) -> int:
    if ENGINE.dialect.name == "mssql":
        row = result.fetchone()
        if row is None:
            raise RuntimeError(f"SQL Server did not return generated {key}.")
        return int(row[0])
    if result.lastrowid is None:
        raise RuntimeError(f"Database did not return generated {key}.")
    return int(result.lastrowid)


def returning_identity(sql: str, column: str) -> str:
    if ENGINE.dialect.name == "mssql":
        return sql.replace(
            " VALUES",
            f" OUTPUT INSERTED.{quote_identifier(column)} VALUES",
            1,
        )
    return sql


if ENGINE.dialect.name == "sqlite":
    @event.listens_for(ENGINE, "connect")
    def _enable_sqlite_foreign_keys(connection: Any, _: Any) -> None:
        connection.execute("PRAGMA foreign_keys = ON")

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    with database() as connection:
        validate_business_schema(connection.sqlalchemy_connection)
        create_app_tables(connection)
    yield


app = FastAPI(title="QLBH Việt Nam", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class SetupInput(LoginInput):
    full_name: str = Field(min_length=1, max_length=120)


class AccountInput(LoginInput):
    role: str = Field(pattern="^(employee|manager)$")
    employee_id: str | None = None
    full_name: str = Field(min_length=1, max_length=120)


class TableWrite(BaseModel):
    values: dict[str, Any]
    primary_key: dict[str, Any] | None = None


class OrderItemInput(BaseModel):
    product_id: str
    quantity: int = Field(gt=0, le=32767)


class OrderInput(BaseModel):
    customer_id: str
    items: list[OrderItemInput] = Field(min_length=1, max_length=50)


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=4000)


class AssistantInput(BaseModel):
    provider: Literal["local", "cloud"] = "local"
    message: str | None = Field(default=None, max_length=4000)
    task: Literal["sales_overview", "yearly_trend", "category_performance"] | None = None
    history: list[ChatMessage] = Field(default_factory=list, max_length=10)


def quote_identifier(value: str) -> str:
    return ENGINE.dialect.identifier_preparer.quote(value)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@contextmanager
def database() -> Iterator[DBConnection]:
    with ENGINE.connect() as raw_connection:
        transaction = raw_connection.begin()
        connection = DBConnection(raw_connection)
        try:
            yield connection
            transaction.commit()
        except Exception:
            transaction.rollback()
            raise


def validate_business_schema(connection: Connection) -> None:
    inspector = inspect(connection)
    existing_tables = set(inspector.get_table_names())
    missing_tables = sorted(set(TABLE_COLUMNS) - existing_tables)
    if missing_tables:
        raise RuntimeError(
            "SQL Server database is missing QLBH tables: "
            + ", ".join(missing_tables)
            + ". Import the QLBH schema before starting the app."
        )

    errors = []
    for table, expected_columns in TABLE_COLUMNS.items():
        existing_columns = {
            column["name"] for column in inspector.get_columns(table)
        }
        missing_columns = set(expected_columns) - existing_columns
        if missing_columns:
            errors.append(f"{table}: {', '.join(sorted(missing_columns))}")
        primary_key = tuple(inspector.get_pk_constraint(table).get("constrained_columns") or ())
        if PRIMARY_KEYS[table] and set(primary_key) != set(PRIMARY_KEYS[table]):
            errors.append(
                f"{table}: expected primary key ({', '.join(PRIMARY_KEYS[table])})"
            )
    if errors:
        raise RuntimeError(
            "QLBH database schema does not match the app: "
            + "; ".join(errors)
            + ". Check the imported SQL Server schema."
        )


def create_app_tables(connection: DBConnection) -> None:
    if ENGINE.dialect.name == "mssql":
        connection.execute(
            """IF OBJECT_ID(N'dbo.users', N'U') IS NULL
               CREATE TABLE dbo.users (
                   id INT IDENTITY(1,1) PRIMARY KEY,
                   username NVARCHAR(80) NOT NULL UNIQUE,
                   full_name NVARCHAR(120) NOT NULL,
                   role NVARCHAR(16) NOT NULL CHECK (role IN ('employee', 'manager')),
                   employee_id INT NULL,
                   password_hash NVARCHAR(200) NOT NULL,
                   created_at DATETIME2 NOT NULL,
                   FOREIGN KEY (employee_id) REFERENCES dbo.Employees(EmployeeID)
                       ON DELETE SET NULL
               )"""
        )
        connection.execute(
            """IF OBJECT_ID(N'dbo.sessions', N'U') IS NULL
               CREATE TABLE dbo.sessions (
                   token_hash VARCHAR(64) PRIMARY KEY,
                   user_id INT NOT NULL,
                   expires_at DATETIME2 NOT NULL,
                   FOREIGN KEY (user_id) REFERENCES dbo.users(id) ON DELETE CASCADE
               )"""
        )
        return

    connection.execute(
        """CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT COLLATE NOCASE NOT NULL UNIQUE,
            full_name VARCHAR(120) NOT NULL,
            role VARCHAR(16) NOT NULL CHECK (role IN ('employee', 'manager')),
            employee_id INTEGER,
            password_hash VARCHAR(200) NOT NULL,
            created_at DATETIME NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES Employees(EmployeeID) ON DELETE SET NULL
        )"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS sessions (
            token_hash VARCHAR(64) PRIMARY KEY,
            user_id INTEGER NOT NULL,
            expires_at DATETIME NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )"""
    )


def password_digest(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 260_000)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        salt_hex, digest_hex = encoded.split(":", 1)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt_hex), 260_000
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def row_to_dict(row: DBRow) -> dict[str, Any]:
    return {key: row[key] for key in row.keys()}


def user_payload(row: DBRow) -> dict[str, Any]:
    return {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
        "employee_id": row["employee_id"],
    }


def require_user(request: Request) -> dict[str, Any]:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập.")
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with database() as connection:
        row = connection.execute(
            """SELECT users.* FROM sessions
               JOIN users ON users.id = sessions.user_id
               WHERE sessions.token_hash = ? AND sessions.expires_at > ?""",
            (token_hash, utc_now().isoformat(sep=" ")),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hạn.")
    return user_payload(row)


def require_manager(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    if user["role"] != "manager":
        raise HTTPException(status_code=403, detail="Chức năng chỉ dành cho quản lý.")
    return user


def employee_table_access(table: str, user: dict[str, Any]) -> None:
    if user["role"] == "employee" and table not in EMPLOYEE_TABLES:
        raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập bảng này.")


def next_integer_id(connection: DBConnection, table: str, column: str) -> int:
    row = connection.execute(
        f"SELECT COALESCE(MAX({quote_identifier(column)}), 0) + 1 "
        f"FROM {quote_identifier(table)}"
    ).fetchone()
    return int(row[0])


def serialize_table(table: str, connection: DBConnection) -> dict[str, Any]:
    return {
        "name": table,
        "columns": list(TABLE_COLUMNS[table]),
        "primary_key": list(PRIMARY_KEYS[table]),
        "required": list(REQUIRED_FIELDS[table]),
        "count": connection.execute(
            f"SELECT COUNT(*) FROM {quote_identifier(table)}"
        ).fetchone()[0],
    }


@app.get("/")
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/setup-status")
def setup_status() -> dict[str, bool]:
    with database() as connection:
        exists = connection.execute(
            f"SELECT {top_clause(1)}1 FROM users"
            + ("" if ENGINE.dialect.name == "mssql" else " LIMIT 1")
        ).fetchone()
    return {"needs_manager_setup": exists is None}


@app.post("/api/setup")
def setup_manager(payload: SetupInput, response: Response) -> dict[str, Any]:
    if len(payload.password) < 10:
        raise HTTPException(status_code=422, detail="Mật khẩu cần tối thiểu 10 ký tự.")
    with database() as connection:
        exists = connection.execute(
            f"SELECT {top_clause(1)}1 FROM users"
            + ("" if ENGINE.dialect.name == "mssql" else " LIMIT 1")
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="Tài khoản quản lý đã được thiết lập.")
        sql = returning_identity(
            """INSERT INTO users (username, full_name, role, password_hash, created_at)
               VALUES (?, ?, 'manager', ?, ?)""",
            "id",
        )
        cursor = connection.execute(
            sql,
            (
                payload.username.strip(),
                payload.full_name.strip(),
                password_digest(payload.password),
                utc_now().isoformat(sep=" "),
            ),
        )
        user_id = generated_id(cursor, "user id")
        user = connection.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        token = secrets.token_urlsafe(32)
        connection.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (
                hashlib.sha256(token.encode()).hexdigest(),
                user["id"],
                (utc_now() + timedelta(hours=SESSION_HOURS)).isoformat(sep=" "),
            ),
        )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=os.getenv("COOKIE_SECURE", "0") == "1",
        samesite="lax",
        max_age=SESSION_HOURS * 3600,
    )
    return {"user": user_payload(user)}


@app.post("/api/login")
def login(payload: LoginInput, response: Response) -> dict[str, Any]:
    with database() as connection:
        user = connection.execute(
            "SELECT * FROM users WHERE username = ?",
            (payload.username.strip(),),
        ).fetchone()
        if not user or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Tên đăng nhập hoặc mật khẩu không đúng.")
        token = secrets.token_urlsafe(32)
        connection.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (
                hashlib.sha256(token.encode()).hexdigest(),
                user["id"],
                (utc_now() + timedelta(hours=SESSION_HOURS)).isoformat(sep=" "),
            ),
        )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=os.getenv("COOKIE_SECURE", "0") == "1",
        samesite="lax",
        max_age=SESSION_HOURS * 3600,
    )
    return {"user": user_payload(user)}


@app.post("/api/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with database() as connection:
            connection.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (hashlib.sha256(token.encode()).hexdigest(),),
            )
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="lax")
    return {"ok": True}


@app.get("/api/me")
def get_me(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return user


@app.get("/api/assistant-config")
def assistant_config(_: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {
        "default_provider": os.getenv("AI_DEFAULT_PROVIDER", "local"),
        "local_enabled": bool(os.getenv("AI_LOCAL_MODEL")),
        "local_model": os.getenv("AI_LOCAL_MODEL"),
        "cloud_enabled": bool(
            os.getenv("AI_CLOUD_API_KEY") and os.getenv("AI_CLOUD_MODEL")
        ),
        "cloud_model": os.getenv("AI_CLOUD_MODEL"),
    }


@app.get("/api/accounts")
def list_accounts(_: dict[str, Any] = Depends(require_manager)) -> list[dict[str, Any]]:
    with database() as connection:
        rows = connection.execute(
            """SELECT users.id, users.username, users.full_name, users.role,
                      users.employee_id, Employees.FirstName, Employees.LastName
               FROM users LEFT JOIN Employees
               ON users.employee_id = Employees.EmployeeID ORDER BY users.id"""
        ).fetchall()
    return [row_to_dict(row) for row in rows]


@app.post("/api/accounts", status_code=201)
def create_account(
    payload: AccountInput, _: dict[str, Any] = Depends(require_manager)
) -> dict[str, Any]:
    if len(payload.password) < 10:
        raise HTTPException(status_code=422, detail="Mật khẩu cần tối thiểu 10 ký tự.")
    with database() as connection:
        if payload.role == "employee":
            if not payload.employee_id:
                raise HTTPException(status_code=422, detail="Tài khoản nhân viên cần gắn với hồ sơ nhân viên.")
            if not connection.execute(
                "SELECT 1 FROM Employees WHERE EmployeeID = ?", (payload.employee_id,)
            ).fetchone():
                raise HTTPException(status_code=422, detail="Không tìm thấy mã nhân viên.")
        try:
            sql = returning_identity(
                """INSERT INTO users (username, full_name, role, employee_id, password_hash, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                "id",
            )
            cursor = connection.execute(
                sql,
                (
                    payload.username.strip(),
                    payload.full_name.strip(),
                    payload.role,
                    payload.employee_id or None,
                    password_digest(payload.password),
                    utc_now().isoformat(sep=" "),
                ),
            )
        except IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Tên đăng nhập đã tồn tại.") from exc
        row = connection.execute(
            "SELECT id, username, full_name, role, employee_id FROM users WHERE id = ?",
            (generated_id(cursor, "user id"),),
        ).fetchone()
    return row_to_dict(row)


@app.delete("/api/accounts/{account_id}")
def delete_account(
    account_id: int,
    current: dict[str, Any] = Depends(require_manager),
) -> dict[str, bool]:
    if account_id == current["id"]:
        raise HTTPException(status_code=400, detail="Không thể xóa tài khoản đang đăng nhập.")
    with database() as connection:
        cursor = connection.execute("DELETE FROM users WHERE id = ?", (account_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    return {"ok": True}


@app.get("/api/tables")
def list_tables(user: dict[str, Any] = Depends(require_user)) -> list[dict[str, Any]]:
    with database() as connection:
        names = TABLE_COLUMNS if user["role"] == "manager" else EMPLOYEE_TABLES
        return [serialize_table(name, connection) for name in TABLE_COLUMNS if name in names]


@app.get("/api/tables/{table}")
def list_table_rows(
    table: str,
    q: str = "",
    limit: int = 100,
    offset: int = 0,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    if table not in TABLE_COLUMNS:
        raise HTTPException(status_code=404, detail="Không tìm thấy bảng.")
    employee_table_access(table, user)
    columns = TABLE_COLUMNS[table]
    list_columns = tuple(column for column in columns if column not in BINARY_COLUMNS)
    query = (
        f"SELECT {', '.join(quote_identifier(column) for column in list_columns)} "
        f"FROM {quote_identifier(table)}"
    )
    clauses: list[str] = []
    parameters: list[Any] = []
    if q.strip():
        clauses.append("(" + " OR ".join(
            f"{text_cast(column)} LIKE ?" for column in list_columns
        ) + ")")
        parameters.extend([f"%{q.strip()}%"] * len(list_columns))
    if table == "Orders" and user["role"] == "employee":
        if not user["employee_id"]:
            raise HTTPException(status_code=403, detail="Tài khoản chưa gắn với hồ sơ nhân viên.")
        clauses.append(f"{quote_identifier('EmployeeID')} = ?")
        parameters.append(user["employee_id"])
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    with database() as connection:
        count_query = f"SELECT COUNT(*) FROM {quote_identifier(table)}"
        if clauses:
            count_query += " WHERE " + " AND ".join(clauses)
        count = connection.execute(count_query, parameters).fetchone()[0]
        ordering = (
            f"{quote_identifier('OrderDate')} DESC, "
            f"{quote_identifier('OrderID')} DESC"
            if table == "Orders"
            else ", ".join(
                quote_identifier(key)
                for key in (PRIMARY_KEYS[table] or columns)
            )
        )
        page_size = min(max(limit, 1), 200)
        if ENGINE.dialect.name == "mssql":
            page_query = (
                query + " ORDER BY " + ordering
                + " OFFSET ? ROWS FETCH NEXT ? ROWS ONLY"
            )
            page_parameters = [*parameters, max(offset, 0), page_size]
        else:
            page_query = query + " ORDER BY " + ordering + " LIMIT ? OFFSET ?"
            page_parameters = [*parameters, page_size, max(offset, 0)]
        rows = connection.execute(page_query, page_parameters).fetchall()
        table_info = serialize_table(table, connection)
        return {
            "table": table_info,
            "columns": list(list_columns),
            "rows": [row_to_dict(row) for row in rows],
            "total": count,
        }


@app.post("/api/tables/{table}", status_code=201)
def create_table_row(
    table: str,
    payload: TableWrite,
    _: dict[str, Any] = Depends(require_manager),
) -> dict[str, Any]:
    if table not in TABLE_COLUMNS:
        raise HTTPException(status_code=404, detail="Không tìm thấy bảng.")
    columns = TABLE_COLUMNS[table]
    values = {key: value for key, value in payload.values.items() if key in columns}
    for key in payload.values:
        if key not in columns:
            raise HTTPException(status_code=422, detail=f"Cột không hợp lệ: {key}")
    for key in REQUIRED_FIELDS[table]:
        if values.get(key) in (None, ""):
            raise HTTPException(status_code=422, detail=f"Trường {key} là bắt buộc.")
    identity_key = (
        INTEGER_KEYS.get(table)
        if ENGINE.dialect.name == "mssql"
        and table in {"Employees", "Categories", "Shippers", "Suppliers", "Orders", "Products"}
        else None
    )
    for key in PRIMARY_KEYS[table]:
        if key == identity_key:
            if values.get(key) not in (None, ""):
                raise HTTPException(
                    status_code=422,
                    detail=f"Mã {key} được SQL Server tự động tạo.",
                )
            values.pop(key, None)
        elif values.get(key) in (None, "") and table in INTEGER_KEYS and key == INTEGER_KEYS[table]:
            with database() as connection:
                values[key] = next_integer_id(connection, table, key)
        elif values.get(key) in (None, ""):
            raise HTTPException(status_code=422, detail=f"Thiếu khóa chính {key}.")
    if table == "Customers" and len(str(values["CustomerID"])) > 5:
        raise HTTPException(status_code=422, detail="Mã khách hàng tối đa 5 ký tự.")
    all_values = {
        column: nullable_value(values.get(column))
        for column in columns
        if column != identity_key
    }
    keys = list(all_values)
    sql = (
        f"INSERT INTO {quote_identifier(table)} "
        f"({', '.join(quote_identifier(key) for key in keys)}) "
        f"VALUES ({', '.join('?' for _ in keys)})"
    )
    sql = returning_identity(sql, identity_key) if identity_key else sql
    with database() as connection:
        try:
            result = connection.execute(sql, [all_values[key] for key in keys])
        except IntegrityError as exc:
            raise HTTPException(status_code=409, detail=f"Không thể lưu bản ghi: {exc}") from exc
        if identity_key:
            all_values[identity_key] = generated_id(result, identity_key)
    return all_values


@app.put("/api/tables/{table}")
def update_table_row(
    table: str,
    payload: TableWrite,
    _: dict[str, Any] = Depends(require_manager),
) -> dict[str, Any]:
    if table not in TABLE_COLUMNS:
        raise HTTPException(status_code=404, detail="Không tìm thấy bảng.")
    if not PRIMARY_KEYS[table]:
        raise HTTPException(
            status_code=409,
            detail="Bảng này không có khóa chính; không thể cập nhật an toàn.",
        )
    if not payload.primary_key:
        raise HTTPException(status_code=422, detail="Thiếu khóa chính của bản ghi.")
    columns = TABLE_COLUMNS[table]
    key_columns = PRIMARY_KEYS[table]
    if set(payload.primary_key) != set(key_columns):
        raise HTTPException(status_code=422, detail="Khóa chính không hợp lệ.")
    values = {key: value for key, value in payload.values.items() if key in columns and key not in key_columns}
    if any(key not in columns for key in payload.values):
        raise HTTPException(status_code=422, detail="Có cột không hợp lệ.")
    for key in REQUIRED_FIELDS[table]:
        if values.get(key) == "":
            raise HTTPException(status_code=422, detail=f"Trường {key} là bắt buộc.")
    if not values:
        raise HTTPException(status_code=422, detail="Không có trường nào để cập nhật.")
    assignments = ", ".join(f"{quote_identifier(key)} = ?" for key in values)
    where = " AND ".join(f"{quote_identifier(key)} = ?" for key in key_columns)
    with database() as connection:
        try:
            cursor = connection.execute(
                f"UPDATE {quote_identifier(table)} SET {assignments} WHERE {where}",
                [*(nullable_value(value) for value in values.values()),
                 *(payload.primary_key[key] for key in key_columns)],
            )
        except IntegrityError as exc:
            raise HTTPException(status_code=409, detail=f"Không thể cập nhật bản ghi: {exc}") from exc
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi.")
    return {"ok": True}


@app.delete("/api/tables/{table}")
def delete_table_row(
    table: str,
    payload: TableWrite,
    _: dict[str, Any] = Depends(require_manager),
) -> dict[str, bool]:
    if table not in TABLE_COLUMNS:
        raise HTTPException(status_code=404, detail="Không tìm thấy bảng.")
    keys = PRIMARY_KEYS[table]
    if not keys:
        raise HTTPException(
            status_code=409,
            detail="Bảng này không có khóa chính; không thể xóa an toàn.",
        )
    if not payload.primary_key or set(payload.primary_key) != set(keys):
        raise HTTPException(status_code=422, detail="Khóa chính không hợp lệ.")
    where = " AND ".join(f"{quote_identifier(key)} = ?" for key in keys)
    with database() as connection:
        try:
            cursor = connection.execute(
                f"DELETE FROM {quote_identifier(table)} WHERE {where}",
                [payload.primary_key[key] for key in keys],
            )
        except IntegrityError as exc:
            raise HTTPException(
                status_code=409,
                detail="Bản ghi đang được dữ liệu khác tham chiếu, không thể xóa.",
            ) from exc
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi.")
    return {"ok": True}


@app.post("/api/orders", status_code=201)
def create_order(
    payload: OrderInput, user: dict[str, Any] = Depends(require_user)
) -> dict[str, Any]:
    if user["role"] == "employee" and not user["employee_id"]:
        raise HTTPException(status_code=403, detail="Tài khoản chưa gắn với hồ sơ nhân viên.")
    product_ids = [item.product_id for item in payload.items]
    if len(set(product_ids)) != len(product_ids):
        raise HTTPException(status_code=422, detail="Mỗi sản phẩm chỉ được thêm một lần vào đơn.")
    with database() as connection:
        customer = connection.execute(
            f"SELECT * FROM Customers WHERE {quote_identifier('CustomerID')} = ?",
            (payload.customer_id,),
        ).fetchone()
        if not customer:
            raise HTTPException(status_code=422, detail="Không tìm thấy khách hàng.")
        employee_id = user["employee_id"]
        order_values = (
            payload.customer_id, employee_id, date.today().isoformat(),
            (date.today() + timedelta(days=7)).isoformat(), customer["CompanyName"],
            customer["Address"], customer["City"], customer["Region"],
            customer["PostalCode"], customer["Country"],
        )
        if ENGINE.dialect.name == "mssql":
            order_sql = returning_identity(
                """INSERT INTO Orders
                   (CustomerID, EmployeeID, OrderDate, RequiredDate, ShippedDate,
                    ShipVia, Freight, ShipName, ShipAddress, ShipCity, ShipRegion,
                    ShipPostalCode, ShipCountry)
                   VALUES (?, ?, ?, ?, NULL, NULL, '0', ?, ?, ?, ?, ?, ?)""",
                "OrderID",
            )
            result = connection.execute(order_sql, order_values)
            order_id = generated_id(result, "OrderID")
        else:
            order_id = next_integer_id(connection, "Orders", "OrderID")
            connection.execute(
                """INSERT INTO Orders
                   (OrderID, CustomerID, EmployeeID, OrderDate, RequiredDate, ShippedDate,
                    ShipVia, Freight, ShipName, ShipAddress, ShipCity, ShipRegion,
                    ShipPostalCode, ShipCountry)
                   VALUES (?, ?, ?, ?, ?, NULL, NULL, '0', ?, ?, ?, ?, ?, ?)""",
                (order_id, *order_values),
            )
        total = Decimal("0")
        for item in payload.items:
            product = connection.execute(
                f"SELECT * FROM Products WHERE {quote_identifier('ProductID')} = ? "
                f"AND {quote_identifier('Discontinued')} != ?",
                (item.product_id, 1),
            ).fetchone()
            if not product:
                raise HTTPException(status_code=422, detail=f"Sản phẩm {item.product_id} không tồn tại hoặc đã ngừng bán.")
            stock = int(product["UnitsInStock"] or 0)
            if stock < item.quantity:
                raise HTTPException(
                    status_code=422,
                    detail=f"Tồn kho {product['ProductName']} không đủ (còn {stock}).",
                )
            price = Decimal(str(product["UnitPrice"] or 0))
            total += price * item.quantity
            connection.execute(
                f"INSERT INTO {quote_identifier('Order Details')} "
                "(OrderID, ProductID, UnitPrice, Quantity, Discount) "
                "VALUES (?, ?, ?, ?, '0')",
                (order_id, item.product_id, str(price), str(item.quantity)),
            )
            connection.execute(
                f"UPDATE Products SET {quote_identifier('UnitsInStock')} = ? "
                f"WHERE {quote_identifier('ProductID')} = ?",
                (str(stock - item.quantity), item.product_id),
            )
    return {"order_id": order_id, "total": float(round(total, 2))}


def revenue_expression(alias: str = "details") -> str:
    return (
        f"(CAST({alias}.UnitPrice AS DECIMAL(18, 4)) * "
        f"CAST({alias}.Quantity AS DECIMAL(18, 4)) * "
        f"(1 - CAST({alias}.Discount AS DECIMAL(18, 4))))"
    )


def year_expression() -> str:
    if ENGINE.dialect.name == "mssql":
        return "YEAR(OrderDate)"
    return "strftime('%Y', OrderDate)"


def sales_summary(connection: DBConnection) -> dict[str, Any]:
    order_details = quote_identifier("Order Details")
    totals = connection.execute(
        f"""SELECT COUNT(DISTINCT Orders.OrderID) AS orders,
                   COALESCE(SUM({revenue_expression("details")}), 0) AS revenue
            FROM Orders LEFT JOIN {order_details} details
              ON Orders.OrderID = details.OrderID"""
    ).fetchone()
    return {
        "orders": totals["orders"],
        "revenue": round(float(totals["revenue"]), 2),
    }


@app.get("/api/dashboard")
def dashboard(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    with database() as connection:
        counts = {
            "customers": connection.execute('SELECT COUNT(*) FROM Customers').fetchone()[0],
            "products": connection.execute('SELECT COUNT(*) FROM Products').fetchone()[0],
        }
        orders_query = "SELECT COUNT(*) FROM Orders"
        orders_params: tuple[Any, ...] = ()
        if user["role"] == "employee":
            if not user["employee_id"]:
                raise HTTPException(status_code=403, detail="Tài khoản chưa gắn với hồ sơ nhân viên.")
            orders_query += f" WHERE {quote_identifier('EmployeeID')} = ?"
            orders_params = (user["employee_id"],)
        counts["orders"] = connection.execute(orders_query, orders_params).fetchone()[0]
        low_stock = connection.execute(
            f"""SELECT {top_clause(8)}ProductID, ProductName, UnitsInStock, ReorderLevel
               FROM Products
               WHERE CAST(UnitsInStock AS DECIMAL(18, 4)) <= CAST(ReorderLevel AS DECIMAL(18, 4))
                 AND Discontinued != 1
               ORDER BY CAST(UnitsInStock AS DECIMAL(18, 4)){limit_suffix(8)}"""
        ).fetchall()
        result: dict[str, Any] = {
            "counts": counts,
            "low_stock": [row_to_dict(row) for row in low_stock],
        }
        if user["role"] == "manager":
            result.update(sales_summary(connection))
        else:
            order_details = quote_identifier("Order Details")
            mine = connection.execute(
                f"""SELECT COALESCE(SUM({revenue_expression('details')}), 0)
                    FROM Orders JOIN {order_details} details ON Orders.OrderID = details.OrderID
                    WHERE Orders.EmployeeID = ?""",
                (user["employee_id"],),
            ).fetchone()[0]
            result["my_sales"] = round(float(mine), 2)
    return result


@app.get("/api/reports")
def reports(_: dict[str, Any] = Depends(require_manager)) -> dict[str, Any]:
    with database() as connection:
        totals = sales_summary(connection)
        order_details = quote_identifier("Order Details")
        revenue = revenue_expression("details")
        year = year_expression()
        yearly = connection.execute(
            f"""SELECT {year} AS year, COUNT(DISTINCT Orders.OrderID) AS orders,
                       COALESCE(SUM({revenue}), 0) AS revenue
                FROM Orders LEFT JOIN {order_details} details ON Orders.OrderID = details.OrderID
                GROUP BY {year} ORDER BY year"""
        ).fetchall()
        top_products = connection.execute(
            f"""SELECT {top_clause(10)}Products.ProductName, SUM({revenue}) AS revenue,
                       SUM(CAST(details.Quantity AS DECIMAL(18, 4))) AS quantity
                FROM {order_details} details
                JOIN Products ON Products.ProductID = details.ProductID
                GROUP BY Products.ProductID, Products.ProductName
                ORDER BY revenue DESC{limit_suffix(10)}"""
        ).fetchall()
        city_customers = connection.execute(
            f"""SELECT {top_clause(10)}City, COUNT(*) AS customers FROM Customers
               WHERE City IS NOT NULL GROUP BY City
               ORDER BY customers DESC{limit_suffix(10)}"""
        ).fetchall()
        return {
            **totals,
            "yearly": [row_to_dict(row) for row in yearly],
            "top_products": [row_to_dict(row) for row in top_products],
            "customers_by_city": [row_to_dict(row) for row in city_customers],
        }


def assistant_tool_definitions(role: str) -> list[dict[str, Any]]:
    tools = [
        {
            "type": "function",
            "function": {
                "name": "search_products",
                "description": "Tìm sản phẩm theo tên hoặc danh mục; trả về giá và tồn kho.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_customers",
                "description": "Tìm khách hàng theo tên công ty, người liên hệ hoặc thành phố.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                    "additionalProperties": False,
                },
            },
        },
    ]
    if role == "employee":
        tools.append({
            "type": "function",
            "function": {
                "name": "get_my_orders",
                "description": "Xem tối đa 10 đơn gần nhất của nhân viên đang đăng nhập.",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        })
    else:
        tools.append({
            "type": "function",
            "function": {
                "name": "get_sales_summary",
                "description": "Xem tổng doanh thu, số đơn, doanh thu theo năm và sản phẩm bán chạy.",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        })
    return tools


def execute_assistant_tool(
    name: str, arguments: dict[str, Any], user: dict[str, Any]
) -> dict[str, Any]:
    query = str(arguments.get("query", "")).strip()[:100]
    with database() as connection:
        if name == "search_products":
            pattern = f"%{query}%"
            rows = connection.execute(
                f"""SELECT {top_clause(10)}ProductID, ProductName, UnitPrice, UnitsInStock, Discontinued
                   FROM Products WHERE ProductName LIKE ?
                   ORDER BY ProductName{limit_suffix(10)}""",
                (pattern,),
            ).fetchall()
            return {"products": [row_to_dict(row) for row in rows]}
        if name == "search_customers":
            pattern = f"%{query}%"
            rows = connection.execute(
                f"""SELECT {top_clause(10)}CustomerID, CompanyName, ContactName, City, Phone
                   FROM Customers
                   WHERE CompanyName LIKE ?
                      OR ContactName LIKE ?
                      OR City LIKE ?
                   ORDER BY CompanyName{limit_suffix(10)}""",
                (pattern, pattern, pattern),
            ).fetchall()
            return {"customers": [row_to_dict(row) for row in rows]}
        if name == "get_my_orders" and user["role"] == "employee":
            if not user["employee_id"]:
                return {"error": "Tài khoản chưa gắn với hồ sơ nhân viên."}
            order_details = quote_identifier("Order Details")
            rows = connection.execute(
                f"""SELECT {top_clause(10)}Orders.OrderID, Orders.OrderDate, Customers.CompanyName,
                           COALESCE(SUM({revenue_expression("details")}), 0) AS total
                    FROM Orders LEFT JOIN Customers ON Customers.CustomerID = Orders.CustomerID
                    LEFT JOIN {order_details} details ON details.OrderID = Orders.OrderID
                    WHERE Orders.EmployeeID = ?
                    GROUP BY Orders.OrderID, Orders.OrderDate, Customers.CompanyName
                    ORDER BY Orders.OrderDate DESC{limit_suffix(10)}""",
                (user["employee_id"],),
            ).fetchall()
            return {"orders": [row_to_dict(row) for row in rows]}
        if name == "get_sales_summary" and user["role"] == "manager":
            totals = sales_summary(connection)
            order_details = quote_identifier("Order Details")
            revenue = revenue_expression("details")
            year = year_expression()
            yearly = connection.execute(
                f"""SELECT {year} AS year, COALESCE(SUM({revenue}), 0) AS revenue
                    FROM Orders LEFT JOIN {order_details} details
                      ON Orders.OrderID = details.OrderID
                    GROUP BY {year} ORDER BY year"""
            ).fetchall()
            products = connection.execute(
                f"""SELECT {top_clause(5)}Products.ProductName, SUM({revenue}) AS revenue
                    FROM {order_details} details
                    JOIN Products ON Products.ProductID = details.ProductID
                    GROUP BY Products.ProductID, Products.ProductName
                    ORDER BY revenue DESC{limit_suffix(5)}"""
            ).fetchall()
            return {
                **totals,
                "yearly": [row_to_dict(row) for row in yearly],
                "top_products": [row_to_dict(row) for row in products],
            }
    return {"error": "Công cụ không được phép."}


CLOUD_TASK_PROMPTS = {
    "sales_overview": "Tóm tắt tình hình bán hàng từ các số liệu tổng hợp.",
    "yearly_trend": "Phân tích xu hướng doanh thu theo năm từ số liệu tổng hợp.",
    "category_performance": "So sánh hiệu quả các danh mục sản phẩm theo số liệu tổng hợp.",
}


def cloud_aggregate(user: dict[str, Any]) -> dict[str, Any]:
    with database() as connection:
        order_details = quote_identifier("Order Details")
        revenue = revenue_expression("details")
        year = year_expression()
        if user["role"] == "manager":
            totals = sales_summary(connection)
            yearly = connection.execute(
                f"""SELECT {year} AS year, COUNT(DISTINCT Orders.OrderID) AS orders,
                           COALESCE(SUM({revenue}), 0) AS revenue
                    FROM Orders LEFT JOIN {order_details} details
                      ON Orders.OrderID = details.OrderID
                    GROUP BY {year} ORDER BY year"""
            ).fetchall()
            categories = connection.execute(
                f"""SELECT Categories.CategoryName,
                           COUNT(DISTINCT details.OrderID) AS orders,
                           COALESCE(SUM({revenue}), 0) AS revenue
                    FROM Categories
                    LEFT JOIN Products ON Products.CategoryID = Categories.CategoryID
                    LEFT JOIN {order_details} details ON details.ProductID = Products.ProductID
                    GROUP BY Categories.CategoryID, Categories.CategoryName
                    ORDER BY revenue DESC"""
            ).fetchall()
            return {
                **totals,
                "customers": connection.execute(
                    "SELECT COUNT(*) FROM Customers"
                ).fetchone()[0],
                "products": connection.execute(
                    "SELECT COUNT(*) FROM Products"
                ).fetchone()[0],
                "yearly": [row_to_dict(row) for row in yearly],
                "category_totals": [row_to_dict(row) for row in categories],
            }

        if not user["employee_id"]:
            raise HTTPException(
                status_code=403,
                detail="Tài khoản chưa gắn với hồ sơ nhân viên.",
            )
        totals = connection.execute(
            f"""SELECT COUNT(DISTINCT Orders.OrderID) AS orders,
                       COALESCE(SUM({revenue}), 0) AS revenue
                FROM Orders LEFT JOIN {order_details} details
                  ON Orders.OrderID = details.OrderID
                WHERE Orders.EmployeeID = ?""",
            (user["employee_id"],),
        ).fetchone()
        yearly = connection.execute(
            f"""SELECT {year} AS year, COUNT(DISTINCT Orders.OrderID) AS orders,
                       COALESCE(SUM({revenue}), 0) AS revenue
                FROM Orders LEFT JOIN {order_details} details
                  ON Orders.OrderID = details.OrderID
                WHERE Orders.EmployeeID = ?
                GROUP BY {year} ORDER BY year""",
            (user["employee_id"],),
        ).fetchall()
        return {
            "orders": totals["orders"],
            "revenue": round(float(totals["revenue"]), 2),
            "yearly": [row_to_dict(row) for row in yearly],
        }


def build_ai_client(provider: Literal["local", "cloud"]) -> tuple[Any, str]:
    from openai import OpenAI

    if provider == "local":
        model = os.getenv("AI_LOCAL_MODEL")
        if not model:
            raise HTTPException(
                status_code=503,
                detail="Chưa cấu hình AI_LOCAL_MODEL cho Ollama.",
            )
        return (
            OpenAI(
                api_key=os.getenv("AI_LOCAL_API_KEY", "ollama"),
                base_url=os.getenv("AI_LOCAL_BASE_URL", "http://127.0.0.1:11434/v1"),
            ),
            model,
        )

    api_key = os.getenv("AI_CLOUD_API_KEY")
    model = os.getenv("AI_CLOUD_MODEL")
    if not api_key or not model:
        raise HTTPException(
            status_code=503,
            detail="Gemini chưa được cấu hình: cần AI_CLOUD_API_KEY và AI_CLOUD_MODEL.",
        )
    return (
        OpenAI(
            api_key=api_key,
            base_url=os.getenv(
                "AI_CLOUD_BASE_URL",
                "https://generativelanguage.googleapis.com/v1beta/openai/",
            ),
        ),
        model,
    )


@app.post("/api/assistant")
def assistant(
    payload: AssistantInput, user: dict[str, Any] = Depends(require_user)
) -> dict[str, str]:
    try:
        if payload.provider == "cloud":
            if not payload.task:
                raise HTTPException(
                    status_code=422,
                    detail="Gemini chỉ hỗ trợ các mẫu phân tích tổng hợp có sẵn.",
                )
            client, model = build_ai_client("cloud")
            aggregate = cloud_aggregate(user)
            messages = [
                {
                    "role": "system",
                    "content": (
                        "Bạn là trợ lý phân tích QLBH. Chỉ phân tích dữ liệu tổng hợp "
                        "được đính kèm; không yêu cầu hoặc suy đoán danh tính cá nhân. "
                        "Trả lời tiếng Việt, nêu rõ khi số liệu không đủ. "
                        "Số liệu tổng hợp (JSON): "
                        + json.dumps(aggregate, ensure_ascii=False, default=str)
                    ),
                },
                {"role": "user", "content": CLOUD_TASK_PROMPTS[payload.task]},
            ]
            result = client.chat.completions.create(model=model, messages=messages)
            reply = result.choices[0].message.content
            return {"reply": reply or "Tôi chưa có câu trả lời cho yêu cầu này.", "provider": "cloud"}

        if not payload.message or not payload.message.strip():
            raise HTTPException(status_code=422, detail="Hãy nhập câu hỏi cho Local AI.")
        client, model = build_ai_client("local")
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    "Bạn là trợ lý bán hàng QLBH Việt Nam. Trả lời tiếng Việt, ngắn gọn, "
                    "dựa trên kết quả công cụ. Không bịa số liệu. Chỉ đọc dữ liệu; không "
                    "được tạo, sửa hay xóa dữ liệu. Nếu thiếu dữ liệu, hãy nói rõ."
                ),
            },
            *(item.model_dump() for item in payload.history),
            {"role": "user", "content": payload.message.strip()},
        ]
        tools = assistant_tool_definitions(user["role"])
        for _ in range(4):
            result = client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tools,
                tool_choice="auto",
            )
            message = result.choices[0].message
            if not message.tool_calls:
                return {
                    "reply": message.content or "Tôi chưa có câu trả lời cho yêu cầu này.",
                    "provider": "local",
                }
            messages.append(message.model_dump(exclude_none=True))
            for call in message.tool_calls:
                arguments = json.loads(call.function.arguments or "{}")
                output = execute_assistant_tool(call.function.name, arguments, user)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": json.dumps(output, ensure_ascii=False, default=str),
                    }
                )
        raise HTTPException(status_code=502, detail="Trợ lý vượt quá số bước xử lý cho phép.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Không gọi được {payload.provider} AI: {exc}",
        ) from exc
