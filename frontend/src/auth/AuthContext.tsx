import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useContext, useEffect, useMemo, useRef, useState } from "react";
import { get, post } from "@/api/client";
import type { Me } from "@/api/types";
import { setTimezone } from "@/lib/format";

interface Auth {
  me: Me | null;
  checked: boolean;
  signIn: (username: string, password: string) => Promise<void>;
  /** Demo helper: change person without typing the password again. */
  switchTo: ((username: string) => Promise<void>) | null;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queries = useQueryClient();
  const [me, setMe] = useState<Me | null>(null);
  const [checked, setChecked] = useState(false);
  // Kept in memory only. It is gone when the page is refreshed.
  const password = useRef<string | null>(null);
  const [canSwitch, setCanSwitch] = useState(false);

  useEffect(() => {
    get<Me>("/auth/me").then(accept, () => undefined).finally(() => setChecked(true));
  }, []);

  function accept(person: Me) {
    setTimezone(person.timezone);
    setMe(person);
  }

  const auth = useMemo<Auth>(() => {
    async function signIn(username: string, typed: string) {
      const person = await post<Me>("/auth/login", { username, password: typed });
      password.current = typed;
      setCanSwitch(true);
      accept(person);
      await queries.invalidateQueries();
    }
    return {
      me,
      checked,
      signIn,
      switchTo: canSwitch ? (username) => signIn(username, password.current ?? "") : null,
      signOut: async () => {
        await post("/auth/logout");
        password.current = null;
        setCanSwitch(false);
        setMe(null);
        queries.clear();
      },
    };
  }, [me, checked, canSwitch, queries]);

  return <AuthContext value={auth}>{children}</AuthContext>;
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth needs AuthProvider");
  return auth;
}

/** The signed-in person. Only use this inside pages, where someone is always signed in. */
export function useMe(): Me {
  const { me } = useAuth();
  if (!me) throw new Error("Nobody is signed in");
  return me;
}
