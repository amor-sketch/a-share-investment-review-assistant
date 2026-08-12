import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { CorrelationPanel } from "./DailyCommandPages";

const correlation = {
  status: "COMPLETE",
  requested_days: 120,
  sample_days: 120,
  minimum_days: 30,
  date_start: "2026-02-20",
  date_end: "2026-08-12",
  instrument_ids: ["a", "b"],
  instruments: [
    { id: "a", name: "中际旭创", canonical_code: "300308.SZ" },
    { id: "b", name: "新易盛", canonical_code: "300502.SZ" },
  ],
  matrix: [["1", "0.8123"], ["0.8123", "1"]],
  pairs: [{ left_instrument_id: "a", right_instrument_id: "b", correlation: "0.8123" }],
};

describe("Risk correlation", () => {
  it("shows the matrix and switches the requested trading-day window", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => correlation,
    });
    vi.stubGlobal("fetch", fetchMock);
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <CorrelationPanel />
      </QueryClientProvider>,
    );

    expect(await screen.findByRole("heading", { name: "日收益率共同变化" })).toBeInTheDocument();
    expect(await screen.findByText("中际旭创 / 新易盛")).toBeInTheDocument();
    expect(screen.getByTitle("中际旭创与新易盛：0.81")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "60日" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v2/risk/correlation?window_days=60",
      expect.objectContaining({ credentials: "include" }),
    ));
    vi.unstubAllGlobals();
  });
});
