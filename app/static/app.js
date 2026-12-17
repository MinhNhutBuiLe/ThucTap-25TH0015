const tableNames = {
  Employees: "Nhân viên", Categories: "Danh mục", Customers: "Khách hàng",
  Shippers: "Đơn vị vận chuyển", Suppliers: "Nhà cung cấp", Orders: "Đơn hàng",
  Products: "Sản phẩm", "Order Details": "Chi tiết đơn hàng",
  CustomerCustomerDemo: "Phân loại khách hàng", CustomerDemographics: "Loại khách hàng",
  Region: "Vùng", Territories: "Khu vực", EmployeeTerritories: "Khu vực nhân viên",
};
const columnNames = {
  EmployeeID: "Mã NV", LastName: "Họ", FirstName: "Tên", Title: "Chức danh",
  CustomerID: "Mã KH", CompanyName: "Tên công ty", ContactName: "Người liên hệ",
  ContactTitle: "Chức vụ liên hệ", Address: "Địa chỉ", City: "Thành phố", Region: "Vùng",
  PostalCode: "Mã bưu chính", Country: "Quốc gia", Phone: "Điện thoại", Fax: "Fax",
  ProductID: "Mã SP", ProductName: "Tên sản phẩm", UnitPrice: "Đơn giá",
  UnitsInStock: "Tồn kho", UnitsOnOrder: "Đang đặt", ReorderLevel: "Mức đặt lại",
  Discontinued: "Ngừng bán", OrderID: "Mã đơn", OrderDate: "Ngày đặt",
  RequiredDate: "Ngày cần giao", ShippedDate: "Ngày giao", CustomerID: "Mã KH",
  SupplierID: "Mã NCC", CategoryID: "Mã danh mục", Quantity: "Số lượng",
  Discount: "Chiết khấu", Freight: "Phí vận chuyển", ShipVia: "Mã vận chuyển",
  ShipperID: "Mã vận chuyển", RegionID: "Mã vùng", RegionDescription: "Tên vùng",
  TerritoryID: "Mã khu vực", TerritoryDescription: "Tên khu vực",
  Description: "Mô tả", CategoryName: "Tên danh mục", QuantityPerUnit: "Quy cách",
  ReportsTo: "Quản lý trực tiếp", HomePhone: "Điện thoại nhà", HireDate: "Ngày vào làm",
  BirthDate: "Ngày sinh", TitleOfCourtesy: "Danh xưng", Extension: "Số máy lẻ",
  Notes: "Ghi chú", PhotoPath: "Đường dẫn ảnh", HomePage: "Trang web",
  CustomerTypeID: "Mã loại KH", CustomerDesc: "Mô tả loại KH",
  ShipName: "Người nhận", ShipAddress: "Địa chỉ giao", ShipCity: "Thành phố giao",
  ShipRegion: "Vùng giao", ShipPostalCode: "Mã bưu chính giao", ShipCountry: "Quốc gia giao",
};
const pageTitles = {
  dashboard: "Tổng quan DB", data: "Bảng & quan hệ", sql: "Học SQL",
  orders: "Đơn hàng", customers: "Khách hàng", products: "Sản phẩm",
  reports: "Phân tích dữ liệu", assistant: "Trợ lý AI",
};
const currency = new Intl.NumberFormat("vi-VN", { style: "currency", currency: "USD", maximumFractionDigits: 2 });
let tableMetadata = [];
let selectedTable = null;
let editingRecord = null;
let chatHistory = [];

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const labelFor = (value) => columnNames[value] || value;

async function api(path, options = {}) {
  const headers = { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers };
  const response = await fetch(path, { ...options, headers });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || `Lỗi ${response.status}`);
  return body;
}

async function enterDemo() {
  const config = await api("/api/assistant-config");
  $("#today").textContent = new Intl.DateTimeFormat("vi-VN", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  }).format(new Date());
  if (config.default_provider === "cloud" && config.cloud_enabled) {
    $("#ai-provider").value = "cloud";
  }
  updateAiMode();
  await loadDashboard();
  await loadTableView("customers");
  await loadTableView("products");
  await loadOrders();
  await loadReports();
  await showView("dashboard");
}

async function showView(name) {
  $$(".view").forEach((view) => view.classList.toggle("active", view.id === `view-${name}`));
  $$(".nav-item").forEach((item) => item.classList.toggle("active", item.dataset.view === name));
  $("#page-title").textContent = pageTitles[name] || "Northwind";
  if (name === "data") await loadDataTable();
  if (name === "sql") $("#copy-message").textContent = "";
  if (name === "reports") await loadReports();
  if (name === "orders") await prepareOrderForm();
}

async function loadDashboard() {
  tableMetadata = await api("/api/tables");
  populateTables();
  const tableCount = tableMetadata.length;
  const recordCount = tableMetadata.reduce((sum, table) => sum + Number(table.count || 0), 0);
  const foreignKeyCount = tableMetadata.reduce((sum, table) => sum + table.foreign_keys.length, 0);
  const primaryKeyCount = tableMetadata.filter((table) => table.primary_key.length).length;
  const cards = [
    ["Bảng dữ liệu", tableCount, "▦", "violet", "Các thực thể và quan hệ mẫu"],
    ["Bản ghi", recordCount.toLocaleString("vi-VN"), "▤", "blue", "Tổng số dòng trong các bảng"],
    ["Khóa ngoại", foreignKeyCount, "↔", "orange", "Liên kết giữa các bảng"],
    ["Bảng có khóa chính", primaryKeyCount, "🔑", "green", "Dùng để định danh bản ghi"],
  ];
  $("#dashboard-stats").innerHTML = cards.map(([label, value, icon, color, caption]) =>
    `<article class="stat-card"><div class="stat-card-top"><span>${escapeHtml(label)}</span><span class="stat-icon ${color}">${icon}</span></div><p class="stat-number">${escapeHtml(value)}</p><p class="stat-caption">${escapeHtml(caption)}</p></article>`,
  ).join("");
  const relationships = tableMetadata.flatMap((table) =>
    table.foreign_keys.map((key) => ({ table: table.name, ...key })),
  );
  $("#schema-relationships").innerHTML = relationships.length
    ? relationships.map((key) =>
      `<div class="relationship-item"><code>${escapeHtml(key.table)}.${escapeHtml(key.column)}</code><span>→</span><code>${escapeHtml(key.references_table)}.${escapeHtml(key.references_column)}</code></div>`,
    ).join("")
    : `<div class="empty-state">Không tìm thấy quan hệ khóa ngoại.</div>`;
}

function visibleColumns(columns) {
  return columns.filter((column) => !["Photo", "Picture"].includes(column));
}

function renderTable(container, data, options = {}) {
  const columns = visibleColumns(data.columns || []);
  const rows = data.rows || [];
  const canEdit = options.editable && data.table?.primary_key?.length > 0;
  const actions = canEdit ? "<th>Thao tác</th>" : "";
  const header = columns.map((col) => `<th>${escapeHtml(labelFor(col))}</th>`).join("");
  const body = rows.map((row) => {
    const cells = columns.map((column) => `<td title="${escapeHtml(row[column])}">${escapeHtml(row[column] ?? "—")}</td>`).join("");
    const key = escapeHtml(JSON.stringify(row));
    const actionsHtml = canEdit
      ? `<td><button class="table-action" data-action="edit" data-row="${key}">Sửa</button><button class="table-action danger" data-action="delete" data-row="${key}">Xóa</button></td>`
      : "";
    return `<tr>${cells}${actionsHtml}</tr>`;
  }).join("");
  const search = `<div class="table-toolbar"><input class="search-box" type="search" placeholder="Tìm kiếm..." data-table-search="${escapeHtml(options.table || "")}" value="${escapeHtml(options.query || "")}"><span class="muted">${data.total ?? rows.length} bản ghi</span></div>`;
  const empty = rows.length ? "" : `<div class="empty-state">Chưa có dữ liệu phù hợp.</div>`;
  container.innerHTML = `<article class="panel table-panel">${search}${rows.length ? `<div class="table-wrap"><table><thead><tr>${header}${actions}</tr></thead><tbody>${body}</tbody></table></div>` : empty}<div class="table-footer"><span>Hiển thị ${rows.length} / ${data.total ?? rows.length}</span></div></article>`;
  const input = $("[data-table-search]", container);
  let debounce;
  input.addEventListener("input", () => {
    clearTimeout(debounce);
    debounce = setTimeout(() => options.onSearch?.(input.value), 250);
  });
  if (options.editable) {
    container.querySelectorAll("[data-action]").forEach((button) => {
      button.addEventListener("click", async () => {
        const row = JSON.parse(button.dataset.row);
        if (button.dataset.action === "edit") openRecordDialog(options.table, row);
        else await deleteRecord(options.table, row);
      });
    });
  }
}

async function loadTableView(table, query = "") {
  const container = $(`#${table.toLowerCase()}-table`);
  try {
    const data = await api(`/api/tables/${encodeURIComponent(table)}?limit=100&q=${encodeURIComponent(query)}`);
    renderTable(container, data, { table, query, onSearch: (q) => loadTableView(table, q) });
  } catch (error) {
    container.innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
  }
}

async function loadOrders(query = "") {
  const data = await api(`/api/tables/Orders?limit=100&q=${encodeURIComponent(query)}`);
  renderTable($("#orders-table"), data, { table: "Orders", query, onSearch: (q) => loadOrders(q) });
}

async function prepareOrderForm() {
  const [customers, products] = await Promise.all([
    api("/api/tables/Customers?limit=200"),
    api("/api/tables/Products?limit=200"),
  ]);
  $("#order-customer").innerHTML = `<option value="">Chọn khách hàng</option>` + customers.rows.map((row) =>
    `<option value="${escapeHtml(row.CustomerID)}">${escapeHtml(row.CompanyName)} (${escapeHtml(row.CustomerID)})</option>`,
  ).join("");
  const available = products.rows.filter((row) => Number(row.Discontinued) !== 1 && Number(row.UnitsInStock || 0) > 0);
  $("#order-items").innerHTML = "";
  addOrderItem(available);
  $("#order-form").dataset.products = JSON.stringify(available);
}

function addOrderItem(products) {
  const row = document.createElement("div");
  row.className = "order-item-row";
  row.innerHTML = `<label>Sản phẩm<select name="product_id" required><option value="">Chọn sản phẩm</option>${products.map((item) =>
    `<option value="${escapeHtml(item.ProductID)}">${escapeHtml(item.ProductName)} — ${currency.format(Number(item.UnitPrice || 0))} (còn ${escapeHtml(item.UnitsInStock)})</option>`,
  ).join("")}</select></label><label>Số lượng<input name="quantity" type="number" min="1" value="1" required></label><button class="remove-item" type="button" aria-label="Xóa sản phẩm">×</button>`;
  $(".remove-item", row).addEventListener("click", () => {
    if ($$(".order-item-row", $("#order-items")).length > 1) row.remove();
  });
  $("#order-items").append(row);
}

function populateTables() {
  const previous = $("#data-table-select").value || selectedTable;
  $("#data-table-select").innerHTML = tableMetadata.map((table) =>
    `<option value="${escapeHtml(table.name)}">${escapeHtml(tableNames[table.name] || table.name)} (${table.count})</option>`,
  ).join("");
  selectedTable = tableMetadata.some((table) => table.name === previous)
    ? previous
    : tableMetadata[0]?.name;
  $("#data-table-select").value = selectedTable || "";
  renderTableSchema();
}

function renderTableSchema() {
  const metadata = tableMetadata.find((table) => table.name === selectedTable);
  if (!metadata) return;
  const primaryKey = metadata.primary_key.length
    ? metadata.primary_key.map((column) => `<code>${escapeHtml(column)}</code>`).join(", ")
    : "Không khai báo";
  const foreignKeys = metadata.foreign_keys.length
    ? metadata.foreign_keys.map((key) =>
      `<span class="schema-key"><code>${escapeHtml(key.column)}</code> → <code>${escapeHtml(key.references_table)}.${escapeHtml(key.references_column)}</code></span>`,
    ).join("")
    : "Không có khóa ngoại";
  $("#table-schema").innerHTML = `
    <div><b>Khóa chính (PK)</b><span>${primaryKey}</span></div>
    <div><b>Khóa ngoại (FK)</b><span>${foreignKeys}</span></div>
    <div><b>Các cột</b><span class="schema-columns">${metadata.columns.map((column) => `<code>${escapeHtml(column)}</code>`).join("")}</span></div>`;
}

async function loadDataTable(query = "") {
  selectedTable = $("#data-table-select").value || selectedTable;
  if (!selectedTable) return;
  renderTableSchema();
  const data = await api(`/api/tables/${encodeURIComponent(selectedTable)}?limit=100&q=${encodeURIComponent(query)}`);
  renderTable($("#data-table"), data, {
    editable: true, table: selectedTable, query,
    onSearch: (q) => loadDataTable(q),
  });
}

function openRecordDialog(table, row = null) {
  const metadata = tableMetadata.find((item) => item.name === table);
  if (!metadata) return;
  editingRecord = row;
  $("#dialog-title").textContent = row ? `Chỉnh sửa: ${tableNames[table] || table}` : `Thêm: ${tableNames[table] || table}`;
  $("#record-error").textContent = "";
  const fields = metadata.columns.filter((column) => !["Photo", "Picture"].includes(column));
  $("#record-fields").innerHTML = fields.map((column) => {
    const primary = metadata.primary_key.includes(column);
    const automatic = !row && metadata.primary_key.length === 1 && metadata.primary_key[0] === column &&
      ["EmployeeID", "CategoryID", "ShipperID", "SupplierID", "OrderID", "ProductID", "RegionID"].includes(column);
    const value = row?.[column] ?? "";
    const required = metadata.required.includes(column) || (primary && !automatic);
    return `<label>${escapeHtml(labelFor(column))}${required ? " *" : ""}<input name="${escapeHtml(column)}" value="${escapeHtml(value)}" ${required ? "required" : ""} ${primary ? "readonly" : ""} ${automatic ? "placeholder=\"Tự động tạo\"" : ""} maxlength="500"></label>`;
  }).join("");
  $("#record-dialog").hidden = false;
  $("input:not([readonly])", $("#record-fields"))?.focus();
}

async function deleteRecord(table, row) {
  const name = tableNames[table] || table;
  if (!window.confirm(`Xóa bản ghi này khỏi ${name}?`)) return;
  const primaryKey = Object.fromEntries(
    (tableMetadata.find((item) => item.name === table)?.primary_key || []).map((key) => [key, row[key]]),
  );
  try {
    await api(`/api/tables/${encodeURIComponent(table)}`, {
      method: "DELETE", body: JSON.stringify({ values: {}, primary_key: primaryKey }),
    });
    await loadDataTable();
    await loadDashboard();
  } catch (error) {
    window.alert(error.message);
  }
}

function closeRecordDialog() {
  $("#record-dialog").hidden = true;
  editingRecord = null;
}

async function loadReports() {
  const data = await api("/api/reports");
  const maxYear = Math.max(...data.yearly.map((item) => Number(item.revenue || 0)), 1);
  const maxProduct = Math.max(...data.top_products.map((item) => Number(item.revenue || 0)), 1);
  const maxCity = Math.max(...data.customers_by_city.map((item) => Number(item.customers || 0)), 1);
  const bars = (items, label, value, format, max) => items.length ? items.map((item) =>
    `<div class="bar-row"><span class="bar-name" title="${escapeHtml(item[label])}">${escapeHtml(item[label] || "Chưa rõ")}</span><span class="bar-track"><span class="bar-fill" style="display:block;width:${Math.max(3, Number(item[value] || 0) / max * 100)}%"></span></span><span class="bar-value">${escapeHtml(format(item[value]))}</span></div>`,
  ).join("") : `<div class="empty-state">Chưa có dữ liệu.</div>`;
  $("#report-content").innerHTML = `
    <div class="report-stats">
      <article class="stat-card"><div class="stat-card-top"><span>Tổng doanh thu</span><span class="stat-icon green">$</span></div><p class="stat-number">${escapeHtml(currency.format(data.revenue))}</p><p class="stat-caption">Tổng giá trị sau chiết khấu</p></article>
      <article class="stat-card"><div class="stat-card-top"><span>Tổng đơn hàng</span><span class="stat-icon violet">▤</span></div><p class="stat-number">${escapeHtml(data.orders)}</p><p class="stat-caption">Đơn hàng trong cơ sở dữ liệu</p></article>
      <article class="stat-card"><div class="stat-card-top"><span>Sản phẩm bán chạy</span><span class="stat-icon orange">▦</span></div><p class="stat-number">${escapeHtml(data.top_products[0]?.ProductName || "—")}</p><p class="stat-caption">Theo doanh thu ghi nhận</p></article>
    </div>
    <div class="report-grid">
      <article class="panel"><div class="panel-heading"><div><h3>Doanh thu theo năm</h3><p class="muted">Dựa trên ngày đặt hàng</p></div></div>${bars(data.yearly, "year", "revenue", (value) => currency.format(value), maxYear)}</article>
      <article class="panel"><div class="panel-heading"><div><h3>Top sản phẩm</h3><p class="muted">Xếp theo doanh thu</p></div></div>${bars(data.top_products, "ProductName", "revenue", (value) => currency.format(value), maxProduct)}</article>
      <article class="panel"><div class="panel-heading"><div><h3>Khách hàng theo thành phố</h3><p class="muted">10 thành phố có nhiều khách hàng</p></div></div>${bars(data.customers_by_city, "City", "customers", (value) => `${value} khách`, maxCity)}</article>
    </div>`;
}

function addChatMessage(role, text) {
  const item = document.createElement("div");
  item.className = `chat-message ${role === "user" ? "user-message" : "assistant-message"}`;
  if (role === "assistant") {
    const avatar = document.createElement("span");
    avatar.className = "chat-avatar";
    avatar.textContent = "✦";
    item.append(avatar);
  }
  const content = document.createElement("p");
  content.textContent = text;
  item.append(content);
  $("#chat-messages").append(item);
  $("#chat-messages").scrollTop = $("#chat-messages").scrollHeight;
}

$("#main-nav").addEventListener("click", (event) => {
  const button = event.target.closest("[data-view]");
  if (button) showView(button.dataset.view);
});
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-view]");
  if (button && !button.classList.contains("nav-item")) showView(button.dataset.view);
});
document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy-query]");
  if (!button) return;
  const query = $(`#${button.dataset.copyQuery}`)?.textContent;
  const status = $("#copy-message");
  try {
    if (!query) throw new Error("Không tìm thấy truy vấn cần sao chép.");
    await navigator.clipboard.writeText(query);
    status.textContent = "Đã sao chép truy vấn. Hãy xem lại database trước khi chạy trong SSMS.";
    status.style.color = "#27845f";
  } catch (error) {
    status.textContent = `Không thể sao chép truy vấn: ${error.message}`;
    status.style.color = "";
  }
});

$("#data-table-select").addEventListener("change", () => {
  selectedTable = $("#data-table-select").value;
  renderTableSchema();
  loadDataTable();
});
$("#add-record").addEventListener("click", () => openRecordDialog(selectedTable));
$("#dialog-close").addEventListener("click", closeRecordDialog);
$("#dialog-cancel").addEventListener("click", closeRecordDialog);
$("#record-dialog").addEventListener("click", (event) => {
  if (event.target === $("#record-dialog")) closeRecordDialog();
});
$("#record-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const metadata = tableMetadata.find((item) => item.name === selectedTable);
  const formData = new FormData(event.currentTarget);
  const values = Object.fromEntries(formData.entries());
  const primaryKey = editingRecord
    ? Object.fromEntries(metadata.primary_key.map((key) => [key, editingRecord[key]]))
    : null;
  $("#record-error").textContent = "";
  try {
    await api(`/api/tables/${encodeURIComponent(selectedTable)}`, {
      method: editingRecord ? "PUT" : "POST",
      body: JSON.stringify({ values, primary_key: primaryKey }),
    });
    closeRecordDialog();
    await loadDataTable();
    await loadDashboard();
  } catch (error) { $("#record-error").textContent = error.message; }
});

$("#order-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const items = $$(".order-item-row", $("#order-items")).map((row) => ({
    product_id: $("select", row).value,
    quantity: Number($("input", row).value),
  }));
  const message = $("#order-message");
  message.textContent = "";
  try {
    const result = await api("/api/orders", {
      method: "POST",
      body: JSON.stringify({ customer_id: $("#order-customer").value, items }),
    });
    message.style.color = "#27845f";
    message.textContent = `Đã tạo đơn #${result.order_id} · ${currency.format(result.total)}`;
    await Promise.all([loadOrders(), loadDashboard(), loadTableView("products")]);
    await prepareOrderForm();
  } catch (error) { message.style.color = ""; message.textContent = error.message; }
});

$("#add-order-item").addEventListener("click", () => {
  const products = JSON.parse($("#order-form").dataset.products || "[]");
  addOrderItem(products);
});

$("#chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = event.currentTarget.elements.message;
  const provider = $("#ai-provider").value;
  const message = provider === "local"
    ? input.value.trim()
    : $("#cloud-task").selectedOptions[0].textContent;
  if (provider === "local" && !message) return;
  if (provider === "cloud" && !window.confirm(
    "Gemini chỉ nhận yêu cầu phân tích mẫu và số liệu tổng hợp, không nhận lịch sử chat hay dữ liệu khách hàng/đơn hàng chi tiết. Tiếp tục?",
  )) return;
  const history = provider === "local" ? chatHistory.slice(-8) : [];
  addChatMessage("user", message);
  if (provider === "local") chatHistory.push({ role: "user", content: message });
  if (provider === "local") input.value = "";
  const submit = $("button", event.currentTarget);
  submit.disabled = true;
  try {
    const result = await api("/api/assistant", {
      method: "POST",
      body: JSON.stringify(provider === "local"
        ? { provider, message, history }
        : { provider, task: $("#cloud-task").value }),
    });
    addChatMessage("assistant", result.reply);
    if (provider === "local") {
      chatHistory.push({ role: "assistant", content: result.reply });
      chatHistory = chatHistory.slice(-10);
    }
  } catch (error) {
    addChatMessage("assistant", error.message);
  } finally { submit.disabled = false; }
});

function updateAiMode() {
  const cloud = $("#ai-provider").value === "cloud";
  const input = $("#chat-form").elements.message;
  $("#cloud-task").hidden = !cloud;
  input.hidden = cloud;
  input.required = !cloud;
  $("#ai-mode-note").textContent = cloud
    ? "Gemini chỉ phân tích mẫu tổng hợp đã ẩn danh; câu hỏi tự do và lịch sử chat không được gửi."
    : "Local AI xử lý câu hỏi và truy vấn dữ liệu trong môi trường của bạn. Không tự chuyển sang Gemini nếu Local AI lỗi.";
}
$("#ai-provider").addEventListener("change", updateAiMode);

async function initialize() {
  try {
    await enterDemo();
  } catch (error) {
    $("#app-error").hidden = false;
    $("#app-error").textContent = `Không tải được dữ liệu demo: ${error.message}`;
  }
}

initialize();
