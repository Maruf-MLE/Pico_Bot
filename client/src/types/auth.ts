// Mirrors server/app/schemas/auth.py — keep in sync

export interface UserProfile {
  id: string;
  email: string;
  full_name: string | null;
  avatar_url: string | null;
  provider: string;
  is_verified: boolean;
}

export interface AuthResponse {
  user: UserProfile;
  message: string;
}
