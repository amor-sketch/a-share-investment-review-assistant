export interface User {
  id: string;
  email: string;
  is_admin: boolean;
  created_at: string;
}

export interface AuthStatus {
  needs_setup: boolean;
  public_registration_enabled: boolean;
  deployment_mode: "local" | "server" | "demo";
}

export interface RegisterResult {
  message: string;
  verification_token: string | null;
}
