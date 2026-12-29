import type {
  DebtResponse, ExpenseSummary, InsuranceRecord, LostDays, PaymentRecord,
  PersonalExpense, ReturnRecord, ServiceRecord, TeamMember, TyreRecord, Vehicle, AssetRecord, FormerDriverArchive,
} from "./types";

// Base URL ya backend. Inachukuliwa kutoka VITE_API_URL wakati wa build.
const API_BASE = ((import.meta as unknown as { env?: { VITE_API_URL?: string } }).env?.VITE_API_URL ?? "").replace(/\/$/, "");

export class NetworkError extends Error {
  detail: string;
  constructor(detail = "") {
    super("Hakuna mtandao. Angalia muunganisho wako kisha jaribu tena.");
    this.name = "NetworkError";
    this.detail = detail;
  }
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export const isNetworkError = (e: unknown): boolean => e instanceof NetworkError;

const GET_TIMEOUT_MS = 30000;
const POST_TIMEOUT_MS = 45000;
const _fetch = window.fetch.bind(window);

// Global indicator for backend/database requests. A short delay avoids flashing on fast responses.
let activeRequests = 0;
let activeWrites = 0;
let loadingTimer: ReturnType<typeof setTimeout> | undefined;
let loadingElement: HTMLDivElement | null = null;

function updateLoadingIndicator() {
  if (!loadingElement) {
    loadingElement = document.createElement("div");
    loadingElement.className = "api-loading-indicator";
    loadingElement.setAttribute("role", "status");
    loadingElement.setAttribute("aria-live", "polite");
    loadingElement.innerHTML = '<span class="api-loading-spinner" aria-hidden="true"></span><span class="api-loading-text">Inatafuta taarifa...</span>';
    document.body.appendChild(loadingElement);
  }
  const label = loadingElement.querySelector(".api-loading-text");
  if (label) label.textContent = activeWrites > 0 ? "Inahifadhi taarifa..." : "Inatafuta taarifa...";
  loadingElement.classList.toggle("is-visible", activeRequests > 0);
}

function beginApiLoading(isWrite: boolean) {
  activeRequests += 1;
  if (isWrite) activeWrites += 1;
  if (loadingTimer) clearTimeout(loadingTimer);
  loadingTimer = setTimeout(() => {
    if (activeRequests > 0) updateLoadingIndicator();
  }, 220);
}

function endApiLoading(isWrite: boolean) {
  activeRequests = Math.max(0, activeRequests - 1);
  if (isWrite) activeWrites = Math.max(0, activeWrites - 1);
  if (activeRequests === 0) {
    if (loadingTimer) clearTimeout(loadingTimer);
    loadingTimer = undefined;
    if (loadingElement) loadingElement.classList.remove("is-visible");
    return;
  }
  updateLoadingIndicator();
}

window.fetch = async (input, init) => {
  const method = (init?.method ?? (input instanceof Request ? input.method : "GET")).toUpperCase();
  const isSafe = method === "GET" || method === "HEAD";
  const isWrite = !isSafe;
  const attempts = isSafe ? 3 : 1;
  const timeoutMs = isSafe ? GET_TIMEOUT_MS : POST_TIMEOUT_MS;

  beginApiLoading(isWrite);
  try {
    let lastErr: unknown = null;
    for (let i = 0; i < attempts; i++) {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), timeoutMs);
      try {
        return await _fetch(input, { ...init, signal: ctrl.signal });
      } catch (err) {
        lastErr = err;
        if (i < attempts - 1) await new Promise((resolve) => setTimeout(resolve, 1000 * (i + 1)));
      } finally {
        clearTimeout(timer);
      }
    }
    throw new NetworkError(lastErr instanceof Error ? `${lastErr.name}: ${lastErr.message}` : String(lastErr));
  } finally {
    endApiLoading(isWrite);
  }
};

const TOKEN_KEY = "adybajaj_token";
const REFRESH_KEY = "usafiri360_refresh_token";
const DEVICE_KEY = "usafiri360_device_id";
export function getToken(): string | null { return localStorage.getItem(TOKEN_KEY); }
export function getRefreshToken(): string | null { return localStorage.getItem(REFRESH_KEY); }
function deviceId(): string {
  let id = localStorage.getItem(DEVICE_KEY);
  if (!id) {
    id = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `u360-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    localStorage.setItem(DEVICE_KEY, id);
  }
  return id;
}
function deviceHeaders(): Record<string, string> {
  const ua = navigator.userAgent || "Kifaa hiki";
  return { "X-Device-ID": deviceId(), "X-Device-Name": ua.slice(0, 120) };
}
function saveCredentials(data: { token: string; refresh_token?: string }): void {
  localStorage.setItem(TOKEN_KEY, data.token);
  if (data.refresh_token) localStorage.setItem(REFRESH_KEY, data.refresh_token);
}
export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
  clearApiCache();
}
let refreshPromise: Promise<boolean> | null = null;
function rotateSession(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;
  const current = (async (): Promise<boolean> => {
    const refresh = getRefreshToken();
    if (!refresh) return false;
    let response: Response;
    try {
      response = await _fetch(`${API_BASE}/api/auth/refresh/`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders() },
        body: JSON.stringify({ refresh_token: refresh }),
      });
    } catch (err) {
      throw new NetworkError(err instanceof Error ? err.message : String(err));
    }
    if (response.status === 401 || response.status === 403) return false;
    if (!response.ok) throw new NetworkError(`Seva haikuweza kuhuisha session (${response.status}). Jaribu tena.`);
    const data = await response.json() as { token: string; refresh_token: string };
    saveCredentials(data);
    clearApiCache();
    return true;
  })();
  refreshPromise = current;
  return current.finally(() => { if (refreshPromise === current) refreshPromise = null; });
}

// ---- Cache ya GET (haraka kwenye kubadili tabs) ----
// Data ya GET inahifadhiwa kwa muda mfupi. Ombi lile lile likiwa linaendelea, linashirikishwa badala ya kutumwa mara mbili.
// Kila ombi la POST/PATCH/DELETE linafuta cache, kwa hiyo data haibaki ya zamani baada ya mabadiliko.
const GET_TTL_MS = 30_000;
const GET_CACHE = new Map<string, { data: unknown; at: number }>();
const INFLIGHT = new Map<string, Promise<unknown>>();
export function clearApiCache(): void { GET_CACHE.clear(); INFLIGHT.clear(); }

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  if (method !== "GET") {
    try { return await requestRaw<T>(path, init); }
    finally { clearApiCache(); }
  }
  const hit = GET_CACHE.get(path);
  if (hit && Date.now() - hit.at < GET_TTL_MS) return hit.data as T;
  const pending = INFLIGHT.get(path);
  if (pending) return pending as Promise<T>;
  const p = requestRaw<T>(path, init)
    .then((data) => { GET_CACHE.set(path, { data, at: Date.now() }); return data; })
    .finally(() => { INFLIGHT.delete(path); });
  INFLIGHT.set(path, p);
  return p;
}

export function extractErrorMessage(body: string): string {
  try {
    const data = JSON.parse(body);
    if (typeof data === "string") return data;
    if (data && typeof data === "object") {
      if (typeof data.detail === "string") return data.detail;
      const first = Object.values(data).flat()[0];
      if (typeof first === "string") return first;
    }
  } catch { /* si JSON, rudisha maandishi yenyewe */ }
  return body;
}

async function requestRaw<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...deviceHeaders(),
  };
  const token = getToken();
  if (token) headers["Authorization"] = `Token ${token}`;

  const send = (auth?: string | null) => fetch(`${API_BASE}/api${path}`, {
    ...init,
    headers: {
      ...headers,
      ...(auth ? { Authorization: `Token ${auth}` } : {}),
      ...(init.headers as Record<string, string>),
    },
  });

  let res = await send(token);
  const canRefresh = res.status === 401 && getRefreshToken() !== null &&
    !["/auth/token/", "/auth/google/", "/auth/register/", "/auth/refresh/"].includes(path);
  if (canRefresh) {
    try {
      if (await rotateSession()) res = await send(getToken());
      else clearToken();
    } catch (err) {
      if (err instanceof NetworkError) throw err;
      clearToken();
    }
  }

  if (res.status === 401) {
    clearToken();
    throw new ApiError("Umetoka kwenye akaunti. Ingia tena.", 401);
  }
  if (!res.ok) {
    let errorMessage = `Hitilafu ${res.status}`;
    try {
      const body = await res.text();
      if (body) errorMessage = extractErrorMessage(body);
    } catch(e) {}
    if (res.status === 504 || res.status === 502) errorMessage = "Seva inachelewa kujibu. Jaribu tena.";
    throw new ApiError(errorMessage, res.status);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function login(username: string, password: string): Promise<void> {
  const maxAttempts = 3;
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      const data = await request<{ token: string; refresh_token: string }>("/auth/token/", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      saveCredentials(data);
      return;
    } catch (err) {
      if (!(err instanceof NetworkError) || attempt === maxAttempts) throw err;
      await new Promise((resolve) => setTimeout(resolve, attempt * 1000));
    }
  }
}

// Sehemu zilizobaki zinaendelea kama zilivyo...
export const listVehicles = () => request<Vehicle[]>("/vehicles/");
export const getDebt = (vehicleId: number, month: string) => request<DebtResponse>(`/vehicles/${vehicleId}/debt/?month=${month}`);
export type DebtBundle = DebtResponse & { vehicle_id: number };
export const getDebtSummaries = (month: string) => request<DebtBundle[]>(`/vehicles/debt-summaries/?month=${month}`);
export const setCarry = (vehicleId: number, month: string, carry: boolean) => request(`/vehicles/${vehicleId}/carry/`, { method: "POST", body: JSON.stringify({ month, carry }) });
export const listReturns = (vehicleId: number) => request<ReturnRecord[]>(`/returns/?vehicle=${vehicleId}`);
export const createReturn = (vehicleId: number, day: string, amount: number, isExcess: boolean) => request<ReturnRecord>("/returns/", { method: "POST", body: JSON.stringify({ vehicle: vehicleId, day, amount, is_excess: isExcess }) });
export const deleteReturn = (id: number) => request<void>(`/returns/${id}/`, { method: "DELETE" });
export type NewVehicleAssetDetails = {
  colour: string; engine_number: string; market_value: number | null;
  fleet_entry_date: string; fleet_exit_date: string | null;
  acquisition_date: string; acquisition_cost: number; residual_value: number;
  useful_life_months: number; depreciation_method: "straight_line" | "none";
};
export const createVehicle = (
  name: string, dailyTarget: number, workingDaysCount: number, vehicleType: string,
  asset: NewVehicleAssetDetails, capitalSource: "profit" | "loan" | "personal" | "external",
  profitInvestedAmount = 0,
) => request<Vehicle>("/vehicles/", { method: "POST", body: JSON.stringify({
  name, vehicle_type: vehicleType, daily_target: dailyTarget, working_days_count: workingDaysCount,
  ...asset, capital_source: capitalSource,
  profit_invested_amount: capitalSource === "profit" ? profitInvestedAmount : 0,
}) });
export const updateVehicle = (id: number, data: Partial<Vehicle>) => request<Vehicle>(`/vehicles/${id}/`, { method: "PATCH", body: JSON.stringify(data) });
export const listLostDays = (vehicleId: number) => request<LostDays[]>("/lost-days/").then((rows) => rows.filter((r) => r.vehicle === vehicleId));

export interface DriverDetails { email?: string; residence?: string; guarantor_name?: string; guarantor_phone?: string; reason?: string; }
export const changeDriver = (vehicleId: number, driverName: string, phone: string, fromDate: string, extra: DriverDetails = {}) => request("/driver-periods/", { method: "POST", body: JSON.stringify({ vehicle: vehicleId, driver_name: driverName, phone, from_date: fromDate, ...extra }) });
export const updateDriverPeriod = (periodId: number, data: Record<string, string>) => request(`/driver-periods/${periodId}/`, { method: "PATCH", body: JSON.stringify(data) });
export const addLostDays = (vehicleId: number, month: string, weekNumber: number, days: number) => request("/lost-days/", { method: "POST", body: JSON.stringify({ vehicle: vehicleId, month, week_number: weekNumber, days }) });
export const saveLostDays = (vehicleId: number, month: string, weekNumber: number, days: number, existingId?: number) => existingId ? request(`/lost-days/${existingId}/`, { method: "PATCH", body: JSON.stringify({ days }) }) : addLostDays(vehicleId, month, weekNumber, days);
export const addManualEntry = (vehicleId: number, kind: string, day: string, amount: number, note: string, driver_period?: number) => request("/manual-entries/", { method: "POST", body: JSON.stringify({ vehicle: vehicleId, kind, day, amount, note, ...(driver_period ? { driver_period } : {}) }) });
export const deleteVehicle = (id: number) => request<void>(`/vehicles/${id}/`, { method: "DELETE" });

export const listPayments = (vehicleId: number) => request<PaymentRecord[]>(`/payment-records/?vehicle=${vehicleId}`);
export const listServices = (vehicleId: number) => request<ServiceRecord[]>(`/service-records/?vehicle=${vehicleId}`);
export const listTyres = (vehicleId: number) => request<TyreRecord[]>(`/tyre-records/?vehicle=${vehicleId}`);
export const listInsurances = (vehicleId: number) => request<InsuranceRecord[]>(`/insurance-records/?vehicle=${vehicleId}`);
export const createPayment = (vehicleId: number, day: string, paymentType: string, amount: number, note: string, driverPeriod?: number) => request<PaymentRecord>("/payment-records/", { method: "POST", body: JSON.stringify({ vehicle: vehicleId, day, payment_type: paymentType, amount, note, ...(driverPeriod ? { driver_period: driverPeriod } : {}) }) });
export const createService = (vehicleId: number, body: { day: string; tool: string; count: number; unit_price: number; seller: string; note: string; is_paid?: boolean; }) => request<ServiceRecord>("/service-records/", { method: "POST", body: JSON.stringify({ vehicle: vehicleId, ...body }) });
export const updateTyre = (id: number, data: { retired_on?: string | null; tyre_number?: string; amount?: number; note?: string; }) => request<TyreRecord>(`/tyre-records/${id}/`, { method: "PATCH", body: JSON.stringify(data) });
export const updateService = (id: number, body: { day: string; tool: string; count: number; unit_price: number; seller: string; note: string; }) => request<ServiceRecord>(`/service-records/${id}/`, { method: "PATCH", body: JSON.stringify(body) });
export const createTyre = (vehicleId: number, day: string, tyreNumber: string, amount: number, note: string) => request<TyreRecord>("/tyre-records/", { method: "POST", body: JSON.stringify({ vehicle: vehicleId, day, tyre_number: tyreNumber, amount, note }) });
export const createInsurance = (vehicleId: number, day: string, insuranceType: string, amount: number, months: number, note: string) => request<InsuranceRecord>("/insurance-records/", { method: "POST", body: JSON.stringify({ vehicle: vehicleId, day, insurance_type: insuranceType, amount, months, note }) });
export const deleteRecord = (path: "payment-records" | "service-records" | "tyre-records" | "insurance-records", id: number) => request<void>(`/${path}/${id}/`, { method: "DELETE" });

export const listExpenses = (month: string) => request<PersonalExpense[]>(`/personal-expenses/?month=${month}`);
export const addExpense = (day: string, category: string, amount: number, note: string) => request<PersonalExpense>("/personal-expenses/", { method: "POST", body: JSON.stringify({ day, category, amount, note }) });
export const addMakato = (day: string, makatoType: string, transactionAmount: number, note: string) => request<PersonalExpense>("/personal-expenses/", { method: "POST", body: JSON.stringify({ day, category: "makato", makato_type: makatoType, transaction_amount: transactionAmount, note }) });
export const deleteExpense = (id: number) => request<void>(`/personal-expenses/${id}/`, { method: "DELETE" });
export const getExpenseSummary = (month: string) => request<ExpenseSummary>(`/expense-summary/?month=${month}`);

export interface BudgetPlan { id: number; month: string; scope: "business" | "personal"; category: string; amount: number; }
export const getBudgets = (month: string) => request<BudgetPlan[]>(`/budgets/?month=${month}`);
export const saveBudget = (month: string, scope: BudgetPlan["scope"], category: string, amount: number) =>
  request<BudgetPlan>("/budgets/", { method: "POST", body: JSON.stringify({ month, scope, category, amount }) });
export const deleteBudget = (month: string, scope: BudgetPlan["scope"], category: string) =>
  request<void>(`/budgets/?month=${month}&scope=${scope}&category=${category}`, { method: "DELETE" });

export interface ReportTotals { target: number; collected: number; excess: number; new_debt: number; debt_payments: number; expenses: number; lost_days: number; lost_amount: number; personal: number; outstanding: number; profit: number; }
export interface ReportMonth { month: string; target: number; collected: number; excess: number; new_debt: number; debt_payments: number; outstanding: number; expenses: number; lost_amount: number; lost_days: number; personal: number; profit: number; }
export interface ReportVehicle { id: number; name: string; type: string; driver: string; target: number; collected: number; excess: number; outstanding: number; new_debt: number; debt_payments: number; lost_days: number; lost_amount: number; service: number; expenses: number; profit: number; }
export interface ReportData { from: string; to: string; vehicle_id: number | null; totals: ReportTotals; series: ReportMonth[]; vehicles: ReportVehicle[]; }
export const getReport = (from: string, to: string, vehicleId: string) => request<ReportData>(`/reports/?from=${from}&to=${to}${vehicleId && vehicleId !== "ALL" ? `&vehicle=${vehicleId}` : ""}`);

export const listTeam = () => request<TeamMember[]>("/team/");
export const createTeamMember = (body: {
  username: string; password: string; role: "manager" | "driver"; phone: string; vehicles: number[];
  first_name?: string; middle_name?: string; last_name?: string; identity_type?: "nida" | "licence";
  identity_number?: string; residence?: string; has_family?: boolean; witness_name?: string;
  witness_phone?: string; witness_nida?: string; witness_residence?: string; manager_profile_id?: number;
}) => request("/team/", { method: "POST", body: JSON.stringify(body) });
export const deleteTeamMember = (id: number) => request<void>(`/team/${id}/`, { method: "DELETE" });

export interface MeProfile { username: string; email: string; role: string; business_owner: string; full_name: string; business_name: string; business_logo: string; phone: string; onboarding_complete: boolean; avatar: string; theme: "light" | "dark"; background: string; accent: string; vehicles: { id: number; name: string }[]; }
export const getMe = () => request<MeProfile>("/me/");
export const patchMe = (data: Partial<Pick<MeProfile, "full_name" | "business_name" | "business_logo" | "phone" | "email" | "avatar" | "theme" | "background" | "accent">>) => request<MeProfile>("/me/", { method: "PATCH", body: JSON.stringify(data) });

export interface Challenge { id: number; vehicle: number; vehicle_name: string; title: string; description: string; status: "open" | "resolved"; created_at: string; resolved_at: string | null; created_by_name: string; }
export const listChallenges = (status: string, vehicle: string) => { const q = [status !== "ALL" ? `status=${status}` : "", vehicle !== "ALL" ? `vehicle=${vehicle}` : ""].filter(Boolean).join("&"); return request<Challenge[]>(`/challenges/${q ? "?" + q : ""}`); };
export const createChallenge = (vehicle: number, title: string, description: string) => request<Challenge>("/challenges/", { method: "POST", body: JSON.stringify({ vehicle, title, description }) });
export const solveChallenge = (id: number) => request<Challenge>(`/challenges/${id}/solve/`, { method: "POST" });

export async function registerOwner(body: { full_name: string; business_name: string; business_logo?: string; phone: string; username: string; password: string; }): Promise<void> {
  const data = await request<{ token: string; refresh_token: string }>("/auth/register/", { method: "POST", body: JSON.stringify(body) });
  saveCredentials(data);
}

export async function completeBusinessSetup(body: { business_name: string; business_logo?: string; phone: string; }): Promise<void> {
  await request<MeProfile>("/me/", { method: "PATCH", body: JSON.stringify(body) });
}

// ---- Google sign-in ----
// Returns true when this is a newly created Owner account that needs business setup.
export async function loginWithGoogle(idToken: string): Promise<boolean> {
  const data = await request<{ token: string; refresh_token: string; needs_onboarding?: boolean }>("/auth/google/", {
    method: "POST",
    body: JSON.stringify({ id_token: idToken }),
  });
  saveCredentials(data);
  return Boolean(data.needs_onboarding);
}

export interface WeekPlan { week_number: number; start: string; end: string; active_days: number[]; manual_target: number | null; auto_target: number; target: number; lost_days: number; in_income_period: boolean; note?: string; }
export const getWeekPlan = (vehicleId: number, month: string) => request<{ month: string; weeks: WeekPlan[] }>(`/vehicles/${vehicleId}/week-plan/?month=${month}`);
export const saveWeekPlan = (vehicleId: number, body: { month: string; week_number: number; active_days?: number[] | null; target?: number | null; start_date?: string | null; end_date?: string | null; note?: string | null; }) => request<{ month: string; weeks: WeekPlan[] }>(`/vehicles/${vehicleId}/week-plan/`, { method: "POST", body: JSON.stringify(body) });


export interface MaintenanceSchedule {
  id: number; vehicle: number; vehicle_name: string; title: string; category: string;
  scheduled_date: string; repeat_type: "none" | "weekly" | "monthly" | "custom";
  repeat_interval: number; estimated_cost: number; actual_cost: number | null;
  mechanic: string; notes: string; status: "scheduled" | "in_progress" | "completed" | "cancelled";
  completed_date: string | null; service_record: number | null; created_at: string; updated_at: string;
}
export type MaintenanceInput = Pick<MaintenanceSchedule,
  "vehicle" | "title" | "category" | "scheduled_date" | "repeat_type" |
  "repeat_interval" | "estimated_cost" | "mechanic" | "notes">;
export const listMaintenance = (month?: string) =>
  request<MaintenanceSchedule[]>(`/maintenance/${month ? `?month=${encodeURIComponent(month)}` : ""}`);
export const createMaintenance = (body: MaintenanceInput) =>
  request<MaintenanceSchedule>("/maintenance/", { method: "POST", body: JSON.stringify(body) });
export const updateMaintenance = (id: number, body: Partial<MaintenanceInput>) =>
  request<MaintenanceSchedule>(`/maintenance/${id}/`, { method: "PATCH", body: JSON.stringify(body) });
export const startMaintenance = (id: number) =>
  request<MaintenanceSchedule>(`/maintenance/${id}/start/`, { method: "POST", body: JSON.stringify({}) });
export const completeMaintenance = (id: number, actual_cost: number, completed_date: string, create_service_record = false) =>
  request<MaintenanceSchedule>(`/maintenance/${id}/complete/`, { method: "POST", body: JSON.stringify({ actual_cost, completed_date, create_service_record }) });
export const cancelMaintenance = (id: number) =>
  request<MaintenanceSchedule>(`/maintenance/${id}/cancel/`, { method: "POST", body: JSON.stringify({}) });


export interface MaintenanceNotification {
  id: number; kind: "upcoming" | "due_today" | "overdue"; title: string; body: string;
  created_at: string; read_at: string | null; maintenance_id: number;
  vehicle_name: string; scheduled_date: string;
}
export const listMaintenanceNotifications = () =>
  request<MaintenanceNotification[]>("/notifications/maintenance/");
export const markMaintenanceNotificationRead = (id: number) =>
  request<{ id: number; read_at: string }>(`/notifications/maintenance/${id}/read/`, { method: "POST", body: JSON.stringify({}) });
export const getPushConfig = () =>
  request<{ enabled: boolean; public_key: string }>("/push/config/");
export const savePushSubscription = (subscription: PushSubscription) =>
  request("/push/subscriptions/", { method: "POST", body: JSON.stringify(subscription.toJSON()) });



export const listAssets = () => request<AssetRecord[]>("/assets/");
export type AssetPayload = {
  vehicle?: number | null; name: string; category: AssetRecord["category"]; asset_code?: string;
  acquisition_date: string; acquisition_cost: number; residual_value: number;
  useful_life_months: number | null; depreciation_method: AssetRecord["depreciation_method"];
  status?: AssetRecord["status"]; disposed_date?: string | null;
};
export const createAsset = (data: AssetPayload) => request<AssetRecord>("/assets/", { method: "POST", body: JSON.stringify(data) });
export const updateAsset = (id: number, data: Partial<AssetPayload>) => request<AssetRecord>(`/assets/${id}/`, { method: "PATCH", body: JSON.stringify(data) });
export const deleteAsset = (id: number) => request<void>(`/assets/${id}/`, { method: "DELETE" });

export interface DeviceSessionInfo {
  id: string; device_name: string; created_at: string; last_seen_at: string; current: boolean;
}
export const listDeviceSessions = () => request<DeviceSessionInfo[]>("/auth/devices/");
export const revokeDeviceSession = (session_id: string) => request<void>("/auth/devices/", {
  method: "DELETE", body: JSON.stringify({ session_id }),
});
export const logoutAllDevices = () => request<void>("/auth/logout-all/", { method: "POST", body: JSON.stringify({}) });
export async function logoutCurrentDevice(): Promise<void> {
  try { await request<void>("/auth/logout/", { method: "POST", body: JSON.stringify({}) }); }
  finally { clearToken(); }
}
export async function upgradeLegacySession(): Promise<void> {
  if (getRefreshToken()) return;
  const data = await request<{ token: string; refresh_token: string }>("/auth/upgrade/", {
    method: "POST", body: JSON.stringify({}),
  });
  saveCredentials(data);
}


export const listFormerDrivers = () => request<FormerDriverArchive[]>("/team/former-drivers/");
