import { get, post } from "@/api/core/client";
import type { Me, Person } from "./types";

export const authApi = {
  me: () => get<Me>("/auth/me"),
  people: () => get<Person[]>("/auth/people"),
  signIn: (username: string, password: string) => post<Me>("/auth/login", { username, password }),
  signOut: () => post("/auth/logout"),
};
