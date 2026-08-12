import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useNavigate } from "react-router";
import { z } from "zod";

import { ApiError, apiRequest } from "../../services/api";
import { useAuth } from "../../features/auth/AuthProvider";
import type { RegisterResult } from "../../types/auth";

const schema = z
  .object({
    email: z.email("请输入有效邮箱"),
    password: z.string().min(10, "密码至少10位"),
    confirmPassword: z.string(),
  })
  .refine((value) => value.password === value.confirmPassword, {
    path: ["confirmPassword"],
    message: "两次密码不一致",
  });
type FormValues = z.infer<typeof schema>;

export function RegisterPage() {
  const { status } = useAuth();
  const navigate = useNavigate();
  const [message, setMessage] = useState("");
  const [serverError, setServerError] = useState("");
  const { register, handleSubmit, formState } = useForm<FormValues>({
    resolver: zodResolver(schema),
  });

  async function onSubmit(values: FormValues) {
    setServerError("");
    try {
      const result = await apiRequest<RegisterResult>("/auth/register", {
        method: "POST",
        body: JSON.stringify({ email: values.email, password: values.password }),
      });
      if (result.verification_token) {
        await apiRequest("/auth/verify-email", {
          method: "POST",
          body: JSON.stringify({ token: result.verification_token }),
        });
        navigate("/auth/login", {
          replace: true,
          state: { notice: "邮箱已在开发环境完成验证，请登录" },
        });
        return;
      }
      setMessage("注册成功，请打开邮件完成验证。");
    } catch (error) {
      setServerError(error instanceof ApiError ? error.message : "注册失败，请稍后重试");
    }
  }

  if (status?.needs_setup) {
    return <Navigate to="/auth/setup" replace />;
  }
  if (status && !status.public_registration_enabled) {
    return <Navigate to="/auth/login" replace />;
  }

  return (
    <>
      <h1 className="m-0 text-3xl font-semibold tracking-tight">创建你的投资档案</h1>
      <p className="mt-2 text-sm text-ink-600">系统只记录你的判断，不替你推荐股票或执行交易。</p>
      <form className="mt-8 space-y-4" onSubmit={handleSubmit(onSubmit)}>
        <label className="block">
          <span className="mb-2 block text-sm font-medium">邮箱</span>
          <input className="field" type="email" autoComplete="email" {...register("email")} aria-invalid={!!formState.errors.email} />
          {formState.errors.email && <span className="mt-1 block text-sm text-red-700">{formState.errors.email.message}</span>}
        </label>
        <label className="block">
          <span className="mb-2 block text-sm font-medium">密码</span>
          <input className="field" type="password" autoComplete="new-password" {...register("password")} aria-invalid={!!formState.errors.password} />
          {formState.errors.password && <span className="mt-1 block text-sm text-red-700">{formState.errors.password.message}</span>}
        </label>
        <label className="block">
          <span className="mb-2 block text-sm font-medium">确认密码</span>
          <input className="field" type="password" autoComplete="new-password" {...register("confirmPassword")} aria-invalid={!!formState.errors.confirmPassword} />
          {formState.errors.confirmPassword && <span className="mt-1 block text-sm text-red-700">{formState.errors.confirmPassword.message}</span>}
        </label>
        {serverError && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{serverError}</p>}
        {message && <p role="status" className="rounded-lg bg-jade-100 px-3 py-2 text-sm text-jade-700">{message}</p>}
        <button className="min-h-11 w-full rounded-lg bg-jade-700 px-4 font-semibold text-white hover:bg-jade-600 disabled:cursor-wait disabled:opacity-60" disabled={formState.isSubmitting}>
          {formState.isSubmitting ? "正在创建" : "创建账号"}
        </button>
      </form>
      <p className="mt-6 text-center text-sm text-ink-600">
        已经有账号？ <Link className="font-semibold text-jade-700 underline-offset-4 hover:underline" to="/auth/login">返回登录</Link>
      </p>
    </>
  );
}
