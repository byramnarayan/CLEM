"use client";

import { QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { newQueryClient } from "@/api/core/queryClient";
import { AuthProvider } from "@/auth/AuthContext";

/** What every page needs: saved answers from the backend, and the signed-in person. */
export function Providers({ children }: { children: ReactNode }) {
  const [queries] = useState(newQueryClient);
  return <QueryClientProvider client={queries}><AuthProvider>{children}</AuthProvider></QueryClientProvider>;
}
