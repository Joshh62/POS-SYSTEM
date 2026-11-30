import axios from "axios";
import { cacheProducts, getCachedProducts } from "../utils/offlineQueue";

const BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

const api = axios.create({
  baseURL: BASE_URL,
  headers: { "Content-Type": "application/json" },
  timeout: 35000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem("token");
      localStorage.removeItem("user");
      window.location.href = "/";
    }
    return Promise.reject(error);
  }
);

// ── Active branch helper ──────────────────────────────────────────────────────
export const getActiveBranchParam = () => {
  try {
    const id = localStorage.getItem("activeBranchId");
    return id ? { branch_id: parseInt(id) } : {};
  } catch { return {}; }
};

export const getActiveBusinessParam = () => {
  try {
    const id = localStorage.getItem("activeBusinessId");
    return id ? { business_id: parseInt(id) } : {};
  } catch { return {}; }
};

const withRetry = async (fn, retries = 1, delayMs = 2000) => {
  try {
    return await fn();
  } catch (err) {
    if (retries > 0 && !err.response) {
      await new Promise(r => setTimeout(r, delayMs));
      return withRetry(fn, retries - 1, delayMs);
    }
    throw err;
  }
};

// ── AUTH ──────────────────────────────────────────────────────────────────────
export const login = async (username, password) => {
  const res = await api.post("/auth/login", { username, password });
  return res.data;
};

export const register = async (userData) => (await api.post("/auth/register", userData)).data;

export const getPlanInfo = async () => (await api.get("/auth/plan-info")).data;

export const changePassword = async (currentPassword, newPassword) => (
  await api.patch("/auth/change-password", {
    current_password: currentPassword,
    new_password:     newPassword,
  })
).data;

// ── PRODUCTS ──────────────────────────────────────────────────────────────────
export const getProducts = async (page = 1, limit = 20, search = "", businessId = null) => {
  const businessParam = businessId ? { business_id: businessId } : getActiveBusinessParam();
  const params = { page, limit, ...businessParam };
  if (search) params.search = search;
 
  return withRetry(async () => {
    try {
      const result = await api.get("/products/", { params }).then(r => r.data);
 
      // Cache the first page (no search) for offline use
      // Only cache full unfiltered product list — not search results
      if (page === 1 && !search && result?.data) {
        cacheProducts(result.data, businessId);
      }
 
      return result;
    } catch (err) {
      // If offline and we have a cache, return cached data
      if (!navigator.onLine || !err.response) {
        const cached = getCachedProducts(businessId);
        if (cached) {
          console.log("[api] Returning cached products (offline)");
          return {
            total: cached.length,
            page:  1,
            limit: cached.length,
            data:  cached,
            offline: true,
          };
        }
      }
      throw err;
    }
  });
};

export const getProductByBarcode = async (barcode) =>
  (await api.get(`/products/barcode/${barcode}`, { params: getActiveBusinessParam() })).data;

export const createProduct = async (data) => (await api.post("/products/", data)).data;

export const updateProduct = async (id, data) => (await api.put(`/products/${id}`, data)).data;

// ── CATEGORIES ────────────────────────────────────────────────────────────────
export const getCategories  = async () => (await api.get("/categories/", { params: getActiveBusinessParam() })).data;
export const createCategory = async (data) => (await api.post("/categories/", data)).data;

// ── SALES ─────────────────────────────────────────────────────────────────────
export const createSale    = async (data) => (await api.post("/sales/", data)).data;
export const getReceipt    = async (id)   => (await api.get(`/sales/${id}/receipt`)).data;
export const refundSale    = async (id, reason) =>
  (await api.post(`/sales/${id}/refund`, null, { params: { reason } })).data;
export const getInvoiceUrl = (saleId) => `${BASE_URL}/sales/${saleId}/invoice`;

// ── CUSTOMERS ─────────────────────────────────────────────────────────────────
export const getCustomers     = async () => (await api.get("/customers/")).data;
export const createCustomer   = async (data) => (await api.post("/customers/", data)).data;
export const getCustomerSales = async (id) => (await api.get(`/customers/${id}/sales`)).data;

// ── INVENTORY ─────────────────────────────────────────────────────────────────
export const getInventory = async (branchId = null, options = {}) => {
  const params = { ...getActiveBranchParam(), ...options };
  if (branchId) params.branch_id = branchId;
  return (await api.get("/inventory/", { params })).data;
};
export const restockProduct     = async (data) => (await api.post("/inventory/restock", data)).data;
export const updateReorderLevel = async (data) => (await api.patch("/inventory/reorder-level", data)).data;
export const getExpiringBatches = async () => (await api.get("/inventory/expiring", { params: getActiveBranchParam() })).data;
export const getProductBatches  = async (productId) => (await api.get(`/inventory/batches/${productId}`, { params: getActiveBranchParam() })).data;
export const getLowStock        = async (threshold = 5) => {
  const params = { threshold, ...getActiveBranchParam() };
  return (await api.get("/reports/low-stock", { params })).data;
};

// ── SUPPLIERS ─────────────────────────────────────────────────────────────────
export const getSuppliers   = async () => (await api.get("/suppliers/")).data;
export const createSupplier = async (data) => (await api.post("/suppliers/", data)).data;

// ── PURCHASE ORDERS ───────────────────────────────────────────────────────────
export const getPurchaseOrders    = async () => (await api.get("/purchases/")).data;
export const createPurchaseOrder  = async (data) => (await api.post("/purchases/", data)).data;
export const receivePurchaseOrder = async (id) => (await api.post(`/purchases/${id}/receive`)).data;

// ── REPORTS ───────────────────────────────────────────────────────────────────
export const getDashboard      = async () => (await api.get("/reports/dashboard",        { params: getActiveBranchParam() })).data;
export const getDailyDashboard = async () => (await api.get("/reports/daily-dashboard",  { params: getActiveBranchParam() })).data;
export const getTopProducts    = async () => (await api.get("/reports/top-products",     { params: getActiveBranchParam() })).data;
export const getSalesSummary   = async () => (await api.get("/reports/sales-summary",    { params: getActiveBranchParam() })).data;
export const getSalesByCashier = async () => (await api.get("/reports/sales-by-cashier", { params: getActiveBranchParam() })).data;
export const getProfitReport   = async () => (await api.get("/reports/profit",           { params: getActiveBranchParam() })).data;
export const getStockValuation = async () => (await api.get("/reports/stock-valuation",  { params: getActiveBranchParam() })).data;
export const getAuditLogs      = async () => (await api.get("/reports/audit-logs")).data;

export default api;

// ── EXPENSES ──────────────────────────────────────────────────────────────────
export const getExpenses = async (params = {}) =>
  (await api.get("/expenses/", { params })).data;

export const getExpenseSummary = async (params = {}) =>
  (await api.get("/expenses/summary", { params })).data;

export const createExpense = async (data) =>
  (await api.post("/expenses/", data)).data;

export const deleteExpense = async (id, reason) =>
  (await api.delete(`/expenses/${id}`, { params: { reason } })).data;

export const getExpenseCategories = async () =>
  (await api.get("/expenses/categories")).data;


// ── DEBTS ─────────────────────────────────────────────────────────────────────
export const getDebts          = async (params = {}) => (await api.get("/debts/",        { params })).data;
export const getDebtSummary    = async (params = {}) => (await api.get("/debts/summary", { params })).data;
export const createDebt        = async (data)        => (await api.post("/debts/", data)).data;
export const recordDebtPayment = async (id, data)    => (await api.post(`/debts/${id}/payments`, data)).data;
export const getDebtPayments   = async (id)          => (await api.get(`/debts/${id}/payments`)).data;
export const writeOffDebt      = async (id)          => (await api.patch(`/debts/${id}/write-off`)).data;
export const searchDebtCustomers = async (q)         => (await api.get("/debts/customers/search", { params: { q } })).data;


// ── ANALYTICS ────────────────────────────────────────────────────────────────
export const getAnalyticsOverview   = async (params = {}) => (await api.get("/analytics/overview",         { params })).data;
export const getRevenueTrend        = async (params = {}) => (await api.get("/analytics/revenue-trend",    { params })).data;
export const getPeakTimes           = async (params = {}) => (await api.get("/analytics/peak-times",       { params })).data;
export const getProductAnalytics    = async (params = {}) => (await api.get("/analytics/products",         { params })).data;
export const getPaymentBreakdown    = async (params = {}) => (await api.get("/analytics/payment-methods",  { params })).data;
export const getCustomerAnalytics   = async (params = {}) => (await api.get("/analytics/customers",        { params })).data;
export const getInventoryHealth     = async (params = {}) => (await api.get("/analytics/inventory-health", { params })).data;
export const getCashierPerformance  = async (params = {}) => (await api.get("/analytics/cashiers",         { params })).data;
