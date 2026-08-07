import { Outlet } from "react-router";

export function AuthLayout() {
  return (
    <main className="grid min-h-[100dvh] lg:grid-cols-[minmax(24rem,0.9fr)_1.1fr]">
      <section className="flex items-center justify-center px-5 py-10 sm:px-10">
        <div className="w-full max-w-md">
          <div className="mb-10 flex items-center gap-3">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-jade-700 text-sm font-semibold text-white">
              复
            </span>
            <div>
              <p className="m-0 font-semibold tracking-tight">投资复盘助手</p>
              <p className="m-0 text-sm text-ink-600">让每一次行动都有来处</p>
            </div>
          </div>
          <Outlet />
        </div>
      </section>
      <aside className="hidden bg-ink-950 px-14 py-16 text-white lg:flex lg:flex-col lg:justify-between">
        <p className="max-w-lg text-4xl font-semibold leading-tight tracking-tight">
          在买入前写清计划，在持有中持续验证，在卖出后诚实复盘。
        </p>
        <div className="grid max-w-xl grid-cols-2 gap-x-10 gap-y-8 text-sm text-white/70">
          <p>判断不会被未来结果覆盖</p>
          <p>确认不会冒充真实交易</p>
          <p>持仓由账户事实计算</p>
          <p>纪律来自自己的投资经历</p>
        </div>
      </aside>
    </main>
  );
}
