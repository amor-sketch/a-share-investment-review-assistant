import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import { apiRequest } from "../../services/api";
import type { Judgment } from "../../types/decisions";
import { JudgmentPanel } from "./JudgmentPanel";

vi.mock("../../services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../services/api")>();
  return { ...actual, apiRequest: vi.fn() };
});

const savedJudgment: Judgment = {
  id: "30000000-0000-0000-0000-000000000001",
  instrument_id: "20000000-0000-0000-0000-000000000001",
  thesis: "竞争优势仍然成立",
  evidence_for: "",
  evidence_against: "",
  invalidation_conditions: "",
  confidence: null,
  next_review_at: null,
  draft_version: 1,
  published_version_count: 0,
  last_published_draft_version: 0,
  updated_at: new Date().toISOString(),
  versions: [],
};

test("judgment draft autosaves with the current optimistic-lock version", async () => {
  const mockedApi = vi.mocked(apiRequest);
  mockedApi.mockImplementation((_path, init) => {
    if (!init) return Promise.resolve(null);
    return Promise.resolve(savedJudgment);
  });
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <JudgmentPanel instrumentId={savedJudgment.instrument_id} />
    </QueryClientProvider>,
  );

  await screen.findByText("还没有正式判断。先把草稿写完整，等待自动保存后再发布。");
  fireEvent.change(screen.getByPlaceholderText(/竞争优势仍然存在/), {
    target: { value: "竞争优势仍然成立" },
  });
  fireEvent.input(screen.getByLabelText("下次复核时间"), {
    target: { value: "2027-01-01T12:00" },
  });

  await waitFor(
    () => {
      const saveCall = mockedApi.mock.calls.find(
        ([path, init]) =>
          path.includes("/judgment/draft") && init?.method === "PUT",
      );
      expect(saveCall).toBeDefined();
      expect(new Headers(saveCall?.[1]?.headers).get("If-Match")).toBe('"0"');
      expect(JSON.parse(String(saveCall?.[1]?.body)).next_review_at).toContain(
        "2027-01-01",
      );
    },
    { timeout: 2500 },
  );
  await screen.findByText("已自动保存");
});
