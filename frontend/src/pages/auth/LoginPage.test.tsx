import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";

import { AuthProvider } from "../../features/auth/AuthProvider";
import { LoginPage } from "./LoginPage";

describe("LoginPage", () => {
  it("renders the required login fields", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        if (String(input).endsWith("/auth/status")) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              needs_setup: false,
              public_registration_enabled: false,
              deployment_mode: "local",
            }),
          };
        }
        return {
          ok: false,
          status: 401,
          json: async () => ({ detail: { message: "请先登录" } }),
        };
      }),
    );
    render(
      <QueryClientProvider client={new QueryClient()}>
        <AuthProvider>
          <MemoryRouter>
            <LoginPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>,
    );
    expect(screen.getByRole("heading", { name: "欢迎回来" })).toBeInTheDocument();
    expect(screen.getByLabelText("邮箱")).toBeInTheDocument();
    expect(screen.getByLabelText("密码")).toBeInTheDocument();
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    vi.unstubAllGlobals();
  });
});
