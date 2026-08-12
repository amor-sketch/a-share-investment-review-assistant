import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { z } from "zod";

import { useAuth } from "../../features/auth/AuthProvider";
import { ApiError } from "../../services/api";

const schema = z.object({
  email: z.email("请输入有效邮箱"),
  password: z.string().min(1, "请输入密码"),
});
type FormValues = z.infer<typeof schema>;

export function LoginPage() {
  const { login, status } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [serverError, setServerError] = useState("");
  const { register, handleSubmit, formState } = useForm<FormValues>({
    resolver: zodResolver(schema),
  });

  async function onSubmit(values: FormValues) {
    setServerError("");
    try {
      await login(values.email, values.password);
      const from = (location.state as { from?: string } | null)?.from ?? "/war-room";
      navigate(from, { replace: true });
    } catch (error) {
      setServerError(error instanceof ApiError ? error.message : "登录失败，请稍后重试");
    }
  }

  if (status?.needs_setup) {
    return <Navigate to="/auth/setup" replace />;
  }

  return (
    <>
      <h1 className="m-0 text-3xl font-semibold tracking-tight">欢迎回来</h1>
      <p className="mt-2 text-sm text-ink-600">登录后继续处理自己的判断、计划和复盘。</p>
      <form className="mt-8 space-y-5" onSubmit={handleSubmit(onSubmit)}>
        <label className="block">
          <span className="mb-2 block text-sm font-medium">邮箱</span>
          <input className="field" type="email" autoComplete="email" {...register("email")} aria-invalid={!!formState.errors.email} />
          {formState.errors.email && <span className="mt-1 block text-sm text-red-700">{formState.errors.email.message}</span>}
        </label>
        <label className="block">
          <span className="mb-2 block text-sm font-medium">密码</span>
          <input className="field" type="password" autoComplete="current-password" {...register("password")} aria-invalid={!!formState.errors.password} />
          {formState.errors.password && <span className="mt-1 block text-sm text-red-700">{formState.errors.password.message}</span>}
        </label>
        {serverError && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p>}
        <button className="min-h-11 w-full rounded-lg bg-jade-700 px-4 font-semibold text-white hover:bg-jade-600 disabled:cursor-wait disabled:opacity-60" disabled={formState.isSubmitting}>
          {formState.isSubmitting ? "正在登录" : "登录"}
        </button>
      </form>
      {status?.public_registration_enabled ? (
        <p className="mt-6 text-center text-sm text-ink-600">
          还没有账号？ <Link className="font-semibold text-jade-700 underline-offset-4 hover:underline" to="/auth/register">创建账号</Link>
        </p>
      ) : (
        <p className="mt-6 text-center text-sm text-ink-600">
          这是一个私人实例，新账户由实例管理员创建。
        </p>
      )}
    </>
  );
}
