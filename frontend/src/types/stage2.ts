export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface Venue {
  id: number;
  code: string;
  name: string;
  description: string;
  address: string;
  city: string;
  state: string;
  country: string;
  postal_code: string;
  latitude: string | null;
  longitude: string | null;
  capacity: number;
  facilities: string[];
  contact_name: string;
  contact_email: string;
  contact_phone: string;
  is_active: boolean;
}

export interface EventItem {
  id: number;
  event_code: string;
  title: string;
  slug: string;
  short_description: string;
  description: string;
  category: number | null;
  category_name: string | null;
  organiser: number;
  organiser_name: string;
  venue: number | null;
  venue_name: string | null;
  venue_city: string | null;
  event_type: string;
  event_format: string;
  start_datetime: string;
  end_datetime: string;
  registration_open_at: string | null;
  registration_close_at: string | null;
  max_capacity: number;
  approved_registrations_count: number;
  pending_approvals_count: number;
  waitlist_count: number;
  remaining_seats: number;
  rules: string;
  requires_approval: boolean;
  waitlist_enabled: boolean;
  geolocation_required: boolean;
  geolocation_radius_m: number;
  certificate_enabled: boolean;
  certificate_min_attendance_pct: number;
  status: string;
  approval_notes: string;
  cancellation_reason: string;
}

export interface EventStats {
  event_code: string;
  status: string;
  max_capacity: number;
  approved_count: number;
  pending_approval_count: number;
  pending_verification_count: number;
  rejected_count: number;
  cancelled_count: number;
  waitlist_count: number;
  waitlist_offered_count: number;
  remaining_seats: number;
  capacity_utilisation_pct: number;
  sessions_count: number;
  speakers_count: number;
}

export interface Speaker {
  id: number;
  code: string;
  event: number;
  name: string;
  biography: string;
  designation: string;
  organisation_name: string;
  contact_email?: string;
  contact_phone?: string;
}

export interface SessionItem {
  id: number;
  session_code: string;
  event: number;
  event_title: string;
  venue: number | null;
  venue_name: string | null;
  room_name: string;
  title: string;
  description: string;
  session_type: string;
  status: string;
  start_time: string;
  end_time: string;
  capacity: number;
  display_order: number;
  speaker_details: Speaker[];
}

export interface RegistrationQuestion {
  id: number;
  event: number;
  label: string;
  field_type: string;
  is_required: boolean;
  options: string[];
  display_order: number;
}

export interface RegistrationItem {
  id: number;
  registration_code: string;
  participant: number;
  participant_name: string;
  participant_email: string;
  participant_public_id: string;
  event: number;
  event_title: string;
  event_code: string;
  status: string;
  source: string;
  rejection_reason: string;
  cancellation_reason: string;
  created_at: string;
}

export interface WaitlistEntryItem {
  id: number;
  event: number;
  event_title: string;
  registration_code: string;
  participant: number;
  participant_name: string;
  participant_email: string;
  position: number;
  entry_at: string;
  status: string;
  promoted_at: string | null;
  offer_expires_at: string | null;
  confirmed_at: string | null;
  expiration_reason: string;
}

export interface ImportJobItem {
  id: number;
  job_code: string;
  event: number;
  uploaded_by_name: string | null;
  file_name: string;
  status: string;
  total_rows: number;
  successful_rows: number;
  failed_rows: number;
  duplicate_rows: number;
  invalid_rows: number;
  created_at: string;
}
