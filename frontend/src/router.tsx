import { Navigate, createBrowserRouter } from "react-router";

import { AdminRoute, ProtectedRoute } from "./features/auth/ProtectedRoute";
import { AdminShell } from "./layouts/AdminShell";
import { AppShell } from "./layouts/AppShell";
import { AuthLayout } from "./layouts/AuthLayout";
import { AdminPage } from "./pages/admin/AdminPage";
import { LoginPage } from "./pages/auth/LoginPage";
import { RegisterPage } from "./pages/auth/RegisterPage";
import { SetupPage } from "./pages/auth/SetupPage";
import { ImportsPage } from "./pages/imports/ImportsPage";
import { NotificationsPage } from "./pages/notifications/NotificationsPage";
import { ReviewPage } from "./pages/reviews/ReviewPages";
import { SettingsPage } from "./pages/settings/SettingsPage";
import { StockDetailPage } from "./pages/stocks/StockDetailPage";
import { AccountFactsPage } from "./pages/v2/AccountFactsPage";
import {
  MemoryPage,
  OperatingReviewPage,
  OpportunitiesPage,
  RiskPage,
  StocksPage,
  TodayPage,
  WarRoomPage,
} from "./pages/v2/V2Pages";

export const router = createBrowserRouter([
  { path: "/", element: <Navigate to="/war-room" replace /> },
  {
    path: "/auth",
    element: <AuthLayout />,
    children: [
      { path: "login", element: <LoginPage /> },
      { path: "setup", element: <SetupPage /> },
      { path: "register", element: <RegisterPage /> },
    ],
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        element: <AppShell />,
        children: [
          { path: "/war-room", element: <WarRoomPage /> },
          { path: "/risk", element: <RiskPage /> },
          { path: "/today", element: <TodayPage /> },
          { path: "/review", element: <OperatingReviewPage /> },
          { path: "/tools/opportunities", element: <OpportunitiesPage /> },
          { path: "/tools/stocks", element: <StocksPage /> },
          { path: "/tools/stocks/:instrumentId", element: <StockDetailPage /> },
          { path: "/tools/memory", element: <MemoryPage /> },
          { path: "/tools/trade-reviews", element: <ReviewPage /> },
          { path: "/tools/decision-quality", element: <Navigate to="/tools/trade-reviews#decision-summary" replace /> },
          { path: "/tools/account-facts", element: <AccountFactsPage /> },
          { path: "/notifications", element: <NotificationsPage /> },
          { path: "/imports", element: <ImportsPage /> },
          { path: "/settings/profile", element: <SettingsPage /> },
        ],
      },
      {
        element: <AdminRoute />,
        children: [{ element: <AdminShell />, children: [{ path: "/admin", element: <AdminPage /> }] }],
      },
    ],
  },
  { path: "*", element: <Navigate to="/war-room" replace /> },
]);
