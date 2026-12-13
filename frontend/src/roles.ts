// Roles and the menu each role can see.
// owner: everything. manager: only the vehicles assigned to him. driver: only his own vehicle, view only.
export type Role = "owner" | "manager" | "driver";

export type View =
  | "vehicles" | "assets" | "financial" | "income" | "service" | "maintenance" | "debt" | "changamoto" | "ripoti"
  | "grafu" | "chatbot" | "users" | "tools" | "budget" | "profile" | "settings";

export interface MenuItem { key: View; label: string; icon: string; }

export const MENU: MenuItem[] = [
  { key: "vehicles", label: "Vehicles", icon: "🚗" },
  { key: "assets", label: "Mali za Biashara", icon: "🏢" },
  { key: "financial", label: "Hali ya Fedha", icon: "💰" },
  { key: "budget", label: "Bajeti", icon: "🎯" },
  { key: "income", label: "Matumizi", icon: "💵" },
  { key: "service", label: "Service", icon: "🔧" },
  { key: "maintenance", label: "Maintenance Calendar", icon: "🗓️" },
  { key: "debt", label: "Deni", icon: "📉" },
  { key: "changamoto", label: "Changamoto", icon: "⚠️" },
  { key: "ripoti", label: "Ripoti", icon: "📊" },
  { key: "grafu", label: "Grafu", icon: "📈" },
  { key: "chatbot", label: "AdyAI", icon: "✨" },
  { key: "users", label: "Users", icon: "👥" },
  { key: "tools", label: "Risiti", icon: "🧾" },
  { key: "profile", label: "Profile", icon: "👤" },
  { key: "settings", label: "Settings", icon: "⚙️" },
];

const ALLOWED: Record<Role, View[]> = {
  owner: MENU.map((m) => m.key),
  manager: ["vehicles", "service", "maintenance", "changamoto", "tools", "profile", "settings"],
  driver: ["vehicles", "changamoto", "tools", "profile", "settings"],
};

export const ROLE_NAME: Record<Role, string> = { owner: "OWNER", manager: "MANAGER", driver: "DRIVER" };

export function asRole(value: string | null | undefined): Role {
  return value === "manager" || value === "driver" ? value : "owner";
}

export function menuFor(role: Role): MenuItem[] {
  return MENU.filter((m) => ALLOWED[role].includes(m.key));
}

export function canOpen(role: Role, view: View): boolean {
  return ALLOWED[role].includes(view);
}
