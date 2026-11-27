export type AuthUser = {
  id: string;
  email: string;
  name: string;
  role: string;
};

export type AuthLoginResponse = {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: AuthUser;
};

export type AuthLogoutResponse = {
  status: string;
};

export type AuthStatusResponse = {
  auth_enabled: boolean;
  has_users: boolean;
  bootstrap_required: boolean;
};
