import { Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { RegisterPage } from "./pages/RegisterPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EventsPage } from "./pages/EventsPage";
import { EventCommandCentrePage } from "./pages/EventCommandCentrePage";
import { PublicEventDetailPage } from "./pages/PublicEventDetailPage";
import { VenuesSessionsPage } from "./pages/VenuesSessionsPage";
import { RegistrationsPage } from "./pages/RegistrationsPage";
import { CheckInAndTicketsPage } from "./pages/CheckInAndTicketsPage";
import { PeopleVolunteersPage } from "./pages/PeopleVolunteersPage";
import { CommunicationPage } from "./pages/CommunicationPage";
import { AnalyticsReportsPage } from "./pages/AnalyticsReportsPage";
import { CertificatesFeedbackPage } from "./pages/CertificatesFeedbackPage";
import { AppShell } from "./components/layout/AppShell";

const queryClient = new QueryClient();

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#090909] text-[#A1A1AA] text-sm">
        Loading workspace...
      </div>
    );
  }
  if (!user) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-3 bg-[#090909] text-[#A1A1AA] text-sm">
        <p>Connecting to EventSync workspace...</p>
        <button
          onClick={() => window.location.reload()}
          className="px-4 py-2 rounded-lg bg-[#E53935] text-white text-xs font-semibold hover:bg-[#B91C1C]"
        >
          Retry Connection
        </button>
      </div>
    );
  }
  return <>{children}</>;
}

function PhaseModuleNotice({ title, phase }: { title: string; phase: string }) {
  return (
    <AppShell title={title}>
      <div className="glass-card p-6 max-w-2xl">
        <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-[#FF7A18]/15 text-[#FF9F43] border border-[#FF7A18]/30">
          {phase}
        </span>
        <h2 className="text-xl font-bold mt-3">{title}</h2>
        <p className="text-sm text-[#A1A1AA] mt-2">
          Navigation group wired in Phase 1 &amp; 2 RBAC shell. Domain endpoints and UI workflows for this module will be connected in {phase}.
        </p>
      </div>
    </AppShell>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Navigate to="/dashboard" replace />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/dashboard" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
          <Route path="/events" element={<ProtectedRoute><EventsPage /></ProtectedRoute>} />
          <Route path="/events/:id" element={<ProtectedRoute><PublicEventDetailPage /></ProtectedRoute>} />
          <Route path="/events/:id/command" element={<ProtectedRoute><EventCommandCentrePage /></ProtectedRoute>} />
          <Route path="/registrations" element={<ProtectedRoute><RegistrationsPage /></ProtectedRoute>} />
          <Route path="/venues-sessions" element={<ProtectedRoute><VenuesSessionsPage /></ProtectedRoute>} />
          <Route path="/checkin" element={<ProtectedRoute><CheckInAndTicketsPage /></ProtectedRoute>} />
          <Route path="/people" element={<ProtectedRoute><PeopleVolunteersPage /></ProtectedRoute>} />
          <Route path="/analytics" element={<ProtectedRoute><AnalyticsReportsPage /></ProtectedRoute>} />
          <Route path="/certificates-feedback" element={<ProtectedRoute><CertificatesFeedbackPage /></ProtectedRoute>} />
          <Route path="/communication" element={<ProtectedRoute><CommunicationPage /></ProtectedRoute>} />
          <Route path="/security" element={<ProtectedRoute><PhaseModuleNotice title="Security & Approvals" phase="Phase 9" /></ProtectedRoute>} />
          <Route path="/settings" element={<ProtectedRoute><PhaseModuleNotice title="Settings" phase="Phase 9" /></ProtectedRoute>} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
