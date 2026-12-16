import { useState } from "react";
import { Link } from "react-router-dom";
import { UserPlus } from "lucide-react";
import { apiFetch, ApiError } from "../api/client";

export function RegisterPage() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [message, setMessage] = useState("");
  const [demoToken, setDemoToken] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");
    setSubmitting(true);
    try {
      const res = await apiFetch<{ message: string; demo_verification_token?: string }>("/auth/register/", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName,
          email,
          phone,
          password,
          confirm_password: confirmPassword,
        }),
      });
      setMessage(res.message);
      if (res.demo_verification_token) setDemoToken(res.demo_verification_token);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemoVerify = async () => {
    if (!demoToken) return;
    await apiFetch("/auth/verify-email/", {
      method: "POST",
      body: JSON.stringify({ token: demoToken }),
    });
    setMessage("Email verified! You can now sign in.");
    setDemoToken("");
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-[radial-gradient(circle_at_80%_20%,rgba(255,122,24,0.14),transparent_45%),#090909]">
      <div className="glass-card p-7 w-full max-w-md">
        <div className="flex flex-col items-center text-center mb-6">
          <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-[#E53935] to-[#FF7A18] flex items-center justify-center mb-3">
            <UserPlus className="w-5 h-5 text-white" />
          </div>
          <h1 className="text-2xl font-bold">Participant Registration</h1>
          <p className="text-sm text-[#A1A1AA] mt-1">Email verification is required before event confirmation</p>
        </div>

        {error && <div className="mb-4 p-3 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 text-[#EF4444] text-sm">{error}</div>}
        {message && (
          <div className="mb-4 p-3 rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/40 text-[#22C55E] text-sm space-y-2">
            <div>{message}</div>
            {demoToken && (
              <button
                type="button"
                onClick={handleDemoVerify}
                className="px-3 py-1.5 rounded-lg bg-[#22C55E] text-[#090909] font-semibold text-xs"
              >
                Verify Email (Demo Mode)
              </button>
            )}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3.5">
          <input
            type="text"
            required
            placeholder="Full Name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm focus:outline-none focus:border-[#FF7A18]"
          />
          <input
            type="email"
            required
            placeholder="Email Address"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm focus:outline-none focus:border-[#FF7A18]"
          />
          <input
            type="tel"
            placeholder="Phone (Optional)"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm focus:outline-none focus:border-[#FF7A18]"
          />
          <input
            type="password"
            required
            minLength={8}
            placeholder="Password (min 8 chars)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm focus:outline-none focus:border-[#FF7A18]"
          />
          <input
            type="password"
            required
            minLength={8}
            placeholder="Confirm Password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm focus:outline-none focus:border-[#FF7A18]"
          />
          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 rounded-xl bg-[#E53935] hover:bg-[#B91C1C] font-semibold text-sm text-white transition"
          >
            {submitting ? "Creating..." : "Create Account"}
          </button>
        </form>

        <p className="text-center text-xs text-[#A1A1AA] mt-5">
          Already registered?{" "}
          <Link to="/login" className="text-[#FF7A18] hover:underline font-semibold">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
