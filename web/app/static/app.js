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
  dashboard: "Dashboard", orders: "Orders & Logistics", customers: "Customers · CRM",
  products: "Products & Inventory", employees: "Employees & Territories",
  data: "Data Explorer", reports: "Sales Analytics",
};
const currencyRates = { USD: 1, EUR: 0.92, VND: 25400 };
let displayCurrency = "USD";
let currentUser = null;
let canManage = false;
let productsCache = [];
let dashboardCache = null;
let tableMetadata = [];
let selectedTable = null;
let editingRecord = null;

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const labelFor = (value) => columnNames[value] || value;
const money = (value) => new Intl.NumberFormat("vi-VN", {
  style: "currency", currency: displayCurrency, maximumFractionDigits: displayCurrency === "VND" ? 0 : 2,
}).format(Number(value || 0) * currencyRates[displayCurrency]);

async function api(path, options = {}) {
  const headers = { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers };
  const response = await fetch(path, { ...options, headers });
  const body = await response.json().catch(() => ({}));
  if (response.status === 401 && path !== "/api/login") {
    showLogin();
  }
  if (!response.ok) throw new Error(body.detail || `Lỗi ${response.status}`);
  return body;
}

function showLogin() {
  currentUser = null;
  canManage = false;
  $("#assistant-panel").hidden = true;
  $("#assistant-launcher").setAttribute("aria-expanded", "false");
  resetAssistant();
  $("#app-shell").hidden = true;
  $("#auth-screen").hidden = false;
  $("#login-form").reset();
  $("#login-error").textContent = "";
}

function showApplication(user) {
  currentUser = user;
  canManage = user.role === "quanly";
  $("#auth-screen").hidden = true;
  $("#app-shell").hidden = false;
  $("#user-name").textContent = user.username;
  $("#user-role").textContent = canManage ? "Quản lý" : "Nhân viên";
  $("#user-avatar").textContent = canManage ? "QL" : "NV";
  $$(".manager-only").forEach((item) => { item.hidden = !canManage; });
  $$(".manager-action").forEach((item) => { item.hidden = !canManage; });
}

async function enterDemo() {
  $("#today").textContent = new Intl.DateTimeFormat("vi-VN", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  }).format(new Date());
  tableMetadata = await api("/api/tables");
  await loadDashboard();
  await showCustomerTable();
  await loadProducts();
  await Promise.all([loadOrders(), loadTerritories()]);
  populateProductFilters();
  populateTables();
  await loadReports();
  await showView("dashboard");
}

async function showView(name) {
  if (name === "data" && !canManage) return;
  $$(".view").forEach((view) => view.classList.toggle("active", view.id === `view-${name}`));
  $$(".nav-item").forEach((item) => item.classList.toggle("active", item.dataset.view === name));
  $("#page-title").textContent = pageTitles[name] || "Northwind";
  if (name === "data") await loadDataTable();
  if (name === "reports") await loadReports();
  if (name === "orders") await prepareOrderForm();
  if (name === "customers") await showCustomerTable();
  if (name === "employees") await loadTerritories();
  if (name === "products") renderProducts();
}

async function loadDashboard() {
  const data = await api("/api/erp/dashboard");
  dashboardCache = data;
  const cards = [
    ["Tổng doanh thu", money(data.revenue), "$", "green", "Giá trị sau chiết khấu · toàn kỳ"],
    ["Đơn hàng cần xử lý", data.pending_orders, "▤", "blue", "Chưa có ngày giao hàng"],
    ["Sắp hết hàng", data.low_stock_count, "▧", "orange", "Tồn kho ≤ ngưỡng đặt lại"],
    ["Khách hàng active", data.active_customers, "♙", "violet", "Có ít nhất một đơn hàng"],
  ];
  $("#dashboard-stats").innerHTML = cards.map(([label, value, icon, color, caption]) =>
    `<article class="stat-card"><div class="stat-card-top"><span>${escapeHtml(label)}</span><span class="stat-icon ${color}">${icon}</span></div><p class="stat-number">${escapeHtml(value)}</p><p class="stat-caption">${escapeHtml(caption)}</p></article>`,
  ).join("");
  $("#pending-nav-count").textContent = data.pending_orders || "";
  $("#pending-nav-count").hidden = !data.pending_orders;
  $("#notification-dot").hidden = !data.pending_orders && !data.low_stock_count;
  $("#low-stock-list").innerHTML = data.low_stock.length ? data.low_stock.map((item) =>
    `<button class="stock-item stock-link" data-product-id="${escapeHtml(item.ProductID)}"><span class="product-dot">▧</span><span class="stock-copy"><b>${escapeHtml(item.ProductName)}</b><small>Ngưỡng đặt lại: ${escapeHtml(item.ReorderLevel ?? 0)}</small></span><span class="stock-qty">${escapeHtml(item.UnitsInStock ?? 0)} còn</span></button>`,
  ).join("") : `<div class="empty-state">Không có sản phẩm cần nhập thêm.</div>`;
  const categoryMax = Math.max(...data.categories.map((row) => Number(row.revenue || 0)), 1);
  $("#category-chart").innerHTML = data.categories.map((row) =>
    `<div class="category-row"><span class="category-label">${escapeHtml(row.category)}</span><span class="category-track"><i style="width:${Math.max(3, Number(row.revenue || 0) / categoryMax * 100)}%"></i></span><b>${escapeHtml(money(row.revenue))}</b></div>`,
  ).join("") || `<div class="empty-state">Chưa có doanh thu theo danh mục.</div>`;
  const quarters = data.quarterly.slice(0, 8).reverse();
  const quarterMax = Math.max(...quarters.map((row) => Number(row.revenue || 0)), 1);
  $("#quarter-chart").innerHTML = quarters.map((row) =>
    `<div class="quarter-column"><div class="quarter-value">${escapeHtml(Number(row.orders || 0))} đơn</div><div class="quarter-bar-wrap"><i style="height:${Math.max(5, Number(row.revenue || 0) / quarterMax * 100)}%" title="${escapeHtml(money(row.revenue))}"></i></div><span>Q${escapeHtml(row.quarter)} '${escapeHtml(String(row.year).slice(-2))}</span></div>`,
  ).join("") || `<div class="empty-state">Chưa có dữ liệu theo quý.</div>`;
  const maxQuantity = Math.max(...data.top_products.map((row) => Number(row.quantity || 0)), 1);
  $("#top-product-list").innerHTML = data.top_products.map((row, index) =>
    `<div class="top-product-row"><span class="rank-number">${String(index + 1).padStart(2, "0")}</span><span class="top-product-name">${escapeHtml(row.product)}</span><span class="top-product-track"><i style="width:${Math.max(3, Number(row.quantity || 0) / maxQuantity * 100)}%"></i></span><b>${escapeHtml(Number(row.quantity || 0).toLocaleString("vi-VN"))}</b></div>`,
  ).join("") || `<div class="empty-state">Chưa có dữ liệu sản phẩm bán ra.</div>`;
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

async function loadProducts() {
  const [products, categories, suppliers] = await Promise.all([
    api("/api/tables/Products?limit=500"),
    api("/api/tables/Categories?limit=200"),
    api("/api/tables/Suppliers?limit=200"),
  ]);
  const categoryNames = Object.fromEntries(categories.rows.map((row) => [row.CategoryID, row.CategoryName]));
  const supplierNames = Object.fromEntries(suppliers.rows.map((row) => [row.SupplierID, row.CompanyName]));
  productsCache = products.rows.map((row) => ({
    ...row,
    CategoryName: categoryNames[row.CategoryID] || "Chưa phân loại",
    SupplierName: supplierNames[row.SupplierID] || "—",
  }));
  renderProducts();
}

function populateProductFilters() {
  const categories = [...new Set(productsCache.map((row) => row.CategoryName))].sort();
  const suppliers = [...new Set(productsCache.map((row) => row.SupplierName).filter((value) => value !== "—"))].sort();
  $("#category-filter").innerHTML = `<option value="">Tất cả danh mục</option>${categories.map((name) =>
    `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`,
  ).join("")}`;
  $("#supplier-filter").innerHTML = `<option value="">Tất cả nhà cung cấp</option>${suppliers.map((name) =>
    `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`,
  ).join("")}`;
}

function renderProducts() {
  if (!$("#products-table")) return;
  const category = $("#category-filter").value;
  const supplier = $("#supplier-filter").value;
  const query = $("#product-search").value.trim().toLocaleLowerCase();
  const filtered = productsCache.filter((row) =>
    (!category || row.CategoryName === category) &&
    (!supplier || row.SupplierName === supplier) &&
    (!query || `${row.ProductName} ${row.CategoryName} ${row.SupplierName}`.toLocaleLowerCase().includes(query)),
  );
  const rows = filtered.map((row) => {
    const low = Number(row.UnitsInStock || 0) <= Number(row.ReorderLevel || 0) && Number(row.Discontinued) !== 1;
    const discontinued = Number(row.Discontinued) === 1;
    return `<tr>
      <td><b>${escapeHtml(row.ProductName)}</b><small class="cell-subtitle">${escapeHtml(row.SupplierName)}</small></td>
      <td>${escapeHtml(row.CategoryName)}</td><td>${escapeHtml(money(row.UnitPrice))}</td>
      <td><span class="stock-cell ${low ? "stock-low" : ""}">${escapeHtml(row.UnitsInStock ?? 0)} ${low ? '<i class="warning-badge">Sắp hết</i>' : ""}</span></td>
      <td>${escapeHtml(row.UnitsOnOrder ?? 0)}</td><td>${escapeHtml(row.ReorderLevel ?? 0)}</td>
      <td><span class="status-badge ${discontinued ? "status-muted" : "status-green"}">${discontinued ? "Ngừng kinh doanh" : "Đang bán"}</span></td>
      ${canManage ? `<td><button class="table-action" data-product-edit="${escapeHtml(row.ProductID)}">Cập nhật</button></td>` : ""}
    </tr>`;
  });
  $("#products-table").innerHTML = `<div class="table-wrap"><table class="erp-table product-table"><thead><tr><th>Sản phẩm / Nhà cung cấp</th><th>Danh mục</th><th>Đơn giá</th><th>Tồn kho</th><th>Đang đặt</th><th>Ngưỡng</th><th>Trạng thái</th>${canManage ? "<th></th>" : ""}</tr></thead><tbody>${rows.join("")}</tbody></table>${rows.length ? "" : '<div class="empty-state">Không có sản phẩm phù hợp.</div>'}</div><div class="table-footer"><span>${filtered.length} / ${productsCache.length} sản phẩm</span><span>Giá gốc Northwind: USD</span></div>`;
}

let ordersCache = [];
async function loadOrders(query = "") {
  ordersCache = await api("/api/erp/orders");
  const normalized = query.trim().toLocaleLowerCase();
  const orders = ordersCache.filter((row) =>
    !normalized || `${row.OrderID} ${row.CompanyName} ${row.ShipperName || ""}`.toLocaleLowerCase().includes(normalized),
  );
  const status = (row) => row.ShippedDate
    ? '<span class="status-badge status-green">Đã giao</span>'
    : '<span class="status-badge status-amber">Chờ xử lý</span>';
  const body = orders.map((row) => `<tr>
    <td><button class="link-button" data-order-details="${escapeHtml(row.OrderID)}">#${escapeHtml(row.OrderID)}</button></td>
    <td><b>${escapeHtml(row.CompanyName || "Khách vãng lai")}</b></td>
    <td>${escapeHtml(row.OrderDate || "—")}</td><td>${escapeHtml(row.RequiredDate || "—")}</td>
    <td>${escapeHtml(row.ShippedDate || "—")}</td><td>${escapeHtml(money(row.Freight))}</td>
    <td>${escapeHtml(row.ShipperName || "Chưa phân công")}</td><td>${status(row)}</td>
    <td><b>${escapeHtml(money(row.total))}</b></td>
  </tr>`).join("");
  $("#orders-table").innerHTML = `<article class="panel table-panel"><div class="table-toolbar"><input class="search-box" id="orders-search" type="search" placeholder="Tìm mã đơn, khách hàng, hãng vận chuyển" value="${escapeHtml(query)}"><span>${orders.length} đơn</span></div><div class="table-wrap"><table class="erp-table"><thead><tr><th>Mã đơn</th><th>Khách hàng</th><th>Ngày đặt</th><th>Ngày cần giao</th><th>Ngày giao</th><th>Phí VC</th><th>Đơn vị VC</th><th>Trạng thái</th><th>Tổng sau CK</th></tr></thead><tbody>${body}</tbody></table>${orders.length ? "" : '<div class="empty-state">Không tìm thấy đơn hàng.</div>'}</div></article>`;
  $("#order-count").textContent = `${orders.length} đơn hàng`;
  let debounce;
  $("#orders-search").addEventListener("input", (event) => {
    clearTimeout(debounce);
    debounce = setTimeout(() => loadOrders(event.target.value), 200);
  });
}

function showDetailDialog(title, content) {
  $("#detail-title").textContent = title;
  $("#detail-content").innerHTML = content;
  $("#detail-dialog").hidden = false;
}

async function showOrderDetails(orderId) {
  const data = await api(`/api/erp/orders/${encodeURIComponent(orderId)}`);
  const order = data.order;
  const items = data.items.map((row) => `<tr><td>${escapeHtml(row.ProductName)}</td><td>${escapeHtml(row.CategoryName || "—")}</td><td>${escapeHtml(money(row.UnitPrice))}</td><td>${escapeHtml(row.Quantity)}</td><td>${(Number(row.Discount || 0) * 100).toFixed(0)}%</td><td><b>${escapeHtml(money(row.line_total))}</b></td></tr>`).join("");
  showDetailDialog(`Đơn hàng #${order.OrderID}`, `
    <div class="detail-facts"><div><small>Khách hàng</small><b>${escapeHtml(order.CompanyName || "—")}</b></div><div><small>Ngày đặt</small><b>${escapeHtml(order.OrderDate || "—")}</b></div><div><small>Đơn vị vận chuyển</small><b>${escapeHtml(order.ShipperName || "Chưa phân công")}</b></div><div><small>Địa chỉ nhận</small><b>${escapeHtml([order.ShipAddress, order.ShipCity, order.ShipCountry].filter(Boolean).join(", ") || "—")}</b></div></div>
    <div class="table-wrap"><table class="erp-table"><thead><tr><th>Mặt hàng</th><th>Danh mục</th><th>Đơn giá</th><th>SL</th><th>Giảm giá</th><th>Thành tiền</th></tr></thead><tbody>${items}</tbody></table></div>`);
}

async function showCustomerHistory(customerId) {
  const data = await api(`/api/erp/customers/${encodeURIComponent(customerId)}`);
  const customer = data.customer;
  const rows = data.orders.map((row) => `<tr><td>#${escapeHtml(row.OrderID)}</td><td>${escapeHtml(row.OrderDate || "—")}</td><td>${escapeHtml(row.ShippedDate || "Chờ giao")}</td><td><b>${escapeHtml(money(row.total))}</b></td></tr>`).join("");
  showDetailDialog(customer.CompanyName, `
    <div class="detail-facts"><div><small>Người liên hệ</small><b>${escapeHtml(customer.ContactName || "—")} · ${escapeHtml(customer.ContactTitle || "")}</b></div><div><small>Quốc gia</small><b>${escapeHtml(customer.Country || "—")}</b></div><div><small>Tổng đơn</small><b>${data.order_count}</b></div><div><small>Giá trị tích lũy</small><b class="positive-value">${escapeHtml(money(data.lifetime_value))}</b></div></div>
    <div class="table-wrap"><table class="erp-table"><thead><tr><th>Mã đơn</th><th>Ngày đặt</th><th>Ngày giao</th><th>Giá trị</th></tr></thead><tbody>${rows}</tbody></table>${rows ? "" : '<div class="empty-state">Khách hàng chưa có đơn hàng.</div>'}</div>`);
}

async function loadTerritories() {
  const rows = await api("/api/erp/territories");
  const regions = [...new Set(rows.map((row) => row.RegionDescription).filter(Boolean))];
  $("#territory-summary").innerHTML = regions.map((region) => {
    const staff = rows.filter((row) => row.RegionDescription === region);
    return `<article class="stat-card territory-card"><div class="stat-card-top"><span>REGION</span><span class="stat-icon blue">⌖</span></div><p class="stat-number">${escapeHtml(region)}</p><p class="stat-caption">${staff.length} phân công · ${new Set(staff.map((row) => row.EmployeeID)).size} nhân viên</p></article>`;
  }).join("") || '<div class="empty-state">Chưa có phân công vùng.</div>';
  const body = rows.map((row) => `<tr><td><b>${escapeHtml(`${row.FirstName || ""} ${row.LastName || ""}`.trim())}</b><small class="cell-subtitle">${escapeHtml(row.Title || "Nhân viên")}</small></td><td>${escapeHtml(row.HireDate || "—")}</td><td>${escapeHtml([row.ManagerFirstName, row.ManagerLastName].filter(Boolean).join(" ") || "—")}</td><td>${escapeHtml(row.TerritoryDescription || "Chưa phân công")}</td><td><span class="region-badge">${escapeHtml(row.RegionDescription || "—")}</span></td><td class="photo-path" title="${escapeHtml(row.PhotoPath || "")}">${escapeHtml(row.PhotoPath || "—")}</td></tr>`).join("");
  $("#territory-table").innerHTML = `<div class="table-wrap"><table class="erp-table"><thead><tr><th>Nhân viên / chức danh</th><th>Ngày vào làm</th><th>Quản lý trực tiếp</th><th>Khu vực</th><th>Region</th><th>PhotoPath</th></tr></thead><tbody>${body}</tbody></table></div>`;
}

async function showCustomerTable(query = "") {
  const data = await api(`/api/tables/Customers?limit=200&q=${encodeURIComponent(query)}`);
  const rows = data.rows.map((row) => `<tr><td><b>${escapeHtml(row.CustomerID)}</b></td><td>${escapeHtml(row.CompanyName)}</td><td>${escapeHtml(row.ContactName || "—")}</td><td>${escapeHtml(row.ContactTitle || "—")}</td><td>${escapeHtml(row.Country || "—")}</td><td>${escapeHtml(row.Phone || "—")}</td><td>${escapeHtml(row.Fax || "—")}</td><td><button class="table-action" data-customer-history="${escapeHtml(row.CustomerID)}">Lịch sử</button></td></tr>`).join("");
  $("#customers-table").innerHTML = `<article class="panel table-panel"><div class="table-toolbar"><input class="search-box" id="customers-search" type="search" placeholder="Tìm công ty, người liên hệ, quốc gia" value="${escapeHtml(query)}"><span>${data.total} khách hàng</span></div><div class="table-wrap"><table class="erp-table"><thead><tr><th>Mã KH</th><th>Công ty</th><th>Người liên hệ</th><th>Chức danh</th><th>Quốc gia</th><th>Điện thoại</th><th>Fax</th><th></th></tr></thead><tbody>${rows}</tbody></table></div></article>`;
  $("#customer-count").textContent = `${data.total} khách hàng`;
  let debounce;
  $("#customers-search").addEventListener("input", (event) => {
    clearTimeout(debounce);
    debounce = setTimeout(() => showCustomerTable(event.target.value), 200);
  });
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
    `<option value="${escapeHtml(item.ProductID)}">${escapeHtml(item.ProductName)} — ${money(item.UnitPrice)} (còn ${escapeHtml(item.UnitsInStock)})</option>`,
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
}

async function loadDataTable(query = "") {
  selectedTable = $("#data-table-select").value || selectedTable;
  if (!selectedTable) return;
  const data = await api(`/api/tables/${encodeURIComponent(selectedTable)}?limit=100&q=${encodeURIComponent(query)}`);
  renderTable($("#data-table"), data, {
    editable: true, table: selectedTable, query,
    onSearch: (q) => loadDataTable(q),
  });
}

function openRecordDialog(table, row = null) {
  const metadata = tableMetadata.find((item) => item.name === table);
  if (!metadata) return;
  selectedTable = table;
  if ([...$("#data-table-select").options].some((option) => option.value === table)) {
    $("#data-table-select").value = table;
  }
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
    tableMetadata = await api("/api/tables");
    populateTables();
    await loadDashboard();
    if (table === "Products") await loadProducts();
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
      <article class="stat-card"><div class="stat-card-top"><span>Tổng doanh thu</span><span class="stat-icon green">$</span></div><p class="stat-number">${escapeHtml(money(data.revenue))}</p><p class="stat-caption">Tổng giá trị sau chiết khấu</p></article>
      <article class="stat-card"><div class="stat-card-top"><span>Tổng đơn hàng</span><span class="stat-icon violet">▤</span></div><p class="stat-number">${escapeHtml(data.orders)}</p><p class="stat-caption">Đơn hàng trong cơ sở dữ liệu</p></article>
      <article class="stat-card"><div class="stat-card-top"><span>Sản phẩm bán chạy</span><span class="stat-icon orange">▦</span></div><p class="stat-number">${escapeHtml(data.top_products[0]?.ProductName || "—")}</p><p class="stat-caption">Theo doanh thu ghi nhận</p></article>
    </div>
    <div class="report-grid">
      <article class="panel"><div class="panel-heading"><div><h3>Doanh thu theo năm</h3><p class="muted">Dựa trên ngày đặt hàng</p></div></div>${bars(data.yearly, "year", "revenue", money, maxYear)}</article>
      <article class="panel"><div class="panel-heading"><div><h3>Top sản phẩm</h3><p class="muted">Xếp theo doanh thu</p></div></div>${bars(data.top_products, "ProductName", "revenue", money, maxProduct)}</article>
      <article class="panel"><div class="panel-heading"><div><h3>Khách hàng theo thành phố</h3><p class="muted">10 thành phố có nhiều khách hàng</p></div></div>${bars(data.customers_by_city, "City", "customers", (value) => `${value} khách`, maxCity)}</article>
    </div>`;
}

$("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  $("#login-error").textContent = "";
  try {
    const user = await api("/api/login", {
      method: "POST",
      body: JSON.stringify({
        username: form.get("username"),
        password: form.get("password"),
      }),
    });
    showApplication(user);
    await enterDemo();
  } catch (error) {
    $("#login-error").textContent = error.message;
  }
});

$("#logout-button").addEventListener("click", async () => {
  try {
    await api("/api/logout", { method: "POST" });
    showLogin();
  } catch (error) {
    $("#app-error").hidden = false;
    $("#app-error").textContent = `Không thể đăng xuất: ${error.message}`;
  }
});

$("#main-nav").addEventListener("click", (event) => {
  const button = event.target.closest("[data-view]");
  if (button) showView(button.dataset.view);
});
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-view]");
  if (button && !button.classList.contains("nav-item")) showView(button.dataset.view);
});
document.addEventListener("click", async (event) => {
  const product = event.target.closest("[data-product-edit], [data-product-id]");
  const order = event.target.closest("[data-order-details]");
  const customer = event.target.closest("[data-customer-history]");
  const result = event.target.closest("[data-search-type]");
  try {
    if (product) {
      const id = product.dataset.productEdit || product.dataset.productId;
      const row = productsCache.find((item) => String(item.ProductID) === String(id));
      if (product.hasAttribute("data-product-id")) {
        await showView("products");
        $("#product-search").value = row?.ProductName || "";
        renderProducts();
      } else if (row) {
        openRecordDialog("Products", row);
      }
    } else if (order) {
      await showOrderDetails(order.dataset.orderDetails);
    } else if (customer) {
      await showCustomerHistory(customer.dataset.customerHistory);
    } else if (result) {
      $("#global-results").hidden = true;
      $("#global-search").value = "";
      if (result.dataset.searchType === "order") await showOrderDetails(result.dataset.searchId);
      if (result.dataset.searchType === "customer") await showCustomerHistory(result.dataset.searchId);
      if (result.dataset.searchType === "product") {
        const row = productsCache.find((item) => String(item.ProductID) === result.dataset.searchId);
        await showView("products");
        $("#product-search").value = row?.ProductName || result.dataset.searchLabel;
        renderProducts();
      }
      if (result.dataset.searchType === "employee") await showView("employees");
    }
  } catch (error) {
    window.alert(error.message);
  }
});

$("#data-table-select").addEventListener("change", () => loadDataTable());
$("#add-record").addEventListener("click", () => openRecordDialog(selectedTable));
$("#dialog-close").addEventListener("click", closeRecordDialog);
$("#dialog-cancel").addEventListener("click", closeRecordDialog);
$("#detail-close").addEventListener("click", () => { $("#detail-dialog").hidden = true; });
$("#detail-dialog").addEventListener("click", (event) => {
  if (event.target === $("#detail-dialog")) $("#detail-dialog").hidden = true;
});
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
    tableMetadata = await api("/api/tables");
    populateTables();
    await loadDashboard();
    if (selectedTable === "Products") await loadProducts();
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
    message.textContent = `Đã tạo đơn #${result.order_id} · ${money(result.total)}`;
    await Promise.all([loadOrders(), loadDashboard(), loadProducts()]);
    await prepareOrderForm();
  } catch (error) { message.style.color = ""; message.textContent = error.message; }
});

$("#add-order-item").addEventListener("click", () => {
  const products = JSON.parse($("#order-form").dataset.products || "[]");
  addOrderItem(products);
});

for (const selector of ["#category-filter", "#supplier-filter", "#product-search"]) {
  $(selector).addEventListener(selector === "#product-search" ? "input" : "change", renderProducts);
}
$("#clear-product-filters").addEventListener("click", () => {
  $("#category-filter").value = "";
  $("#supplier-filter").value = "";
  $("#product-search").value = "";
  renderProducts();
});
$("#add-product-button").addEventListener("click", () => openRecordDialog("Products"));
$("#quick-add-product").addEventListener("click", () => openRecordDialog("Products"));

$("#currency-select").addEventListener("change", async (event) => {
  displayCurrency = event.target.value;
  await Promise.all([loadDashboard(), loadProducts(), loadOrders(), loadReports()]);
  if (!$("#detail-dialog").hidden) $("#detail-dialog").hidden = true;
});

$("#theme-toggle").addEventListener("click", () => {
  document.body.classList.toggle("dark-theme");
  localStorage.setItem("northwind-theme", document.body.classList.contains("dark-theme") ? "dark" : "light");
  $("#theme-toggle").innerHTML = document.body.classList.contains("dark-theme")
    ? "<span>☀</span>Giao diện sáng"
    : "<span>◐</span>Giao diện tối";
});
if (localStorage.getItem("northwind-theme") === "dark") {
  document.body.classList.add("dark-theme");
  $("#theme-toggle").innerHTML = "<span>☀</span>Giao diện sáng";
}

$("#notification-button").addEventListener("click", () => {
  const popover = $("#notification-popover");
  const data = dashboardCache;
  if (!data) return;
  const pending = data.pending_orders
    ? `<button data-view="orders"><span class="notification-icon amber">▤</span><span><b>${data.pending_orders} đơn đang chờ xử lý</b><small>Chưa có ngày giao hàng</small></span></button>`
    : "";
  const low = data.low_stock.slice(0, 4).map((row) =>
    `<button data-view="products"><span class="notification-icon red">!</span><span><b>${escapeHtml(row.ProductName)} sắp hết hàng</b><small>Còn ${escapeHtml(row.UnitsInStock)} · ngưỡng ${escapeHtml(row.ReorderLevel)}</small></span></button>`,
  ).join("");
  popover.innerHTML = `<b class="popover-heading">Thông báo hệ thống</b>${pending}${low || (!pending ? '<p class="empty-state">Không có cảnh báo mới.</p>' : "")}`;
  popover.hidden = !popover.hidden;
});

let globalSearchTimer;
$("#global-search").addEventListener("input", (event) => {
  clearTimeout(globalSearchTimer);
  const query = event.target.value.trim();
  const results = $("#global-results");
  if (query.length < 2) {
    results.hidden = true;
    return;
  }
  globalSearchTimer = setTimeout(async () => {
    try {
      const types = [
        ["Products", "product", "ProductID", "ProductName", "products"],
        ["Customers", "customer", "CustomerID", "CompanyName", "customers"],
        ["Orders", "order", "OrderID", "OrderID", "orders"],
        ["Employees", "employee", "EmployeeID", "LastName", "employees"],
      ];
      const groups = await Promise.all(types.map(async ([table]) =>
        (await api(`/api/tables/${table}?limit=4&q=${encodeURIComponent(query)}`)).rows,
      ));
      const entries = groups.flatMap((rows, index) => rows.map((row) => ({
        type: types[index][1],
        id: row[types[index][2]],
        label: index === 3 ? `${row.FirstName || ""} ${row.LastName || ""}`.trim() : row[types[index][3]],
        group: types[index][4],
      })));
      results.innerHTML = entries.length ? entries.map((item) =>
        `<button data-search-type="${item.type}" data-search-id="${escapeHtml(item.id)}" data-search-label="${escapeHtml(item.label)}"><span>${escapeHtml(item.group)}</span><b>${escapeHtml(item.label)}</b><small>${escapeHtml(item.id)}</small></button>`,
      ).join("") : '<p class="empty-state">Không tìm thấy kết quả.</p>';
      results.hidden = false;
    } catch (error) {
      results.innerHTML = `<p class="empty-state">${escapeHtml(error.message)}</p>`;
      results.hidden = false;
    }
  }, 250);
});
$("#global-search").addEventListener("keydown", (event) => {
  if (event.key === "Escape") $("#global-results").hidden = true;
});
document.addEventListener("click", (event) => {
  if (!event.target.closest(".global-search")) $("#global-results").hidden = true;
});
document.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    $("#global-search").focus();
  }
});

const assistantHistory = [];
const assistantMessages = $("#assistant-messages");
let assistantConfigLoaded = false;

function addAssistantMessage(role, content) {
  const message = document.createElement("div");
  message.className = `assistant-message ${role === "user" ? "assistant-user" : "assistant-reply"}`;
  message.textContent = content;
  assistantMessages.append(message);
  assistantMessages.scrollTop = assistantMessages.scrollHeight;
}

function resetAssistant() {
  assistantHistory.length = 0;
  assistantMessages.replaceChildren();
  addAssistantMessage(
    "assistant",
    "Xin chào! Mình có thể giúp tra cứu sản phẩm, khách hàng, đơn hàng và số liệu bán hàng Northwind.",
  );
}

function updateAssistantProvider() {
  const cloud = $("#assistant-provider").value === "cloud";
  $("#assistant-task-label").hidden = !cloud;
  $("#assistant-input").disabled = cloud;
  $("#assistant-input").placeholder = cloud
    ? "Cloud AI sử dụng các mẫu phân tích tổng hợp bên trên."
    : "Hỏi về sản phẩm, đơn hàng...";
  $("#assistant-hint").textContent = cloud
    ? "Chỉ gửi số liệu tổng hợp, không gửi thông tin cá nhân hay chi tiết từng đơn hàng."
    : "Local AI tra cứu dữ liệu Northwind; chỉ đọc, không sửa dữ liệu.";
}

$("#assistant-launcher").addEventListener("click", async () => {
  const panel = $("#assistant-panel");
  panel.hidden = !panel.hidden;
  $("#assistant-launcher").setAttribute("aria-expanded", String(!panel.hidden));
  if (!panel.hidden && !assistantConfigLoaded) {
    try {
      const config = await api("/api/assistant-config");
      $("#assistant-provider").value = config.default_provider;
      updateAssistantProvider();
      assistantConfigLoaded = true;
    } catch (error) {
      if (currentUser) {
        addAssistantMessage("assistant", `Không tải được cấu hình trợ lý: ${error.message}`);
      }
    }
  }
  if (!panel.hidden) {
    if ($("#assistant-provider").value === "local") $("#assistant-input").focus();
  }
});
$("#assistant-close").addEventListener("click", () => {
  $("#assistant-panel").hidden = true;
  $("#assistant-launcher").setAttribute("aria-expanded", "false");
  $("#assistant-launcher").focus();
});
$("#assistant-clear").addEventListener("click", resetAssistant);
$("#assistant-provider").addEventListener("change", updateAssistantProvider);
$("#assistant-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const provider = $("#assistant-provider").value;
  const input = $("#assistant-input");
  const message = input.value.trim();
  const task = $("#assistant-task").value;
  if (provider === "local" && !message) {
    input.focus();
    return;
  }

  const displayMessage = provider === "cloud"
    ? $("#assistant-task option:checked").textContent
    : message;
  addAssistantMessage("user", displayMessage);
  const send = $("#assistant-send");
  send.disabled = true;
  input.value = "";
  try {
    const response = await api("/api/assistant", {
      method: "POST",
      body: JSON.stringify({
        provider,
        ...(provider === "local"
          ? { message, history: assistantHistory.slice(-10) }
          : { task }),
      }),
    });
    addAssistantMessage("assistant", response.reply);
    if (provider === "local") {
      assistantHistory.push(
        { role: "user", content: message },
        { role: "assistant", content: response.reply },
      );
      assistantHistory.splice(0, Math.max(0, assistantHistory.length - 10));
    }
  } catch (error) {
    if (currentUser) addAssistantMessage("assistant", `Không thể trả lời: ${error.message}`);
  } finally {
    send.disabled = false;
    if (provider === "local") input.focus();
  }
});
updateAssistantProvider();

async function initialize() {
  try {
    const user = await api("/api/me");
    showApplication(user);
    await enterDemo();
  } catch (error) {
    if (!currentUser) {
      showLogin();
      return;
    }
    $("#app-error").hidden = false;
    $("#app-error").textContent = `Không tải được dữ liệu demo: ${error.message}`;
  }
}

initialize();
