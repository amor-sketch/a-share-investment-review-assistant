export interface User {
  id: string;
  email: string;
  is_admin: boolean;
  created_at: string;
}

export interface RegisterResult {
  message: string;
  verification_token: string | null;
}

