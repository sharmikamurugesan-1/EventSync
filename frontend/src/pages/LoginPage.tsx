import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Lock, Zap } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-[radial-gradient(circle_at_20%_20%,rgba(229,57,53,0.16),transparent_45%),#090909]">
      <div className="w-full max-w-md space-y-4">
        <div className="glass-card p-7">
          <div className="flex flex-col items-center text-center mb-6">
            <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-[#E53935] to-[#FF7A18] flex items-center justify-center mb-3 shadow-lg shadow-[#E53935]/30">
              <Zap className="w-5 h-5 text-white" />
            </div>
            <h1 className="text-2xl font-bold tracking-tight">EventSync Enterprise</h1>
            <p className="text-sm text-[#A1A1AA] mt-1">Sign in to your role-scoped workspace</p>
          </div>

          {error && (
            <div className="mb-4 p-3 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 text-[#EF4444] text-sm">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-[#A1A1AA] mb-1.5">Email Address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@eventsync.local"
                className="w-full px-3.5 py-2.5 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm focus:outline-none focus:border-[#FF7A18]"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#A1A1AA] mb-1.5">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-3.5 py-2.5 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm focus:outline-none focus:border-[#FF7A18]"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-xl bg-[#E53935] hover:bg-[#B91C1C] font-semibold text-sm text-white transition flex items-center justify-center gap-2 disabled:opacity-50"
            >
              <Lock className="w-4 h-4" />
              <span>{submitting ? "Signing in..." : "Sign In"}</span>
            </button>
          </form>

          <p className="text-center text-xs text-[#A1A1AA] mt-5">
            New participant?{" "}
            <Link to="/register" className="text-[#FF7A18] hover:underline font-semibold">
              Create an account
            </Link>
          </p>
        </div>

        <div className="glass-elevated p-4 text-xs text-[#71717A] space-y-1">
          <div className="font-semibold text-[#A1A1AA] mb-1">Local Demo Accounts (6 Roles)</div>
          <div>Super Admin: <code className="text-[#F5F5F5]">superadmin@eventsync.local</code> / SuperAdmin@123</div>
          <div>Admin: <code className="text-[#F5F5F5]">admin@eventsync.local</code> / Admin@123</div>
          <div>Organizer: <code className="text-[#F5F5F5]">organizer@eventsync.local</code> / Organizer@123</div>
          <div>Staff: <code className="text-[#F5F5F5]">staff@eventsync.local</code> / Staff@123</div>
          <div>Volunteer: <code className="text-[#F5F5F5]">volunteer@eventsync.local</code> / Volunteer@123</div>
          <div>Participant: <code className="text-[#F5F5F5]">participant@eventsync.local</code> / Participant@123</div>
        </div>
      </div>
    </div>
  );
}
