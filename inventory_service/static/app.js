const peso = (val) => `₱${Number(val).toLocaleString("en-PH", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

function showToast(msg, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = isError ? "toast error" : "toast";
  setTimeout(() => el.classList.add("hidden"), 3000);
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

async function loadSummary() {
  const s = await fetchJSON("/api/summary");
  document.getElementById("kpi-skus").textContent = s.total_skus;
  document.getElementById("kpi-units").textContent = s.total_units;
  document.getElementById("kpi-value").textContent = peso(s.total_value);
  const lowEl = document.getElementById("kpi-low");
  const totalAlerts = s.low_stock_count + s.out_of_stock_count;
  lowEl.textContent = totalAlerts;
  lowEl.className = s.out_of_stock_count > 0 ? "kpi-value danger" : totalAlerts > 0 ? "kpi-value warn" : "kpi-value";
}

async function loadProducts() {
  const search = document.getElementById("search-input").value;
  const category = document.getElementById("category-select").value;
  const lowOnly = document.getElementById("low-stock-toggle").checked;
  const params = new URLSearchParams({ search, category, low_stock_only: String(lowOnly) });
  const data = await fetchJSON(`/api/products?${params}`);

  const catSelect = document.getElementById("category-select");
  const currentCat = catSelect.value;
  catSelect.innerHTML = `<option value="all">All Categories</option>` +
    data.categories.map((c) => `<option value="${c}">${c}</option>`).join("");
  if (data.categories.includes(currentCat)) catSelect.value = currentCat;

  const tbody = document.getElementById("products-tbody");
  if (!data.products.length) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;color:#64748b;">No matching products found.</td></tr>`;
    return;
  }

  tbody.innerHTML = data.products.map((p) => {
    let badge = `<span class="badge badge-ok">In Stock</span>`;
    if (!p.is_active) badge = `<span class="badge badge-muted">Inactive</span>`;
    else if (p.is_out_of_stock) badge = `<span class="badge badge-danger">Out of Stock</span>`;
    else if (p.is_low_stock) badge = `<span class="badge badge-warn">Low Stock</span>`;

    return `
      <tr>
        <td><span class="sku-tag">${p.sku}</span></td>
        <td><strong>${p.name}</strong></td>
        <td>${p.category}</td>
        <td class="right num">${peso(p.unit_price)}</td>
        <td class="right num"><strong>${p.stock}</strong></td>
        <td class="right num">${p.reorder_level}</td>
        <td>${badge}</td>
        <td>
          <div class="actions-cell">
            <button class="btn btn-primary btn-sm" onclick="openRestock(${p.id}, '${p.name.replace(/'/g, "\\'")}')">+ Restock</button>
            <button class="btn btn-secondary btn-sm" onclick='openEdit(${JSON.stringify(p)})'>Edit</button>
          </div>
        </td>
      </tr>
    `;
  }).join("");
}

async function loadMovements() {
  const data = await fetchJSON("/api/movements?limit=60");
  const tbody = document.getElementById("movements-tbody");
  if (!data.movements.length) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;color:#64748b;">No stock movements yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = data.movements.map((m) => {
    const sign = m.change_qty > 0 ? `+${m.change_qty}` : `${m.change_qty}`;
    const color = m.change_qty > 0 ? "#15803d" : "#b91c1c";
    return `
      <tr>
        <td class="num">${m.created_at.replace("T", " ").replace("+00:00", "")}</td>
        <td><span class="badge badge-muted">${m.movement_type}</span></td>
        <td><span class="sku-tag">${m.sku}</span></td>
        <td>${m.product_name}</td>
        <td class="right num" style="color:${color};font-weight:700;">${sign}</td>
        <td class="right num">${m.previous_stock} → ${m.new_stock}</td>
        <td>${m.reference_id || "-"}</td>
        <td>${m.note || "-"}</td>
      </tr>
    `;
  }).join("");
}

async function refreshAll() {
  await Promise.all([loadSummary(), loadProducts(), loadMovements()]);
}

// Tabs
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const target = btn.dataset.tab;
    document.getElementById("tab-products").classList.toggle("hidden", target !== "products");
    document.getElementById("tab-movements").classList.toggle("hidden", target !== "movements");
    if (target === "movements") loadMovements();
  });
});

// Filters
document.getElementById("search-input").addEventListener("input", loadProducts);
document.getElementById("category-select").addEventListener("change", loadProducts);
document.getElementById("low-stock-toggle").addEventListener("change", loadProducts);
document.getElementById("refresh-btn").addEventListener("click", refreshAll);
document.getElementById("refresh-movements-btn").addEventListener("click", loadMovements);

// Product Modal
const prodModal = document.getElementById("product-modal");
document.getElementById("add-product-btn").addEventListener("click", () => {
  document.getElementById("product-modal-title").textContent = "Add New Product";
  document.getElementById("edit-product-id").value = "";
  document.getElementById("product-form").reset();
  document.getElementById("prod-sku").disabled = false;
  document.getElementById("stock-group").classList.remove("hidden");
  document.getElementById("prod-stock").required = true;
  prodModal.classList.remove("hidden");
});

window.openEdit = (p) => {
  document.getElementById("product-modal-title").textContent = `Edit ${p.sku}`;
  document.getElementById("edit-product-id").value = p.id;
  document.getElementById("prod-sku").value = p.sku;
  document.getElementById("prod-sku").disabled = true;
  document.getElementById("prod-category").value = p.category;
  document.getElementById("prod-name").value = p.name;
  document.getElementById("prod-price").value = p.unit_price;
  document.getElementById("prod-reorder").value = p.reorder_level;
  document.getElementById("stock-group").classList.add("hidden");
  document.getElementById("prod-stock").required = false;
  prodModal.classList.remove("hidden");
};

document.getElementById("cancel-product-modal").addEventListener("click", () => prodModal.classList.add("hidden"));

document.getElementById("product-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("edit-product-id").value;
  try {
    if (!id) {
      await fetchJSON("/api/products", {
        method: "POST",
        body: JSON.stringify({
          sku: document.getElementById("prod-sku").value,
          category: document.getElementById("prod-category").value,
          name: document.getElementById("prod-name").value,
          unit_price: Number(document.getElementById("prod-price").value),
          stock: Number(document.getElementById("prod-stock").value),
          reorder_level: Number(document.getElementById("prod-reorder").value),
        }),
      });
      showToast("Product added to catalog.");
    } else {
      await fetchJSON(`/api/products/${id}`, {
        method: "PUT",
        body: JSON.stringify({
          category: document.getElementById("prod-category").value,
          name: document.getElementById("prod-name").value,
          unit_price: Number(document.getElementById("prod-price").value),
          reorder_level: Number(document.getElementById("prod-reorder").value),
        }),
      });
      showToast("Product updated.");
    }
    prodModal.classList.add("hidden");
    await refreshAll();
  } catch (err) {
    showToast(err.message, true);
  }
});

// Restock Modal
const restockModal = document.getElementById("restock-modal");
window.openRestock = (id, name) => {
  document.getElementById("restock-title").textContent = `Restock: ${name}`;
  document.getElementById("restock-product-id").value = id;
  document.getElementById("restock-qty").value = 10;
  document.getElementById("restock-note").value = "Supplier delivery";
  restockModal.classList.remove("hidden");
};

document.getElementById("cancel-restock-modal").addEventListener("click", () => restockModal.classList.add("hidden"));

document.getElementById("restock-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("restock-product-id").value;
  try {
    await fetchJSON(`/api/products/${id}/restock`, {
      method: "POST",
      body: JSON.stringify({
        quantity: Number(document.getElementById("restock-qty").value),
        note: document.getElementById("restock-note").value,
      }),
    });
    restockModal.classList.add("hidden");
    showToast("Stock replenished.");
    await refreshAll();
  } catch (err) {
    showToast(err.message, true);
  }
});

refreshAll();
setInterval(refreshAll, 8000);
