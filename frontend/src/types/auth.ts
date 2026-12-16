export type RoleName =
  | "super_admin"
  | "admin"
  | "organizer"
  | "staff"
  | "volunteer"
  | "participant";

export interface UserProfile {
  id: number;
  public_id: string;
  email: string;
  full_name: string;
  phone: string;
  organisation: number | null;
  organisation_name: string | null;
  roles: RoleName[];
  primary_role: RoleName;
  is_email_verified: boolean;
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  access: string;
  refresh: string;
  user: UserProfile;
}
