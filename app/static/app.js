const roleNames = { manager: "Quản lý", employee: "Nhân viên" };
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
  dashboard: "Tổng quan", orders: "Đơn hàng", customers: "Khách hàng",
  products: "Sản phẩm", data: "Quản lý dữ liệu", reports: "Báo cáo",
  accounts: "Tài khoản", assistant: "Trợ lý AI",
};
const currency = new Intl.NumberFormat("vi-VN", { style: "currency", currency: "USD", maximumFractionDigits: 2 });
let currentUser = null;
let tableMetadata = [];
let selectedManagerTable = null;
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
  const response = await fetch(path, { credentials: "same-origin", ...options, headers });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && currentUser) showAuth(false);
    throw new Error(body.detail || `Lỗi ${response.status}`);
  }
  return body;
}

function showAuth(setup) {
  currentUser = null;
  $("#app-shell").hidden = true;
  $("#auth-screen").hidden = false;
  $("#auth-title").textContent = setup ? "Thiết lập tài khoản" : "Chào mừng trở lại";
  $("#auth-subtitle").textContent = setup
    ? "Tạo tài khoản Quản lý đầu tiên để khởi tạo hệ thống."
    : "Đăng nhập để tiếp tục làm việc.";
  $("#auth-submit").textContent = setup ? "Tạo tài khoản Quản lý" : "Đăng nhập";
  $("#full-name-field").hidden = !setup;
  $("#setup-note").hidden = !setup;
  $("#auth-form").dataset.setup = String(setup);
  $("#auth-error").textContent = "";
  $("#auth-form").reset();
}

async function enterApp(user) {
  currentUser = user;
  $("#auth-screen").hidden = true;
  $("#app-shell").hidden = false;
  $("#user-name").textContent = user.full_name;
  $("#user-role").textContent = roleNames[user.role];
  $("#user-avatar").textContent = (user.full_name || user.username).trim().charAt(0).toUpperCase();
  $("#welcome-title").textContent = `Xin chào, ${user.full_name.split(" ").at(-1)}`;
  $("#today").textContent = new Intl.DateTimeFormat("vi-VN", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  }).format(new Date());
  $$(".manager-only").forEach((item) => { item.hidden = user.role !== "manager"; });
  tableMetadata = await api("/api/tables");
  const aiConfig = await api("/api/assistant-config");
  if (aiConfig.default_provider === "cloud" && aiConfig.cloud_enabled) {
    $("#ai-provider").value = "cloud";
  }
  updateAiMode();
  await loadDashboard();
  await loadTableView("customers");
  await loadTableView("products");
  await loadOrders();
  if (user.role === "manager") {
    populateManagerTables();
    await loadReports();
    await loadAccounts();
  }
  await showView("dashboard");
}

async function showView(name) {
  if (name === "data" && currentUser.role !== "manager") return;
  if (name === "reports" && currentUser.role !== "manager") return;
  if (name === "accounts" && currentUser.role !== "manager") return;
  $$(".view").forEach((view) => view.classList.toggle("active", view.id === `view-${name}`));
  $$(".nav-item").forEach((item) => item.classList.toggle("active", item.dataset.view === name));
  $("#page-title").textContent = pageTitles[name] || "QLBH";
  if (name === "data") await loadManagerTable();
  if (name === "reports") await loadReports();
  if (name === "accounts") await loadAccounts();
  if (name === "orders") await prepareOrderForm();
}

async function loadDashboard() {
  const data = await api("/api/dashboard");
  const cards = [
    ["Khách hàng", data.counts.customers, "♙", "blue", "Hồ sơ trong hệ thống"],
    ["Sản phẩm", data.counts.products, "▦", "violet", "Mặt hàng đang quản lý"],
    [currentUser.role === "manager" ? "Tổng đơn hàng" : "Đơn của bạn", data.counts.orders, "▤", "orange", "Đơn hàng đã ghi nhận"],
  ];
  if (currentUser.role === "manager") cards.push(["Doanh thu", currency.format(data.revenue), "$", "green", "Toàn bộ đơn hàng"]);
  else cards.push(["Doanh số của bạn", currency.format(data.my_sales), "$", "green", "Theo đơn do bạn tạo"]);
  $("#dashboard-stats").innerHTML = cards.map(([label, value, icon, color, caption]) =>
    `<article class="stat-card"><div class="stat-card-top"><span>${escapeHtml(label)}</span><span class="stat-icon ${color}">${icon}</span></div><p class="stat-number">${escapeHtml(value)}</p><p class="stat-caption">${escapeHtml(caption)}</p></article>`,
  ).join("");
  $("#low-stock-list").innerHTML = data.low_stock.length ? data.low_stock.map((item) =>
    `<div class="stock-item"><span class="product-dot">▦</span><span class="stock-copy"><b>${escapeHtml(item.ProductName)}</b><small>Mức đặt lại: ${escapeHtml(item.ReorderLevel ?? 0)}</small></span><span class="stock-qty">${escapeHtml(item.UnitsInStock ?? 0)} còn lại</span></div>`,
  ).join("") : `<div class="empty-state">Không có sản phẩm cần nhập thêm.</div>`;
}

function visibleColumns(columns) {
  return columns.filter((column) => !["Photo", "Picture"].includes(column));
}

function renderTable(container, data, options = {}) {
  const columns = visibleColumns(data.columns || []);
  const rows = data.rows || [];
  const canEdit = options.manager && data.table?.primary_key?.length > 0;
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
  if (options.manager) {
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

function populateManagerTables() {
  const previous = $("#data-table-select").value || selectedManagerTable;
  $("#data-table-select").innerHTML = tableMetadata.map((table) =>
    `<option value="${escapeHtml(table.name)}">${escapeHtml(tableNames[table.name] || table.name)} (${table.count})</option>`,
  ).join("");
  selectedManagerTable = tableMetadata.some((table) => table.name === previous)
    ? previous
    : tableMetadata[0]?.name;
  $("#data-table-select").value = selectedManagerTable || "";
}

async function loadManagerTable(query = "") {
  selectedManagerTable = $("#data-table-select").value || selectedManagerTable;
  if (!selectedManagerTable) return;
  const data = await api(`/api/tables/${encodeURIComponent(selectedManagerTable)}?limit=100&q=${encodeURIComponent(query)}`);
  renderTable($("#manager-table"), data, {
    manager: true, table: selectedManagerTable, query,
    onSearch: (q) => loadManagerTable(q),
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
    await loadManagerTable();
    tableMetadata = await api("/api/tables");
    populateManagerTables();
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

async function loadAccounts() {
  const [accounts, employees] = await Promise.all([
    api("/api/accounts"), api("/api/tables/Employees?limit=200"),
  ]);
  $("#account-employee").innerHTML = `<option value="">Chọn hồ sơ nhân viên</option>` + employees.rows.map((item) =>
    `<option value="${escapeHtml(item.EmployeeID)}">${escapeHtml(item.FirstName)} ${escapeHtml(item.LastName)} — #${escapeHtml(item.EmployeeID)}</option>`,
  ).join("");
  $("#account-list").innerHTML = accounts.length ? `<div class="account-list">${accounts.map((account) =>
    `<div class="account-row"><div class="avatar">${escapeHtml(account.full_name.charAt(0).toUpperCase())}</div><span class="account-row-copy"><b>${escapeHtml(account.full_name)} · ${escapeHtml(account.username)}</b><small>${account.employee_id ? `Mã nhân viên: ${escapeHtml(account.employee_id)}` : "Chưa gắn hồ sơ nhân viên"}</small></span><span class="role-pill ${account.role}">${escapeHtml(roleNames[account.role])}</span>${account.id !== currentUser.id ? `<button class="table-action danger" data-delete-account="${account.id}">Xóa</button>` : ""}</div>`,
  ).join("")}</div>` : `<div class="empty-state">Chưa có tài khoản.</div>`;
  $$("[data-delete-account]").forEach((button) => button.addEventListener("click", async () => {
    if (!window.confirm("Xóa tài khoản này?")) return;
    try { await api(`/api/accounts/${button.dataset.deleteAccount}`, { method: "DELETE" }); await loadAccounts(); }
    catch (error) { window.alert(error.message); }
  }));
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

$("#auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const setup = event.currentTarget.dataset.setup === "true";
  const payload = { username: form.get("username"), password: form.get("password") };
  if (setup) payload.full_name = form.get("full_name");
  $("#auth-error").textContent = "";
  try {
    const result = await api(setup ? "/api/setup" : "/api/login", {
      method: "POST", body: JSON.stringify(payload),
    });
    await enterApp(result.user);
  } catch (error) { $("#auth-error").textContent = error.message; }
});

$("#logout-button").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST" });
  showAuth(false);
});

$("#main-nav").addEventListener("click", (event) => {
  const button = event.target.closest("[data-view]");
  if (button && currentUser) showView(button.dataset.view);
});
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-view]");
  if (button && currentUser && !button.classList.contains("nav-item")) showView(button.dataset.view);
});

$("#data-table-select").addEventListener("change", () => loadManagerTable());
$("#add-record").addEventListener("click", () => openRecordDialog(selectedManagerTable));
$("#dialog-close").addEventListener("click", closeRecordDialog);
$("#dialog-cancel").addEventListener("click", closeRecordDialog);
$("#record-dialog").addEventListener("click", (event) => {
  if (event.target === $("#record-dialog")) closeRecordDialog();
});
$("#record-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const metadata = tableMetadata.find((item) => item.name === selectedManagerTable);
  const formData = new FormData(event.currentTarget);
  const values = Object.fromEntries(formData.entries());
  const primaryKey = editingRecord
    ? Object.fromEntries(metadata.primary_key.map((key) => [key, editingRecord[key]]))
    : null;
  $("#record-error").textContent = "";
  try {
    await api(`/api/tables/${encodeURIComponent(selectedManagerTable)}`, {
      method: editingRecord ? "PUT" : "POST",
      body: JSON.stringify({ values, primary_key: primaryKey }),
    });
    closeRecordDialog();
    await loadManagerTable();
    tableMetadata = await api("/api/tables");
    populateManagerTables();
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

$("#account-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(event.currentTarget).entries());
  $("#account-message").textContent = "";
  try {
    await api("/api/accounts", { method: "POST", body: JSON.stringify(values) });
    event.currentTarget.reset();
    $("#account-message").style.color = "#27845f";
    $("#account-message").textContent = "Đã tạo tài khoản.";
    await loadAccounts();
  } catch (error) {
    $("#account-message").style.color = "";
    $("#account-message").textContent = error.message;
  }
});
$("#account-form [name=role]").addEventListener("change", (event) => {
  $("#employee-id-field").hidden = event.target.value !== "employee";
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
  $("#today").textContent = new Intl.DateTimeFormat("vi-VN", { dateStyle: "long" }).format(new Date());
  try {
    const user = await api("/api/me");
    await enterApp(user);
  } catch {
    const status = await api("/api/setup-status");
    showAuth(status.needs_manager_setup);
  }
}

initialize().catch((error) => {
  $("#auth-screen").hidden = false;
  $("#auth-error").textContent = error.message;
});
