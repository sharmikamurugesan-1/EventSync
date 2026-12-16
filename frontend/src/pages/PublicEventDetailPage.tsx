import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Calendar, CheckCircle2, MapPin, Users } from "lucide-react";
import { apiFetch, ApiError } from "../api/client";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { EventItem, PaginatedResponse, RegistrationItem, RegistrationQuestion, SessionItem } from "../types/stage2";

export function PublicEventDetailPage() {
  const { id } = useParams();
  const qc = useQueryClient();
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  const { data: event, isLoading } = useQuery({
    queryKey: ["event", id],
    queryFn: () => apiFetch<EventItem>(`/events/${id}/`),
  });

  const { data: sessionsData } = useQuery({
    queryKey: ["event-sessions", id],
    queryFn: () => apiFetch<PaginatedResponse<SessionItem>>(`/sessions/?event=${id}`),
  });

  const { data: questionsData } = useQuery({
    queryKey: ["event-questions", id],
    queryFn: () => apiFetch<PaginatedResponse<RegistrationQuestion>>(`/registrations/questions/?event=${id}`),
  });

  const registerMutation = useMutation({
    mutationFn: () =>
      apiFetch<RegistrationItem>("/registrations/register/", {
        method: "POST",
        body: JSON.stringify({ event_id: Number(id), answers }),
      }),
    onSuccess: (reg) => {
      qc.invalidateQueries({ queryKey: ["event", id] });
      setFeedback({
        type: "ok",
        msg: `Registration ${reg.registration_code} recorded with status: ${reg.status.replace(/_/g, " ")}.`,
      });
    },
    onError: (err) => {
      setFeedback({ type: "err", msg: err instanceof ApiError ? err.message : "Registration failed." });
    },
  });

  const questions = questionsData?.results || [];
  const sessions = sessionsData?.results || [];

  return (
    <AppShell title="Event Details">
      <div className="space-y-6 max-w-5xl">
        <Link to="/events" className="inline-flex items-center gap-1.5 text-xs text-[#A1A1AA] hover:text-white">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Events
        </Link>

        {isLoading || !event ? (
          <div className="glass-card p-8 animate-pulse h-48" />
        ) : (
          <>
            <div className="glass-card p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-mono text-[#FF9F43]">{event.event_code}</span>
                <StatusBadge status={event.status} />
              </div>
              <h1 className="text-2xl font-bold">{event.title}</h1>
              <p className="text-sm text-[#A1A1AA]">{event.description}</p>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 text-xs">
                <div className="glass-elevated p-3 flex items-center gap-2.5">
                  <Calendar className="w-4 h-4 text-[#FF7A18]" />
                  <div>
                    <div className="text-[#71717A]">Schedule</div>
                    <div className="font-semibold">{new Date(event.start_datetime).toLocaleString()}</div>
                  </div>
                </div>
                <div className="glass-elevated p-3 flex items-center gap-2.5">
                  <MapPin className="w-4 h-4 text-[#E53935]" />
                  <div>
                    <div className="text-[#71717A]">Venue</div>
                    <div className="font-semibold">{event.venue_name || "Online"}</div>
                  </div>
                </div>
                <div className="glass-elevated p-3 flex items-center gap-2.5">
                  <Users className="w-4 h-4 text-[#22C55E]" />
                  <div>
                    <div className="text-[#71717A]">Capacity</div>
                    <div className="font-semibold">
                      {event.remaining_seats} of {event.max_capacity} seats left
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {feedback && (
              <div
                className={`p-4 rounded-xl border text-sm ${
                  feedback.type === "ok"
                    ? "bg-[#22C55E]/10 border-[#22C55E]/40 text-[#22C55E]"
                    : "bg-[#EF4444]/10 border-[#EF4444]/40 text-[#EF4444]"
                }`}
              >
                {feedback.msg}
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Registration Form */}
              <div className="glass-card p-5 space-y-4">
                <h2 className="font-semibold text-base">Register for This Event</h2>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    registerMutation.mutate();
                  }}
                  className="space-y-3"
                >
                  {questions.map((q) => (
                    <div key={q.id}>
                      <label className="block text-xs text-[#A1A1AA] mb-1">
                        {q.label} {q.is_required && <span className="text-[#E53935]">*</span>}
                      </label>
                      <input
                        required={q.is_required}
                        type={q.field_type === "number" ? "number" : q.field_type === "email" ? "email" : "text"}
                        value={answers[q.id] || ""}
                        onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                      />
                    </div>
                  ))}
                  <button
                    type="submit"
                    disabled={registerMutation.isPending || event.status !== "published"}
                    className="w-full py-2.5 rounded-xl bg-[#E53935] hover:bg-[#B91C1C] disabled:opacity-50 text-sm font-semibold text-white inline-flex items-center justify-center gap-2"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    <span>
                      {event.remaining_seats === 0 && event.waitlist_enabled
                        ? "Join FIFO Waitlist"
                        : "Submit Registration"}
                    </span>
                  </button>
                </form>
              </div>

              {/* Sessions & Speakers */}
              <div className="glass-card p-5 space-y-3">
                <h2 className="font-semibold text-base">Sessions &amp; Speakers ({sessions.length})</h2>
                {sessions.map((s) => (
                  <div key={s.id} className="glass-elevated p-3.5 space-y-1">
                    <div className="flex justify-between items-center">
                      <span className="font-semibold text-sm">{s.title}</span>
                      <StatusBadge status={s.status} />
                    </div>
                    <div className="text-xs text-[#71717A]">
                      {new Date(s.start_time).toLocaleTimeString()} – {new Date(s.end_time).toLocaleTimeString()} • {s.room_name || s.venue_name || "Main"}
                    </div>
                    {s.speaker_details.length > 0 && (
                      <div className="text-xs text-[#FF9F43] pt-1">
                        Speakers: {s.speaker_details.map((sp) => sp.name).join(", ")}
                      </div>
                    )}
                  </div>
                ))}
                {sessions.length === 0 && <p className="text-xs text-[#71717A]">No sessions published yet.</p>}
              </div>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
