import { get, post } from "@/api/core/client";
import type { Approved, Me, PeopleView, Person } from "./types";

export const authApi = {
  me: () => get<Me>("/auth/me"),
  people: () => get<Person[]>("/auth/people"),
  signIn: (username: string, password: string) => post<Me>("/auth/login", { username, password }),
  signOut: () => post("/auth/logout"),
  firstPassword: (link: string, code: string, password: string) => post("/auth/first-password", { link, code, password }),
  list: () => get<PeopleView>("/people"),
  addPerson: (body: { name: string; email: string; role: string; reason: string }) => post<{ id: number }>("/people", body),
  changeRole: (id: number, role: string, reason: string) => post<{ id: number }>(`/people/${id}/role`, { role, reason }),
  personAct: (id: number, act: "link" | "block" | "unblock", reason: string) => post<{ id: number }>(`/people/${id}/${act}`, { reason }),
  sendAgain: (id: number) => post<{ sent: boolean; link: string | null }>(`/people/${id}/send`),
  answerPerson: (id: number, approve: boolean, reason: string) => post<Approved>(`/people/changes/${id}/answer`, { approve, reason }),
};
