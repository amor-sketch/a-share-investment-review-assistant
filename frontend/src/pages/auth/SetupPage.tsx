import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Navigate, useNavigate } from "react-router";
import { z } from "zod";

import { useAuth } from "../../features/auth/AuthProvider";
import { ApiError } from "../../services/api";

const schema = z
  .object({
    email: z.email("请输入有效邮箱"),
    password: z.string().min(10, "密码至少10位"),
    confirmPassword: z.string(),
    loadDemoData: z.boolean(),
  })
  .refine((value) => value.password === value.confirmPassword, {
    path: ["confirmPassword"],
    message: "两次密码不一致",
  });

type FormValues = z.infer<typeof schema>;

export function SetupPage() {
  const { setup, status } = useAuth();
  const navigate = useNavigate();
  const [serverError, setServerError] = useState("");
  const { register, handleSubmit, formState } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { loadDemoData: false },
  });

  if (status && !status.needs_setup) {
    return <Navigate to="/auth/login" replace />;
  }

  async function onSubmit(values: FormValues) {
    setServerError("");
    try {
      await setup(values.email, values.password, values.loadDemoData);
      navigate("/war-room", { replace: true });
    } catch (error) {
      setServerError(error instanceof ApiError ? error.message : "初始化失败，请稍后重试");
    }
  }

  return (
    <>
      <p className="mb-3 text-xs font-semibold uppercase tracking-[0.18em] text-jade-700">
        首次运行
      </p>
      <h1 className="m-0 text-3xl font-semibold tracking-tight">初始化你的投律</h1>
      <p className="mt-2 text-sm leading-6 text-ink-600">
        创建本机所有者。邮箱只作为登录标识保存在你的数据库中，不会自动发送邮件。
      </p>
      <form className="mt-8 space-y-4" onSubmit={handleSubmit(onSubmit)}>
        <label className="block">
          <span className="mb-2 block text-sm font-medium">登录邮箱</span>
          <input className="field" type="email" autoComplete="email" {...register("email")} />
          {formState.errors.email && <span className="mt-1 block text-sm text-red-700">{formState.errors.email.message}</span>}
        </label>
        <label className="flex items-start gap-3 rounded-lg border border-line bg-canvas px-4 py-3">
          <input className="mt-1" type="checkbox" {...register("loadDemoData")} />
          <span>
            <strong className="block text-sm">载入虚构演示账户</strong>
            <span className="mt-1 block text-xs leading-5 text-ink-600">
              创建50万元和12笔虚构成交，便于立即体验。股票代码、名称和行情均为合成数据，可与真实账户明确区分。
            </span>
          </span>
        </label>
        <label className="block">
          <span className="mb-2 block text-sm font-medium">本机密码</span>
          <input className="field" type="password" autoComplete="new-password" {...register("password")} />
          {formState.errors.password && <span className="mt-1 block text-sm text-red-700">{formState.errors.password.message}</span>}
        </label>
        <label className="block">
          <span className="mb-2 block text-sm font-medium">确认密码</span>
          <input className="field" type="password" autoComplete="new-password" {...register("confirmPassword")} />
          {formState.errors.confirmPassword && <span className="mt-1 block text-sm text-red-700">{formState.errors.confirmPassword.message}</span>}
        </label>
        {serverError && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p>}
        <button className="min-h-11 w-full rounded-lg bg-jade-700 px-4 font-semibold text-white hover:bg-jade-600 disabled:cursor-wait disabled:opacity-60" disabled={formState.isSubmitting}>
          {formState.isSubmitting ? "正在初始化" : "创建所有者并进入投律"}
        </button>
      </form>
      <p className="mt-6 text-xs leading-5 text-ink-600">
        投律默认关闭公开注册。请妥善保存密码，并定期备份本机数据。
      </p>
    </>
  );
}
