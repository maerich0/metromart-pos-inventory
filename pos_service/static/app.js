const peso = (val) => `₱${Number(val).toLocaleString("en-PH", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

let catalog = [];
let cart = []; // [{ sku, name, unit_price, stock, quantity }]

function showToast(msg, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = isError ? "toast error" : "toast";
  setTimeout(() => el.classList.add("hidden"), 3400);
}

async function fetchJSON(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

async function checkHealth() {
  const pill = document.getElementById("conn-pill");
  const dot = document.getElementById("conn-dot");
  const text = document.getElementById("conn-text");
  try {
    const h = await fetchJSON("/api/health");
    if (h.inventory_connection === "connected") {
      pill.className = "status-pill";
      dot.className = "dot";
      text.textContent = "Inventory Synced";
    } else {
      pill.className = "status-pill offline";
      dot.className = "dot offline";
      text.textContent = "Inventory Offline";
    }
  } catch {
    pill.className = "status-pill offline";
    dot.className = "dot offline";
    text.textContent = "Offline";
  }
}

async function loadCatalog() {
  const search = document.getElementById("catalog-search").value;
  const category = document.getElementById("catalog-category").value;
  try {
    const params = new URLSearchParams({ search, category });
    const data = await fetchJSON(`/api/catalog?${params}`);
    catalog = data.products;

    const catSelect = document.getElementById("catalog-category");
    const currentCat = catSelect.value;
    catSelect.innerHTML = `<option value="all">All Categories</option>` +
      data.categories.map((c) => `<option value="${c}">${c}</option>`).join("");
    if (data.categories.includes(currentCat)) catSelect.value = currentCat;

    renderCatalog();
  } catch (err) {
    document.getElementById("product-grid").innerHTML =
      `<div style="grid-column:1/-1;color:#dc2626;padding:16px;">${err.message}</div>`;
  }
}

function renderCatalog() {
  const grid = document.getElementById("product-grid");
  if (!catalog.length) {
    grid.innerHTML = `<div style="grid-column:1/-1;color:#64748b;padding:16px;">No active products found.</div>`;
    return;
  }
  grid.innerHTML = catalog.map((p) => {
    const disabled = p.stock <= 0 ? "disabled" : "";
    let badge = `<span class="badge badge-ok">${p.stock} left</span>`;
    if (p.stock === 0) badge = `<span class="badge badge-danger">Out of stock</span>`;
    else if (p.is_low_stock) badge = `<span class="badge badge-warn">${p.stock} left</span>`;

    return `
      <div class="product-tile ${disabled}" onclick="addToCart('${p.sku}')">
        <div>
          <div class="tile-top">
            <span class="tile-sku">${p.sku}</span>
            <span class="tile-cat">${p.category}</span>
          </div>
          <div class="tile-name" style="margin-top:4px;">${p.name}</div>
        </div>
        <div class="tile-footer">
          <span class="tile-price">${peso(p.unit_price)}</span>
          ${badge}
        </div>
      </div>
    `;
  }).join("");
}

window.addToCart = (sku) => {
  const prod = catalog.find((p) => p.sku === sku);
  if (!prod || prod.stock <= 0) return;

  const existing = cart.find((c) => c.sku === sku);
  if (existing) {
    if (existing.quantity >= prod.stock) {
      showToast(`Only ${prod.stock} units of ${prod.name} available in stock.`, true);
      return;
    }
    existing.quantity += 1;
  } else {
    cart.push({ sku: prod.sku, name: prod.name, unit_price: prod.unit_price, stock: prod.stock, quantity: 1 });
  }
  renderCart();
};

window.updateQty = (sku, delta) => {
  const idx = cart.findIndex((c) => c.sku === sku);
  if (idx === -1) return;
  const item = cart[idx];
  const next = item.quantity + delta;
  if (next <= 0) {
    cart.splice(idx, 1);
  } else if (next > item.stock) {
    showToast(`Max available stock reached (${item.stock}).`, true);
    return;
  } else {
    item.quantity = next;
  }
  renderCart();
};

function renderCart() {
  const container = document.getElementById("cart-items");
  const totalQty = cart.reduce((acc, i) => acc + i.quantity, 0);
  document.getElementById("cart-count").textContent = `(${totalQty} ${totalQty === 1 ? "item" : "items"})`;
  if (!cart.length) {
    container.innerHTML = `<div class="cart-empty">Select items on the left to start an order.</div>`;
  } else {
    container.innerHTML = cart.map((item) => `
      <div class="cart-row">
        <div>
          <div class="cart-item-name">${item.name}</div>
          <div class="cart-item-sub">${item.sku} · ${peso(item.unit_price)}</div>
        </div>
        <div class="qty-controls">
          <button class="qty-btn" onclick="updateQty('${item.sku}', -1)">-</button>
          <span class="num"><strong>${item.quantity}</strong></span>
          <button class="qty-btn" onclick="updateQty('${item.sku}', 1)">+</button>
        </div>
        <div class="num" style="font-weight:700;min-width:72px;text-align:right;">
          ${peso(item.unit_price * item.quantity)}
        </div>
      </div>
    `).join("");
  }
  recalculateTotals();
}

window.setQuickCash = (val) => {
  const subtotal = cart.reduce((acc, i) => acc + i.unit_price * i.quantity, 0);
  const discount = Math.min(Number(document.getElementById("discount-input").value || 0), subtotal);
  const total = Math.max(0, subtotal - discount);
  document.getElementById("payment-method").value = "Cash";
  document.getElementById("tendered-input").value = (val === "exact" ? total : val).toFixed(2);
  recalculateTotals();
};

function recalculateTotals() {
  const subtotal = cart.reduce((acc, i) => acc + i.unit_price * i.quantity, 0);
  const discount = Math.min(Number(document.getElementById("discount-input").value || 0), subtotal);
  const total = Math.max(0, subtotal - discount);
  const method = document.getElementById("payment-method").value;
  const tenderedInput = document.getElementById("tendered-input");
  const quickCashRow = document.getElementById("quick-cash-row");

  if (method !== "Cash") {
    tenderedInput.value = total.toFixed(2);
    tenderedInput.readOnly = true;
    quickCashRow.classList.add("hidden");
  } else {
    tenderedInput.readOnly = false;
    quickCashRow.classList.remove("hidden");
  }

  const tendered = Number(tenderedInput.value || 0);
  const change = Math.max(0, tendered - total);

  document.getElementById("lbl-subtotal").textContent = peso(subtotal);
  document.getElementById("lbl-discount").textContent = peso(discount);
  document.getElementById("lbl-total").textContent = peso(total);
  document.getElementById("lbl-change").textContent = peso(change);
  document.getElementById("checkout-btn").textContent = `Charge ${peso(total)}`;
}

document.getElementById("discount-input").addEventListener("input", recalculateTotals);
document.getElementById("tendered-input").addEventListener("input", recalculateTotals);
document.getElementById("payment-method").addEventListener("change", recalculateTotals);

document.getElementById("clear-cart-btn").addEventListener("click", () => {
  cart = [];
  document.getElementById("discount-input").value = "0";
  document.getElementById("tendered-input").value = "0";
  renderCart();
});

document.getElementById("checkout-btn").addEventListener("click", async () => {
  if (!cart.length) {
    showToast("Cart is empty.", true);
    return;
  }
  try {
    const res = await fetchJSON("/api/sales", {
      method: "POST",
      body: JSON.stringify({
        cashier_name: document.getElementById("cashier-name").value || "Cashier 1",
        payment_method: document.getElementById("payment-method").value,
        discount: Number(document.getElementById("discount-input").value || 0),
        amount_tendered: Number(document.getElementById("tendered-input").value || 0),
        items: cart.map((c) => ({ sku: c.sku, quantity: c.quantity })),
      }),
    });
    cart = [];
    document.getElementById("discount-input").value = "0";
    document.getElementById("tendered-input").value = "0";
    renderCart();
    await loadCatalog();
    showReceipt(res.sale, res.low_stock_alerts || []);
  } catch (err) {
    showToast(err.message, true);
  }
});

function showReceipt(sale, alerts = []) {
  const lines = sale.items.map((i) =>
    `<div style="display:flex;justify-content:space-between;"><span>${i.quantity}x ${i.product_name}</span><span>${peso(i.line_total)}</span></div>`
  ).join("");

  document.getElementById("receipt-content").innerHTML = `
    <div style="text-align:center;margin-bottom:8px;">
      <strong>METROMART RETAIL</strong><br/>
      <span>Receipt: ${sale.receipt_no}</span><br/>
      <span>${sale.created_at.replace("T", " ").replace("+00:00", " UTC")}</span><br/>
      <span>Cashier: ${sale.cashier_name} · ${sale.payment_method}</span>
    </div>
    <hr style="border:none;border-top:1px dashed #cbd5e1;margin:8px 0;" />
    ${lines}
    <hr style="border:none;border-top:1px dashed #cbd5e1;margin:8px 0;" />
    <div style="display:flex;justify-content:space-between;"><span>Subtotal</span><span>${peso(sale.subtotal)}</span></div>
    <div style="display:flex;justify-content:space-between;"><span>Discount</span><span>${peso(sale.discount)}</span></div>
    <div style="display:flex;justify-content:space-between;font-weight:700;"><span>TOTAL</span><span>${peso(sale.total)}</span></div>
    <div style="display:flex;justify-content:space-between;"><span>Tendered</span><span>${peso(sale.amount_tendered)}</span></div>
    <div style="display:flex;justify-content:space-between;"><span>Change</span><span>${peso(sale.change_due)}</span></div>
  `;

  const alertsEl = document.getElementById("receipt-alerts");
  if (alerts.length) {
    alertsEl.innerHTML = `<div class="alert-banner"><strong>Low Stock Alert from Inventory:</strong><br/>` +
      alerts.map((a) => `• ${a.name} (${a.sku}) — ${a.stock} remaining (reorder at ${a.reorder_level})`).join("<br/>") +
      `</div>`;
  } else {
    alertsEl.innerHTML = "";
  }

  document.getElementById("receipt-modal").classList.remove("hidden");
}

document.getElementById("close-receipt-btn").addEventListener("click", () => {
  document.getElementById("receipt-modal").classList.add("hidden");
});

async function loadHistory() {
  const [summary, salesData] = await Promise.all([
    fetchJSON("/api/sales/summary"),
    fetchJSON("/api/sales?limit=50"),
  ]);
  document.getElementById("kpi-orders").textContent = summary.completed_orders;
  document.getElementById("kpi-revenue").textContent = peso(summary.total_revenue);
  document.getElementById("kpi-items").textContent = summary.items_sold;
  document.getElementById("kpi-discounts").textContent = peso(summary.total_discounts);

  const tbody = document.getElementById("sales-tbody");
  if (!salesData.sales.length) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:#64748b;">No transactions recorded yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = salesData.sales.map((s) => {
    const badge = s.status === "COMPLETED"
      ? `<span class="badge badge-ok">COMPLETED</span>`
      : `<span class="badge badge-danger">VOIDED</span>`;
    const voidBtn = s.status === "COMPLETED"
      ? `<button class="btn btn-danger btn-sm" onclick="voidSale(${s.id}, '${s.receipt_no}')">Void</button>`
      : "";
    return `
      <tr>
        <td><strong>${s.receipt_no}</strong></td>
        <td class="num">${s.created_at.replace("T", " ").replace("+00:00", "")}</td>
        <td>${s.cashier_name}</td>
        <td>${s.payment_method}</td>
        <td class="right num"><strong>${peso(s.total)}</strong></td>
        <td>${badge}</td>
        <td>
          <div style="display:flex;gap:6px;justify-content:flex-end;">
            <button class="btn btn-secondary btn-sm" onclick='viewSale(${JSON.stringify(s)})'>Receipt</button>
            ${voidBtn}
          </div>
        </td>
      </tr>
    `;
  }).join("");
}

window.viewSale = (sale) => showReceipt(sale, []);

window.voidSale = async (id, receiptNo) => {
  if (!confirm(`Void ${receiptNo} and restore stock back to Inventory?`)) return;
  try {
    await fetchJSON(`/api/sales/${id}/void`, { method: "POST" });
    showToast(`Receipt ${receiptNo} voided and stock restored.`);
    await Promise.all([loadHistory(), loadCatalog()]);
  } catch (err) {
    showToast(err.message, true);
  }
};

// Tabs
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const target = btn.dataset.tab;
    document.getElementById("tab-register").classList.toggle("hidden", target !== "register");
    document.getElementById("tab-history").classList.toggle("hidden", target !== "history");
    if (target === "history") loadHistory();
  });
});

document.getElementById("catalog-search").addEventListener("input", loadCatalog);
document.getElementById("catalog-category").addEventListener("change", loadCatalog);
document.getElementById("sync-catalog-btn").addEventListener("click", () => {
  checkHealth();
  loadCatalog();
});
document.getElementById("refresh-sales-btn").addEventListener("click", loadHistory);

checkHealth();
loadCatalog();
setInterval(checkHealth, 8000);
