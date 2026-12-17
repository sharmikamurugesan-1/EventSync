import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowUpRight,
  CalendarDays,
  CheckCircle2,
  ClipboardList,
  Plus,
  QrCode,
  Users,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { EventItem, PaginatedResponse } from "../types/stage2";

interface AnalyticsOverview {
  events: { total: number; published: number; completed: number; cancelled: number; upcoming: number };
  registrations: {
    total: number;
    approved: number;
    pending_approval: number;
    rejected: number;
    waitlisted: number;
    cancelled: number;
  };
  attendance: { tickets_issued: number; checked_in: number; late_arrivals: number; attendance_percentage: number };
  volunteers: { total_volunteers: number; active_volunteers: number; completed_shifts: number; total_shifts: number };
  trends: {
    registrations: Array<{ date: string; count: number }>;
    attendance: Array<{ date: string; count: number }>;
  };
}

export function DashboardPage() {
  const { hasRole } = useAuth();
  const canViewAnalytics = hasRole("super_admin", "admin", "organizer");

  const { data: analytics } = useQuery({
    queryKey: ["dashboard-analytics"],
    queryFn: () => apiFetch<AnalyticsOverview>("/analytics/overview/"),
    enabled: canViewAnalytics,
  });

  const { data: eventsData, isLoading: eventsLoading } = useQuery({
    queryKey: ["dashboard-events"],
    queryFn: () => apiFetch<PaginatedResponse<EventItem>>("/events/"),
  });

  const events = eventsData?.results || [];

  // Merge registration + attendance trend dates for dual AreaChart
  const trendMap = new Map<string, { date: string; registrations: number; checkins: number }>();
  for (const r of analytics?.trends.registrations || []) {
    trendMap.set(r.date, { date: r.date, registrations: r.count, checkins: 0 });
  }
  for (const a of analytics?.trends.attendance || []) {
    const existing = trendMap.get(a.date) || { date: a.date, registrations: 0, checkins: 0 };
    existing.checkins = a.count;
    trendMap.set(a.date, existing);
  }
  const combinedTrend = Array.from(trendMap.values()).sort((a, b) => a.date.localeCompare(b.date));

  const capacityChartData = events.slice(0, 5).map((ev) => ({
    name: ev.title.length > 16 ? `${ev.title.slice(0, 16)}…` : ev.title,
    registered: ev.approved_registrations_count,
    capacity: ev.max_capacity,
  }));

  const regBreakdown = [
    { name: "Approved", value: analytics?.registrations.approved || 0, color: "#22C55E" },
    { name: "Pending", value: analytics?.registrations.pending_approval || 0, color: "#F59E0B" },
    { name: "Waitlisted", value: analytics?.registrations.waitlisted || 0, color: "#FF7A18" },
    { name: "Cancelled", value: analytics?.registrations.cancelled || 0, color: "#EF4444" },
  ].filter((d) => d.value > 0);

  return (
    <AppShell title="Dashboard">
      <div className="space-y-6">
        {/* Clean Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Workshop &amp; Attendance Overview</h1>
            <p className="text-sm text-[#A1A1AA] mt-0.5">
              Live event capacity, participant registrations, and check-in performance.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <Link
              to="/events"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#E53935] hover:bg-[#B91C1C] text-xs font-semibold text-white transition"
            >
              <Plus className="w-4 h-4" /> Manage Events
            </Link>
            <Link
              to="/checkin"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#1E1E1E] hover:bg-[#2A2A2A] border border-[#2A2A2A] text-xs font-semibold text-[#FF9F43] transition"
            >
              <QrCode className="w-4 h-4" /> Open Check-In Desk
            </Link>
          </div>
        </div>

        {/* 4 Data-Driven KPI Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="glass-card p-5">
            <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
              <span>Active Events</span>
              <CalendarDays className="w-4 h-4 text-[#E53935]" />
            </div>
            <div className="text-3xl font-extrabold mt-2">
              {analytics?.events.total ?? events.length}
            </div>
            <div className="text-xs text-[#71717A] mt-1">
              {analytics?.events.published ?? 0} published • {analytics?.events.upcoming ?? 0} upcoming
            </div>
          </div>

          <div className="glass-card p-5">
            <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
              <span>Total Registrations</span>
              <ClipboardList className="w-4 h-4 text-[#FF7A18]" />
            </div>
            <div className="text-3xl font-extrabold mt-2 text-[#FF9F43]">
              {analytics?.registrations.total ?? 0}
            </div>
            <div className="text-xs text-[#71717A] mt-1">
              {analytics?.registrations.approved ?? 0} approved • {analytics?.registrations.pending_approval ?? 0} pending
            </div>
          </div>

          <div className="glass-card p-5">
            <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
              <span>Checked-In Attendees</span>
              <CheckCircle2 className="w-4 h-4 text-[#22C55E]" />
            </div>
            <div className="text-3xl font-extrabold mt-2 text-[#22C55E]">
              {analytics?.attendance.checked_in ?? 0}
            </div>
            <div className="text-xs text-[#71717A] mt-1">
              {analytics?.attendance.attendance_percentage ?? 0}% check-in rate ({analytics?.attendance.tickets_issued ?? 0} tickets)
            </div>
          </div>

          <div className="glass-card p-5">
            <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
              <span>Volunteers &amp; Shifts</span>
              <Users className="w-4 h-4 text-[#3B82F6]" />
            </div>
            <div className="text-3xl font-extrabold mt-2">
              {analytics?.volunteers.total_volunteers ?? 0}
            </div>
            <div className="text-xs text-[#71717A] mt-1">
              {analytics?.volunteers.completed_shifts ?? 0} / {analytics?.volunteers.total_shifts ?? 0} shifts completed
            </div>
          </div>
        </div>

        {/* Visualizations Grid */}
        {canViewAnalytics && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {/* Registration vs Check-In Trend */}
            <div className="glass-card p-5 lg:col-span-2">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="font-semibold text-sm">Registration &amp; Check-In Activity</h2>
                  <p className="text-xs text-[#71717A]">Daily participant registrations vs verified check-ins</p>
                </div>
              </div>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={combinedTrend}>
                    <defs>
                      <linearGradient id="regGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#FF7A18" stopOpacity={0.35} />
                        <stop offset="95%" stopColor="#FF7A18" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="chkGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#22C55E" stopOpacity={0.35} />
                        <stop offset="95%" stopColor="#22C55E" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2A2A2A" />
                    <XAxis dataKey="date" stroke="#71717A" fontSize={11} />
                    <YAxis stroke="#71717A" fontSize={11} allowDecimals={false} />
                    <Tooltip contentStyle={{ backgroundColor: "#171717", borderColor: "#2A2A2A", borderRadius: "10px" }} />
                    <Area type="monotone" dataKey="registrations" name="Registrations" stroke="#FF7A18" fill="url(#regGrad)" strokeWidth={2} />
                    <Area type="monotone" dataKey="checkins" name="Check-Ins" stroke="#22C55E" fill="url(#chkGrad)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Registration Status Donut */}
            <div className="glass-card p-5">
              <h2 className="font-semibold text-sm mb-1">Registration Breakdown</h2>
              <p className="text-xs text-[#71717A] mb-3">Distribution by approval status</p>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={regBreakdown}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={48}
                      outerRadius={74}
                      paddingAngle={3}
                    >
                      {regBreakdown.map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={{ backgroundColor: "#171717", borderColor: "#2A2A2A", borderRadius: "10px" }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="flex flex-wrap justify-center gap-3 text-[11px] text-[#A1A1AA]">
                {regBreakdown.map((d) => (
                  <span key={d.name} className="inline-flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: d.color }} />
                    {d.name}: <strong className="text-white">{d.value}</strong>
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Capacity BarChart + Upcoming Events Table */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="glass-card p-5">
            <h2 className="font-semibold text-sm mb-1">Event Seat Utilisation</h2>
            <p className="text-xs text-[#71717A] mb-4">Registered vs maximum capacity</p>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={capacityChartData} layout="vertical" margin={{ left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#2A2A2A" />
                  <XAxis type="number" stroke="#71717A" fontSize={11} />
                  <YAxis dataKey="name" type="category" stroke="#A1A1AA" fontSize={11} width={110} />
                  <Tooltip contentStyle={{ backgroundColor: "#171717", borderColor: "#2A2A2A", borderRadius: "10px" }} />
                  <Bar dataKey="registered" name="Registered" fill="#E53935" radius={[0, 4, 4, 0]} />
                  <Bar dataKey="capacity" name="Max Capacity" fill="#2A2A2A" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="glass-card lg:col-span-2 overflow-hidden">
            <div className="px-5 py-4 border-b border-[#2A2A2A] flex items-center justify-between">
              <h2 className="font-semibold text-sm">Active &amp; Upcoming Workshops</h2>
              <Link to="/events" className="text-xs text-[#FF9F43] hover:underline inline-flex items-center gap-1">
                View All <ArrowUpRight className="w-3.5 h-3.5" />
              </Link>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#101010] border-b border-[#2A2A2A] text-[#71717A] uppercase">
                  <tr>
                    <th className="p-3.5">Event</th>
                    <th className="p-3.5">Venue</th>
                    <th className="p-3.5">Capacity</th>
                    <th className="p-3.5">Status</th>
                    <th className="p-3.5">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#2A2A2A]">
                  {eventsLoading ? (
                    <tr><td colSpan={5} className="p-6 text-center text-[#71717A]">Loading events...</td></tr>
                  ) : events.slice(0, 6).map((ev) => {
                    const pct = ev.max_capacity > 0 ? Math.min(100, Math.round((ev.approved_registrations_count / ev.max_capacity) * 100)) : 0;
                    return (
                      <tr key={ev.id} className="hover:bg-[#1E1E1E]/40">
                        <td className="p-3.5">
                          <div className="font-semibold text-white">{ev.title}</div>
                          <div className="text-[#71717A]">{new Date(ev.start_datetime).toLocaleDateString()}</div>
                        </td>
                        <td className="p-3.5 text-[#A1A1AA]">{ev.venue_name || "Online"}</td>
                        <td className="p-3.5 min-w-[120px]">
                          <div className="flex justify-between text-[11px] mb-1">
                            <span>{ev.approved_registrations_count}/{ev.max_capacity}</span>
                            <span className="text-[#FF9F43]">{pct}%</span>
                          </div>
                          <div className="w-full h-1.5 rounded-full bg-[#101010] overflow-hidden">
                            <div className="h-full bg-gradient-to-r from-[#E53935] to-[#FF7A18]" style={{ width: `${pct}%` }} />
                          </div>
                        </td>
                        <td className="p-3.5"><StatusBadge status={ev.status} /></td>
                        <td className="p-3.5">
                          <Link to={`/events/${ev.id}/command`} className="text-[#FF9F43] hover:underline font-semibold">
                            Manage
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
