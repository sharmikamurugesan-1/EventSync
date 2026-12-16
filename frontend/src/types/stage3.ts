export interface TicketItem {
  id: number;
  ticket_code: string;
  registration: number;
  registration_code: string;
  event: number;
  event_title: string;
  event_code: string;
  event_start: string;
  venue_name: string;
  participant: number;
  participant_name: string;
  participant_email: string;
  participant_public_id: string;
  ticket_type: string;
  status: string;
  version: number;
  issued_at: string;
  expires_at: string | null;
  revocation_reason: string;
  reissue_history: Array<{ version: number; action: string; reason?: string; actor?: string; at: string }>;
  qr_token_prefix: string | null;
  qr_token_value: string | null;
}

export interface EventAttendanceItem {
  id: number;
  attendance_code: string;
  registration: number;
  registration_code: string;
  participant: number;
  participant_name: string;
  participant_email: string;
  participant_public_id: string;
  event: number;
  event_title: string;
  ticket_code: string | null;
  status: string;
  check_in_method: string;
  verification_status: string;
  checked_in_at: string | null;
  checked_out_at: string | null;
  checked_in_by_name: string;
  distance_m: number | null;
  exception_reason: string;
}

export interface AttendanceStats {
  event_id: number;
  total_registrations: number;
  tickets_issued: number;
  checked_in: number;
  remaining: number;
  attendance_percentage: number;
  sessions: Array<{
    id: number;
    session_code: string;
    title: string;
    capacity: number;
    checked_in: number;
  }>;
}

export interface CheckInAttemptItem {
  id: number;
  event: number;
  participant_name: string | null;
  staff_name: string | null;
  method: string;
  result: string;
  reason: string;
  distance_m: number | null;
  created_at: string;
}
