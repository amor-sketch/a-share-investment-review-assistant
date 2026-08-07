import { Check, Robot, X } from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, apiRequest } from "../../services/api";
import type { AiGeneration } from "../../types/ai";

export function AiDraftPanel({ instrumentId }: { instrumentId: string }) {
  const queryClient = useQueryClient();
  const [prompt, setPrompt] = useState("");
  const [sourceTitle, setSourceTitle] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [excerpt, setExcerpt] = useState("");
  const generations = useQuery({
    queryKey: ["ai-generations", instrumentId],
    queryFn: () =>
      apiRequest<AiGeneration[]>(
        `/ai/generations?instrument_id=${instrumentId}`,
      ),
  });
  const create = useMutation({
    mutationFn: () =>
      apiRequest<AiGeneration>("/ai/generations", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          instrument_id: instrumentId,
          purpose: "EVIDENCE_REVIEW",
          prompt,
          source_context: sourceTitle.trim()
            ? [
                {
                  id: crypto.randomUUID(),
                  title: sourceTitle.trim(),
                  url: sourceUrl.trim() || null,
                  excerpt: excerpt.trim(),
                },
              ]
            : [],
          as_of: new Date().toISOString(),
        }),
      }),
    onSuccess: async () => {
      setPrompt("");
      setSourceTitle("");
      setSourceUrl("");
      setExcerpt("");
      await queryClient.invalidateQueries({
        queryKey: ["ai-generations", instrumentId],
      });
    },
  });
  const decide = useMutation({
    mutationFn: ({
      generationId,
      action,
    }: {
      generationId: string;
      action: "confirm" | "reject";
    }) =>
      apiRequest<AiGeneration>(
        `/ai/generations/${generationId}/${action}`,
        { method: "POST" },
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["ai-generations", instrumentId],
      });
    },
  });

  return (
    <section className="mt-4 rounded-2xl border border-line bg-paper p-5 shadow-soft sm:p-6">
      <div className="flex items-start gap-3">
        <Robot
          className="mt-0.5 shrink-0 text-jade-700"
          size={24}
          weight="duotone"
          aria-hidden
        />
        <div>
          <h2 className="m-0 text-lg font-semibold">AI 证据整理草稿</h2>
          <p className="mb-0 mt-1 text-sm leading-6 text-ink-600">
            默认关闭；启用后也只整理你提供的材料。结果必须由你确认，且不会自动写入正式判断。
          </p>
        </div>
      </div>
      <div className="mt-5 grid gap-4 lg:grid-cols-2">
        <label className="text-sm font-medium">
          希望整理的问题
          <textarea
            value={prompt}
            onChange={(event) => setPrompt(event.target.value)}
            rows={4}
            className="field mt-2 resize-y"
            placeholder="例如：请区分可验证事实、反方证据和仍需核实的问题，不要给出买卖建议。"
          />
        </label>
        <div className="grid gap-3">
          <label className="text-sm font-medium">
            来源标题
            <input
              value={sourceTitle}
              onChange={(event) => setSourceTitle(event.target.value)}
              className="field mt-2"
              placeholder="例如：2025年度报告"
            />
          </label>
          <label className="text-sm font-medium">
            来源链接（可选）
            <input
              value={sourceUrl}
              onChange={(event) => setSourceUrl(event.target.value)}
              className="field mt-2"
              placeholder="https://"
            />
          </label>
        </div>
        <label className="text-sm font-medium lg:col-span-2">
          来源摘录
          <textarea
            value={excerpt}
            onChange={(event) => setExcerpt(event.target.value)}
            rows={3}
            className="field mt-2 resize-y"
            placeholder="粘贴需要整理的原始内容；不要包含账号、联系方式等敏感信息。"
          />
        </label>
      </div>
      {create.isError && (
        <p role="alert" className="mt-4 text-sm text-red-700">
          {create.error instanceof ApiError
            ? create.error.message
            : "AI草稿生成失败，请稍后重试。"}
        </p>
      )}
      <div className="mt-4 flex justify-end">
        <button
          type="button"
          disabled={create.isPending || prompt.trim().length < 5}
          onClick={() => create.mutate()}
          className="min-h-11 rounded-lg bg-ink-950 px-5 text-sm font-semibold text-white disabled:opacity-45"
        >
          {create.isPending ? "正在整理" : "生成待确认草稿"}
        </button>
      </div>

      {(generations.data?.length ?? 0) > 0 && (
        <div className="mt-6 space-y-3 border-t border-line pt-5">
          {generations.data?.map((item) => (
            <article key={item.id} className="rounded-xl border border-line p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="m-0 text-xs text-ink-600">
                  {item.model} · {new Date(item.as_of).toLocaleString("zh-CN")}
                </p>
                <span className="rounded-md bg-canvas px-2 py-1 text-xs font-semibold">
                  {item.status === "DRAFT"
                    ? "等待确认"
                    : item.status === "CONFIRMED"
                      ? "已确认"
                      : "已拒绝"}
                </span>
              </div>
              <p className="mb-0 mt-3 text-sm leading-6">
                {item.output.summary ?? "供应商未返回摘要"}
              </p>
              <EvidenceList title="反方证据" items={item.output.evidence_against} />
              <EvidenceList title="不确定性" items={item.output.uncertainties} />
              {item.status === "DRAFT" && (
                <div className="mt-4 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      decide.mutate({
                        generationId: item.id,
                        action: "confirm",
                      })
                    }
                    className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-jade-700 px-4 text-sm font-semibold text-white"
                  >
                    <Check size={16} aria-hidden />
                    确认这份草稿
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      decide.mutate({
                        generationId: item.id,
                        action: "reject",
                      })
                    }
                    className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-line px-4 text-sm font-semibold"
                  >
                    <X size={16} aria-hidden />
                    拒绝
                  </button>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

function EvidenceList({
  title,
  items,
}: {
  title: string;
  items?: string[];
}) {
  if (!items?.length) return null;
  return (
    <div className="mt-3">
      <p className="m-0 text-xs font-semibold text-ink-600">{title}</p>
      <ul className="mb-0 mt-1 space-y-1 pl-5 text-sm leading-6">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}
