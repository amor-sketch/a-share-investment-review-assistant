import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";

import { AuthProvider } from "../../features/auth/AuthProvider";
import { SetupPage } from "./SetupPage";

describe("SetupPage", () => {
  it("explains the one-time local owner setup", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          needs_setup: true,
          public_registration_enabled: false,
          deployment_mode: "local",
        }),
      }),
    );
    render(
      <QueryClientProvider client={new QueryClient()}>
        <AuthProvider>
          <MemoryRouter>
            <SetupPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>,
    );

    expect(screen.getByRole("heading", { name: "初始化你的投律" })).toBeInTheDocument();
    expect(screen.getByLabelText("登录邮箱")).toBeInTheDocument();
    expect(screen.getByLabelText("本机密码")).toBeInTheDocument();
    expect(screen.getByLabelText("确认密码")).toBeInTheDocument();
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    vi.unstubAllGlobals();
  });
});
