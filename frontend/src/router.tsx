import { Navigate, createBrowserRouter } from "react-router";

import { AdminRoute, ProtectedRoute } from "./features/auth/ProtectedRoute";
import { AppShell } from "./layouts/AppShell";
import { AdminShell } from "./layouts/AdminShell";
import { AuthLayout } from "./layouts/AuthLayout";
import { LoginPage } from "./pages/auth/LoginPage";
import { ImportsPage } from "./pages/imports/ImportsPage";
import { NotificationsPage } from "./pages/notifications/NotificationsPage";
import { PortfolioPage } from "./pages/portfolio/PortfolioPage";
import { RegisterPage } from "./pages/auth/RegisterPage";
import {
  InvestmentReviewPage,
  ReviewPage,
} from "./pages/reviews/ReviewPages";
import {
  SimplePage,
  TodayPage,
} from "./pages/workspace/WorkspacePages";
import { AdminPage } from "./pages/admin/AdminPage";
import { StockDetailPage } from "./pages/stocks/StockDetailPage";
import { WatchlistPage } from "./pages/stocks/WatchlistPage";
import { SettingsPage } from "./pages/settings/SettingsPage";

export const router = createBrowserRouter([
  { path: "/", element: <Navigate to="/today" replace /> },
  {
    path: "/auth",
    element: <AuthLayout />,
    children: [
      { path: "login", element: <LoginPage /> },
      { path: "register", element: <RegisterPage /> },
    ],
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        element: <AppShell />,
        children: [
          { path: "/today", element: <TodayPage /> },
          { path: "/watchlist", element: <WatchlistPage /> },
          { path: "/stocks/:instrumentId", element: <StockDetailPage /> },
          { path: "/portfolio", element: <PortfolioPage /> },
          { path: "/review/investments", element: <ReviewPage /> },
          { path: "/review/investments/:cycleId", element: <InvestmentReviewPage /> },
          { path: "/notifications", element: <NotificationsPage /> },
          { path: "/imports", element: <ImportsPage /> },
          { path: "/settings/profile", element: <SettingsPage /> },
          { path: "/help", element: <SimplePage title="帮助与反馈" description="了解产品边界、使用流程并提交反馈。" /> },
        ],
      },
      {
        element: <AdminRoute />,
        children: [
          {
            element: <AdminShell />,
            children: [{ path: "/admin", element: <AdminPage /> }],
          },
        ],
      },
    ],
  },
  { path: "*", element: <Navigate to="/today" replace /> },
]);
