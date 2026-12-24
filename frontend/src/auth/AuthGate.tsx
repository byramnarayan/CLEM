"use client";

import type { ReactNode } from "react";
import { LoginPage } from "@/features/auth/components/LoginPage";
import { useAuth } from "./AuthContext";

/** Shows the page only to a signed-in person. The backend checks every request again. */
export function AuthGate({ children }: { children: ReactNode }) {
  const { me, checked } = useAuth();
  if (!checked) return null;
  return me ? children : <LoginPage />;
}
