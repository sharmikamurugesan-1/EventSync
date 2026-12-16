import { NavLink } from "react-router-dom";
import {
  Activity,
  Award,
  BarChart3,
  Bell,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  LayoutDashboard,
  MapPin,
  QrCode,
  Settings,
  ShieldCheck,
  Users,
  Zap,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import type { RoleName } from "../../types/auth";

interface NavItem {
  label: string;
  to: string;
  icon: React.ComponentType<{ className?: string }>;
  roles: RoleName[];
}

const ALL_ROLES: RoleName[] = [
  "super_admin",
  "admin",
  "organizer",
  "staff",
  "volunteer",
  "participant",
];

const NAV_GROUPS: NavItem[] = [
  { label: "Dashboard", to: "/dashboard", icon: LayoutDashboard, roles: ALL_ROLES },
  { label: "Events", to: "/events", icon: CalendarDays, roles: ALL_ROLES },
  { label: "Registration", to: "/registrations", icon: ClipboardList, roles: ["super_admin", "admin", "organizer", "staff", "participant"] },
  { label: "Venues & Sessions", to: "/venues-sessions", icon: MapPin, roles: ["super_admin", "admin", "organizer", "staff", "participant"] },
  { label: "Check-in & QR", to: "/checkin", icon: QrCode, roles: ["super_admin", "admin", "organizer", "staff", "volunteer", "participant"] },
  { label: "People & Volunteers", to: "/people", icon: Users, roles: ["super_admin", "admin", "organizer", "staff", "volunteer"] },
  { label: "Analytics & Reports", to: "/analytics", icon: BarChart3, roles: ["super_admin", "admin", "organizer"] },
  { label: "Certificates & Feedback", to: "/certificates-feedback", icon: Award, roles: ALL_ROLES },
  { label: "Communication", to: "/communication", icon: Bell, roles: ALL_ROLES },
  { label: "Security & Approvals", to: "/security", icon: ShieldCheck, roles: ["super_admin", "admin", "organizer"] },
  { label: "Settings", to: "/settings", icon: Settings, roles: ALL_ROLES },
];

export function Sidebar({
  collapsed,
  onToggle,
  mobileOpen,
  onCloseMobile,
}: {
  collapsed: boolean;
  onToggle: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}) {
  const { user } = useAuth();
  const visibleItems = NAV_GROUPS.filter((item) =>
    user ? item.roles.some((r) => user.roles.includes(r)) : false
  );

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/70 lg:hidden"
          onClick={onCloseMobile}
        />
      )}
      <aside
        className={`fixed lg:sticky top-0 left-0 z-40 h-screen bg-[#0C0C0C] border-r border-[#2A2A2A] flex flex-col transition-all duration-200 ${
          collapsed ? "w-20" : "w-64"
        } ${mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-[#2A2A2A]">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#E53935] to-[#FF7A18] flex items-center justify-center shrink-0 shadow-lg shadow-[#E53935]/30">
              <Zap className="w-4 h-4 text-white" />
            </div>
            {!collapsed && <span className="font-bold text-lg tracking-tight">EventSync</span>}
          </div>
          <button
            type="button"
            onClick={onToggle}
            className="hidden lg:inline-flex p-1.5 rounded-lg text-[#A1A1AA] hover:text-white hover:bg-[#1E1E1E]"
            aria-label="Toggle sidebar"
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-1">
          {visibleItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={onCloseMobile}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors border ${
                    isActive
                      ? "bg-[#E53935]/15 text-white border-[#E53935]/40"
                      : "text-[#A1A1AA] hover:text-white hover:bg-[#171717] border-transparent"
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0 text-[#FF7A18]" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t border-[#2A2A2A] flex items-center gap-2 text-xs text-[#71717A]">
          <Activity className="w-3.5 h-3.5 text-[#22C55E] shrink-0" />
          {!collapsed && <span>IST (Asia/Kolkata)</span>}
        </div>
      </aside>
    </>
  );
}
