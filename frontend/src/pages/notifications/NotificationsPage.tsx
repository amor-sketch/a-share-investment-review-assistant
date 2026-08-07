import { Bell, Check } from "@phosphor-icons/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";

import { apiRequest } from "../../services/api";

type Notification = {
  id: string;
  kind: string;
  title: string;
  body: string;
  link: string | null;
  status: "UNREAD" | "READ";
  read_at: string | null;
  created_at: string;
};

export function NotificationsPage() {
  const queryClient = useQueryClient();
  const notifications = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiRequest<Notification[]>("/notifications"),
  });
  const read = useMutation({
    mutationFn: (id: string) => apiRequest(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["notifications"] }),
        queryClient.invalidateQueries({ queryKey: ["notification-summary"] }),
      ]);
    },
  });
  const readAll = useMutation({
    mutationFn: () => apiRequest("/notifications/read-all", { method: "POST" }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["notifications"] }),
        queryClient.invalidateQueries({ queryKey: ["notification-summary"] }),
      ]);
    },
  });
  return (
    <>
      <header className="mb-7 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div><h1 className="m-0 text-2xl font-semibold sm:text-3xl">通知</h1><p className="mb-0 mt-2 text-sm text-ink-600">复核、计划、导入和账户结果集中在这里。</p></div>
        {(notifications.data?.some((item) => item.status === "UNREAD")) && <button onClick={() => readAll.mutate()} className="min-h-10 rounded-lg border border-line bg-white px-4 text-sm font-semibold">全部标为已读</button>}
      </header>
      {!notifications.isLoading && notifications.data?.length === 0 && (
        <section className="rounded-2xl border border-line bg-paper py-12 text-center"><Bell className="mx-auto text-jade-700" size={34} /><h2 className="mb-0 mt-3 text-lg font-semibold">没有新通知</h2></section>
      )}
      <div className="space-y-3">
        {notifications.data?.map((item) => (
          <article key={item.id} className={`rounded-2xl border p-5 ${item.status === "UNREAD" ? "border-jade-200 bg-jade-100/35" : "border-line bg-paper"}`}>
            <div className="flex flex-col justify-between gap-3 sm:flex-row">
              <div><p className="m-0 text-xs text-ink-600">{new Date(item.created_at).toLocaleString("zh-CN")}</p><h2 className="mb-0 mt-2 text-base font-semibold">{item.title}</h2><p className="mb-0 mt-2 text-sm leading-6 text-ink-600">{item.body}</p>{item.link && <Link to={item.link} className="mt-3 inline-flex text-sm font-semibold text-jade-700">查看详情</Link>}</div>
              {item.status === "UNREAD" && <button aria-label={`标记${item.title}为已读`} onClick={() => read.mutate(item.id)} className="grid size-10 shrink-0 place-items-center rounded-full border border-jade-200 bg-white text-jade-700"><Check size={17} /></button>}
            </div>
          </article>
        ))}
      </div>
    </>
  );
}
