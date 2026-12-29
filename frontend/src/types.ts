export interface DriverPeriod {
  id: number;
  driver_name: string;
  phone: string;
  from_date: string;
  to_date?: string | null;
  email?: string;
  residence?: string;
  guarantor_name?: string;
  guarantor_phone?: string;
  reason?: string;
}

export interface Vehicle {
  id: number;
  name: string;
  vehicle_type: string;
  colour: string;
  engine_number: string;
  market_value: number | null;
  fleet_entry_date: string | null;
  fleet_exit_date: string | null;
  daily_target: number;
  working_days_count: number;
  include_week5: boolean;
  no_carry_months: string[];
  driver_periods: DriverPeriod[];
  active_days: number[] | null;
  income_start: string | null;
  income_end: string | null;
  debt_limit?: number | null;
}

export interface DebtSummary {
  month: string;
  starting_debt: number;
  debt_added: number;
  payments: number;
  closed_debt: number;
  ending_debt: number;
  weekly_target: number;
  carry_over_on: boolean;
}

export interface DebtEntry {
  id: string;
  month: string;
  date: string;
  type: string;
  notes: string;
  previous_debt: number;
  new_debt: number;
  paid_debt: number;
  closed_debt: number;
  remaining_debt: number;
  week_number?: number | null;
}

export interface ReturnRecord {
  id: number;
  vehicle: number;
  day: string;
  amount: number;
  is_excess: boolean;
}

export interface DebtResponse {
  summary: DebtSummary;
  entries: DebtEntry[];
}

export interface LostDays {
  id: number;
  vehicle: number;
  month: string;
  week_number: number;
  days: number;
}

export interface PaymentRecord {
  id: number; vehicle?: number; driver_period?: number | null; day: string; payment_type: string; amount: number; note: string;
  start_date?: string | null; end_date?: string | null; is_paid?: boolean;
}
export interface ServiceRecord { id: number; day: string; tool: string; count: number; unit_price: number; seller: string; note: string; is_paid: boolean; total: number; }
export interface TyreRecord { id: number; day: string; tyre_number: string; amount: number; note: string; }
export interface InsuranceRecord { id: number; day: string; insurance_type: string; amount: number; months: number; note: string; }

export interface PersonalExpense { id: number; day: string; category: string; amount: number; note: string; makato_type: string; transaction_amount: number | null; }
export interface ExpenseSummary {
  month: string;
  categories: Record<string, number>;
  vehicle: { service: number; tairi: number; bima: number; deni: number; malipo: number };
  total_personal: number;
}

export interface TeamMember {
  id: number;
  username: string;
  role: "manager" | "driver";
  phone: string;
  full_name?: string;
  first_name?: string;
  middle_name?: string;
  last_name?: string;
  identity_type?: "nida" | "licence" | "";
  identity_number?: string;
  residence?: string;
  has_family?: boolean | null;
  witness_name?: string;
  witness_phone?: string;
  witness_nida?: string;
  witness_residence?: string;
  manager_profile_id?: number | null;
  manager_profile_username?: string;
  vehicles: { id: number; name: string }[];
}


export interface AssetRecord {
  id: number;
  vehicle: number | null;
  vehicle_name: string | null;
  name: string;
  category: "vehicle" | "equipment" | "property" | "other";
  asset_code: string;
  acquisition_date: string;
  acquisition_cost: number;
  residual_value: number;
  useful_life_months: number | null;
  depreciation_method: "straight_line" | "none";
  status: "active" | "disposed";
  disposed_date: string | null;
  book_value: number;
  created_at: string;
  updated_at: string;
}


export interface FormerDriverArchive {
  id: number; driver_name: string; phone: string; vehicle_id: number; vehicle_name: string;
  from_date: string; to_date: string; reason: string; balance: number; debt_added: number; payments: number;
  income: { id: number; day: string; amount: number; is_excess: boolean; record_month: string; week_number: number | null }[];
  manual_debts: { id: number; kind: string; day: string; amount: number; note: string }[];
  manual_payments: { id: number; kind: string; day: string; amount: number; note: string }[];
  debt_payments: { id: number; day: string; amount: number; note: string }[];
  debt_entries: { id: string; month: string; date: string; type: string; new_debt: number; paid_debt: number; remaining_debt: number; week_number?: number | null; week_loss?: number | null }[];
}
