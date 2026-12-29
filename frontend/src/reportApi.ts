import { getToken, request } from "./api";

export interface ReportTotalsV3 {
  target: number; collected: number; excess: number; new_debt: number; debt_payments: number;
  expenses: number; lost_days: number; theoretical_target: number; theoretical_days: number; working_days: number; lost_amount: number; personal: number; outstanding: number; profit: number;
  service: number; tyres: number; insurance: number; other_payments: number; other_debt_expenses: number;
}
export interface ReportMonthV3 {
  month: string; target: number; collected: number; excess: number; new_debt: number; debt_payments: number;
  outstanding: number; expenses: number; lost_amount: number; lost_days: number; theoretical_target: number; theoretical_days: number; working_days: number; personal: number; profit: number;
  service: number; tyres: number; insurance: number; other_payments: number; other_debt_expenses: number;
}
export interface ReportVehicleV3 {
  id: number; name: string; type: string; driver: string; working_days: number; daily_target: number;
  weekly_target: number; target: number; collected: number; excess: number; outstanding: number;
  new_debt: number; debt_payments: number; lost_days: number; lost_amount: number; service: number;
  tyres: number; insurance: number; other_payments: number; other_debt_expenses: number; expenses: number; profit: number;
  weeks: { number: number; amount: number }[]; week_count: number;
}
export interface PersonalCategory { code: string; label: string; amount: number; }
export interface ReportV3 {
  from: string; to: string; vehicle_id: number | null; single_month: boolean;
  budget_actuals: { business: Record<string, number>; personal: Record<string, number>; sources: Record<string, Record<string, number>> };
  owner_liabilities: { as_of: string; total: number; by_category: Record<string, number> };
  budget_comparison_available: boolean;
  budget_plans: { month: string; scope: "business" | "personal"; category: string; amount: number }[];
  title: string; subtitle: string; totals: ReportTotalsV3; series: ReportMonthV3[];
  vehicles: ReportVehicleV3[]; personal_categories: PersonalCategory[];
  business_name: string; business_logo: string; generated: string;
}
export interface InsightsResponse { insights: string; model: string; }

export interface ChartResponse {
  result: {
    text: string;
    chart: {
      type: "bar" | "line" | "pie" | "doughnut";
      title: string;
      labels: string[];
      datasets: { label: string; data: number[] }[];
    } | null;
  };
  model: string;
}

const API_BASE = ((import.meta as unknown as { env?: { VITE_API_URL?: string } }).env?.VITE_API_URL ?? "").replace(/\/$/, "");

const qs = (from: string, to: string, vehicleId: string) =>
  `from=${from}&to=${to}${vehicleId && vehicleId !== "ALL" ? `&vehicle=${vehicleId}` : ""}`;

export const getReportV3 = (from: string, to: string, vehicleId: string) =>
  request<ReportV3>(`/reports/?${qs(from, to, vehicleId)}`);

export const getInsights = (report: ReportV3) =>
  request<InsightsResponse>("/ai/insights/", { method: "POST", body: JSON.stringify({ report }) });

export const getAIChart = (question: string, _report?: ReportV3, history: { role: string; content: string }[] = []) =>
  request<ChartResponse>("/ai/chart/", {
    method: "POST",
    body: JSON.stringify({ question, history })
  });

export async function downloadReportPdf(from: string, to: string, vehicleId: string): Promise<string> {
  const token = getToken();
  const res = await fetch(`${API_BASE}/api/reports/pdf/?${qs(from, to, vehicleId)}&_t=${Date.now()}`, {
    cache: "no-store",
    headers: token ? { Authorization: `Token ${token}` } : {},
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text && text.length < 300 ? text : `Hitilafu ${res.status} wakati wa kutengeneza PDF.`);
  }
  const type = res.headers.get("content-type") ?? "";
  if (!type.includes("application/pdf")) {
    throw new Error("Seva haikurudisha PDF. Angalia VITE_API_URL na deploy ya backend.");
  }
  const blob = new Blob([await res.blob()], { type: "application/pdf" });
  const url = URL.createObjectURL(blob);
  // Preserve the existing Reports-page auto-download while also returning a chat link.
  const a = document.createElement("a");
  a.href = url;
  a.download = `ripoti_${from}_${to}.pdf`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  return url;
}

export interface EnterpriseKPIMetric {
  code: string;
  category: string;
  title: string;
  value: number | null;
  previous_value: number | null;
  change: number | null;
  unit: "percent" | "currency" | "ratio" | "not_started";
  status: "good" | "watch" | "poor" | "neutral" | "insufficient" | "not_started" | "not_applicable";
  status_label: string;
  target: number | null;
  target_gap: number | null;
  direction: "higher" | "lower" | "lower_abs" | "not_started";
  meaning: string;
  impact: string;
  action: string;
  formula: string;
  data_status: "available" | "insufficient" | "not_started" | "not_applicable";
}
export interface EnterpriseKPIResponse {
  from: string;
  to: string;
  previous_from: string;
  previous_to: string;
  vehicle_id: number | null;
  total: number;
  available: number;
  metrics: EnterpriseKPIMetric[];
  note: string;
}
export const getEnterpriseKPIs = (from: string, to: string, vehicleId: number | null) => {
  const vehicle = vehicleId ? `&vehicle=${vehicleId}` : "";
  return request<EnterpriseKPIResponse>(`/kpis/summary/?from=${from}&to=${to}${vehicle}`);
};

export const createEnterpriseKPITarget = (kpiCode: string, targetValue: string, effectiveFrom: string) =>
  request("/kpi-settings/", {
    method: "POST",
    body: JSON.stringify({
      kpi_code: kpiCode,
      target_value: targetValue,
      effective_from: effectiveFrom,
    }),
  });
