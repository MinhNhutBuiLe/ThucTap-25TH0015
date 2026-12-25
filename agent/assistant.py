"""Optional Northwind assistant service; deliberately not mounted by the website."""

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from web.app.main import (
    DBConnection, ENGINE, database, limit_suffix, quote_identifier,
    revenue_expression, row_to_dict, sales_summary, top_clause, year_expression,
)

load_dotenv(Path(__file__).resolve().parent / ".env", override=False)
logger = logging.getLogger(__name__)


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=4000)


class AssistantInput(BaseModel):
    model_config = {"extra": "forbid"}

    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=10)


def assistant_tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "search_products",
                "description": "Tìm sản phẩm theo tên sản phẩm hoặc tên danh mục; trả về giá USD và tồn kho.",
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
                "description": "Tìm khách hàng Northwind theo tên công ty, người liên hệ hoặc thành phố.",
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
                "name": "search_orders",
                "description": "Tìm tối đa 10 đơn Northwind theo mã đơn hoặc tên công ty khách hàng, kèm ngày và tổng tiền USD.",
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
                "name": "get_sales_summary",
                "description": "Xem tổng doanh thu Northwind bằng USD, số đơn, doanh thu theo năm và sản phẩm bán chạy.",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
    ]


def execute_assistant_tool(
    name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    query = str(arguments.get("query", "")).strip()[:100]
    with database() as connection:
        if name == "search_products":
            pattern = f"%{query}%"
            rows = connection.execute(
                f"""SELECT {top_clause(10)}Products.ProductID, Products.ProductName,
                           Categories.CategoryName, Products.UnitPrice, Products.UnitsInStock,
                           Products.UnitsOnOrder, Products.ReorderLevel, Products.Discontinued
                   FROM Products LEFT JOIN Categories
                     ON Products.CategoryID = Categories.CategoryID
                   WHERE Products.ProductName LIKE ? OR Categories.CategoryName LIKE ?
                   ORDER BY Products.ProductName{limit_suffix(10)}""",
                (pattern, pattern),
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
        if name == "search_orders":
            pattern = f"%{query}%"
            order_details = quote_identifier("Order Details")
            order_id_text = (
                "CAST(Orders.OrderID AS NVARCHAR(20))"
                if ENGINE.dialect.name == "mssql"
                else "CAST(Orders.OrderID AS TEXT)"
            )
            rows = connection.execute(
                f"""SELECT {top_clause(10)}Orders.OrderID, Orders.OrderDate,
                           Orders.RequiredDate, Orders.ShippedDate, Customers.CompanyName,
                           COALESCE(SUM({revenue_expression("details")}), 0) AS total
                    FROM Orders
                    LEFT JOIN Customers ON Customers.CustomerID = Orders.CustomerID
                    LEFT JOIN {order_details} details ON details.OrderID = Orders.OrderID
                    WHERE {order_id_text} LIKE ? OR Customers.CompanyName LIKE ?
                    GROUP BY Orders.OrderID, Orders.OrderDate, Orders.RequiredDate,
                             Orders.ShippedDate, Customers.CompanyName
                    ORDER BY Orders.OrderDate DESC{limit_suffix(10)}""",
                (pattern, pattern),
            ).fetchall()
            return {"orders": [row_to_dict(row) for row in rows]}
        if name == "get_sales_summary":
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

LOCAL_ASSISTANT_SYSTEM_PROMPT = (
    "Bạn là Support, trợ lý tra cứu cho bản demo Northwind. Hãy trả lời bằng chính "
    "ngôn ngữ của tin nhắn mới nhất của người dùng; không mặc định dùng tiếng Việt. "
    "Nếu tin nhắn dùng nhiều ngôn ngữ, hãy dùng ngôn ngữ chiếm ưu thế. Tin nhắn lịch "
    "sử chỉ là ngữ cảnh và không quyết định ngôn ngữ của câu trả lời hiện tại. "
    "Giữ nguyên tên riêng và thuật ngữ gốc trong dữ liệu. "
    "Database là bộ dữ liệu mẫu Northwind: Customers lưu khách hàng/công ty; "
    "Products lưu sản phẩm, CategoryID, SupplierID, UnitPrice (USD), UnitsInStock, "
    "UnitsOnOrder, ReorderLevel và Discontinued; Orders lưu mã đơn, khách hàng, "
    "ngày đặt/yêu cầu/giao hàng và phí vận chuyển; Order Details lưu sản phẩm, "
    "đơn giá, số lượng và chiết khấu của từng dòng đơn. Categories chứa tên danh mục. "
    "Đây là dữ liệu mẫu Northwind có nhiều đơn hàng lịch sử; không coi dữ liệu là "
    "hoạt động thời gian thực. Các đơn mới tạo từ demo không gắn EmployeeID. "
    "Với câu hỏi cần dữ liệu cụ thể, hãy gọi công cụ phù hợp trước khi trả lời; "
    "không suy đoán hoặc tự bịa dữ liệu, giá trị tiền tệ là USD. "
    "Chỉ đọc dữ liệu, không tạo, sửa hoặc xóa qua công cụ. Nếu không tìm thấy kết quả "
    "hoặc công cụ không cung cấp thông tin, hãy nói rõ giới hạn đó."
)

CHINESE_CHARACTERS = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
JAPANESE_CHARACTERS = re.compile(r"[\u3040-\u30ff]")
KOREAN_CHARACTERS = re.compile(r"[\uac00-\ud7af]")
CYRILLIC_CHARACTERS = re.compile(r"[\u0400-\u04ff]")
ARABIC_CHARACTERS = re.compile(r"[\u0600-\u06ff]")
DEVANAGARI_CHARACTERS = re.compile(r"[\u0900-\u097f]")
VIETNAMESE_WORDS = {
    "chào", "xin", "mình", "tôi", "bạn", "giúp", "cảm", "ơn", "là",
    "của", "và", "cho", "hỏi", "sản", "phẩm", "doanh", "thu", "khách",
    "hàng", "đơn", "này", "vui", "lòng", "thế", "nào",
}
ENGLISH_WORDS = {
    "a", "about", "and", "can", "could", "do", "for", "hello", "help",
    "how", "i", "is", "me", "my", "of", "please", "sales", "show", "the",
    "tell", "thank", "what", "when", "where", "which", "who", "would", "you",
}


def detect_language(message: str) -> str | None:
    text = message.lower()
    words = set(re.findall(r"\w+", text, flags=re.UNICODE))
    vietnamese_score = len(words & VIETNAMESE_WORDS)
    english_score = len(words & ENGLISH_WORDS)
    if vietnamese_score > english_score:
        return "Vietnamese"
    if JAPANESE_CHARACTERS.search(text):
        return "Japanese"
    if KOREAN_CHARACTERS.search(text):
        return "Korean"
    if CHINESE_CHARACTERS.search(text):
        return "Chinese"
    if CYRILLIC_CHARACTERS.search(text) or ARABIC_CHARACTERS.search(text) or DEVANAGARI_CHARACTERS.search(text):
        return None
    if english_score > vietnamese_score:
        return "English"
    if vietnamese_score:
        return "Vietnamese"
    return None


def create_language_matched_completion(
    client: Any,
    model: str,
    messages: list[dict[str, Any]],
    user_message: str,
    **kwargs: Any,
) -> Any:
    language = detect_language(user_message)
    expected_language = language or "the dominant language of the latest user message"
    request_messages = [message.copy() for message in messages]
    request_messages.insert(
        -1,
        {
            "role": "system",
            "content": (
                f"LANGUAGE RULE: Detect the language of the latest user message and "
                f"reply entirely in that same language ({expected_language}). "
                "Do not let previous conversation turns or this instruction's language "
                "change that choice."
            ),
        },
    )
    result = client.chat.completions.create(
        model=model, messages=request_messages, **kwargs
    )
    response = result.choices[0].message
    if (
        response.tool_calls
        or language in {"Chinese", "Japanese"}
        or len(CHINESE_CHARACTERS.findall(response.content or "")) < 3
    ):
        return result

    retry_messages = [message.copy() for message in request_messages]
    retry_messages[-2]["content"] += (
        f"\nThe user wrote in {expected_language}. Rewrite the entire answer in "
        "that language. Do not answer in Chinese unless the user wrote in Chinese."
    )
    result = client.chat.completions.create(
        model=model, messages=retry_messages, **kwargs
    )
    response = result.choices[0].message
    if len(CHINESE_CHARACTERS.findall(response.content or "")) >= 3:
        raise HTTPException(
            status_code=502,
            detail="Support không tạo được câu trả lời đúng ngôn ngữ đầu vào; vui lòng thử lại.",
        )
    return result


def cloud_aggregate() -> dict[str, Any]:
    with database() as connection:
        order_details = quote_identifier("Order Details")
        revenue = revenue_expression("details")
        year = year_expression()
        totals = sales_summary(connection)
        yearly = connection.execute(
            f"""SELECT {year} AS year, COUNT(DISTINCT Orders.OrderID) AS orders,
                       COALESCE(SUM({revenue}), 0) AS revenue
                FROM Orders LEFT JOIN {order_details} details
                  ON Orders.OrderID = details.OrderID
                GROUP BY {year} ORDER BY year""",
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
            "customers": connection.execute("SELECT COUNT(*) FROM Customers").fetchone()[0],
            "products": connection.execute("SELECT COUNT(*) FROM Products").fetchone()[0],
            "yearly": [row_to_dict(row) for row in yearly],
            "category_totals": [row_to_dict(row) for row in categories],
        }


def build_ai_client(provider: Literal["local", "cloud"]) -> tuple[Any, str]:
    from openai import OpenAI

    timeout = float(os.getenv("AI_PROVIDER_TIMEOUT_SECONDS", "30"))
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
                timeout=timeout,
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
            timeout=timeout,
        ),
        model,
    )


def cloud_enabled() -> bool:
    return os.getenv("AI_CLOUD_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}


def classify_request(message: str) -> Literal["lookup", "analysis", "general"]:
    text = message.lower()
    lookup_terms = (
        "sản phẩm", "san pham", "tồn kho", "ton kho", "khách hàng", "khach hang",
        "customer", "đơn hàng", "don hang", "order", "địa chỉ", "dia chi",
        "điện thoại", "dien thoai",
    )
    analysis_terms = (
        "doanh thu", "xu hướng", "xu huong", "trending", "bán hàng", "ban hang",
        "danh mục", "danh muc", "category", "năm", "theo năm", "tổng quan",
        "so sánh", "so sanh", "hiệu quả",
    )
    if any(term in text for term in lookup_terms):
        return "lookup"
    if any(term in text for term in analysis_terms):
        return "analysis"
    return "general"


def route_request(message: str) -> Literal["local", "cloud"]:
    if classify_request(message) == "analysis" and cloud_enabled():
        return "cloud"
    return "local"


def call_local(payload: AssistantInput) -> dict[str, str]:
    try:
        client, model = build_ai_client("local")
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": LOCAL_ASSISTANT_SYSTEM_PROMPT,
            },
            *(item.model_dump() for item in payload.history),
            {"role": "user", "content": payload.message.strip()},
        ]
        tools = assistant_tool_definitions()
        for _ in range(4):
            result = create_language_matched_completion(
                client=client,
                model=model,
                messages=messages,
                user_message=payload.message,
                tools=tools,
                tool_choice="auto",
            )
            message = result.choices[0].message
            if not message.tool_calls:
                return {
                    "reply": message.content or "Tôi chưa có câu trả lời cho yêu cầu này.",
                    "backend": "local",
                }
            messages.append(message.model_dump(exclude_none=True))
            for call in message.tool_calls:
                if call.function.name not in {
                    "search_products", "search_customers", "search_orders", "get_sales_summary"
                }:
                    output = {"error": "Công cụ không được phép."}
                else:
                    try:
                        arguments = json.loads(call.function.arguments or "{}")
                        if not isinstance(arguments, dict):
                            arguments = {}
                    except json.JSONDecodeError:
                        arguments = {}
                    output = execute_assistant_tool(call.function.name, arguments)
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
        logger.exception("Support local provider request failed")
        raise HTTPException(
            status_code=502,
            detail="Không gọi được Local AI; hãy kiểm tra Ollama, model và log máy chủ.",
        ) from exc


def call_cloud(payload: AssistantInput) -> dict[str, str]:
    client, model = build_ai_client("cloud")
    aggregate = cloud_aggregate()
    messages = [
        {
            "role": "system",
            "content": (
                "Bạn là Support, trợ lý phân tích dữ liệu mẫu Northwind. Hãy trả lời "
                "bằng chính ngôn ngữ của câu hỏi mới nhất, không mặc định tiếng Việt. "
                "Chỉ phân tích số liệu "
                "tổng hợp đính kèm; không yêu cầu tên, địa chỉ, điện thoại, từng đơn "
                "hàng hoặc lịch sử chat. Nêu rõ khi số liệu không "
                "đủ và không giả định dữ liệu là hoạt động thời gian thực. "
                "Số liệu tổng hợp (JSON): "
                + json.dumps(aggregate, ensure_ascii=False, default=str)
            ),
        },
        {"role": "user", "content": payload.message.strip()},
    ]
    result = create_language_matched_completion(
        client, model, messages, user_message=payload.message
    )
    reply = result.choices[0].message.content
    return {
        "reply": reply or "Tôi chưa có câu trả lời cho yêu cầu này.",
        "backend": "cloud",
    }


def assistant(payload: AssistantInput) -> dict[str, str]:
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="Hãy nhập câu hỏi cho Support.")

    sensitive_terms = (
        "địa chỉ", "dia chi", "điện thoại", "dien thoai", "email",
        "passport", "căn cước", "can cuoc", "số thẻ", "so the",
    )
    if any(term in message.lower() for term in sensitive_terms):
        return call_local(payload)

    if route_request(message) == "cloud":
        try:
            return call_cloud(payload)
        except HTTPException:
            logger.warning("Support Cloud route failed; falling back to Local")
        except Exception:
            logger.exception("Support Cloud route failed; falling back to Local")
        return call_local(payload)

    return call_local(payload)
