import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import * as client from "@/api/client";

type Status = "loading" | "signedIn" | "signedOut" | "noHome";

interface AuthValue {
  status: Status;
  controlPlane: string;
  email: string | null;
  signIn: (email: string, password: string) => Promise<"ok" | "no_home" | "bad" | "error">;
  signOut: () => Promise<void>;
  setControlPlane: (url: string) => Promise<void>;
  /** Call when a hub request 401s and can't refresh — bounce to sign-in. */
  expire: () => void;
  /**
   * Re-test whether the signed-in account can reach its hub, and move the app
   * on if it can. Returns true once the main UI is showing.
   *
   * Without this there was no transition out of "noHome" at all: the connect
   * screen could find the hub, announce "Connected ✓", and then sit there
   * forever because nothing ever changed status back to signedIn.
   */
  recheck: () => Promise<boolean>;
}

const Ctx = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [controlPlane, setCP] = useState<string>(client.DEFAULT_CONTROL_PLANE);
  const [email, setEmail] = useState<string | null>(null);

  const recheck = useCallback(async (): Promise<boolean> => {
    if (!client.hasSession()) {
      setStatus("signedOut");
      return false;
    }
    const ok = await client.verifyHome();
    setStatus(ok ? "signedIn" : "noHome");
    return ok;
  }, []);

  useEffect(() => {
    (async () => {
      await client.loadSession();
      setCP(client.getControlPlane());
      setEmail(client.getEmail());
      if (!client.hasSession()) {
        setStatus("signedOut");
        return;
      }
      // Have a control-plane session — confirm we can reach the house.
      // A hub we can't reach is NOT a reason to throw the session away: that
      // sent people back to a login screen they'd already passed. Only a
      // missing session means signed out.
      await recheck();
    })();
  }, [recheck]);

  const signIn = useCallback(async (mail: string, password: string) => {
    const r = await client.login(mail, password);
    if (r === "ok") {
      setEmail(client.getEmail());
      setStatus("signedIn");
    } else if (r === "no_home") {
      setEmail(client.getEmail());
      setStatus("noHome");
    }
    return r;
  }, []);


  const signOut = useCallback(async () => {
    await client.logout();
    setEmail(null);
    setStatus("signedOut");
  }, []);

  const setControlPlane = useCallback(async (url: string) => {
    await client.setControlPlane(url);
    setCP(client.getControlPlane());
  }, []);

  const expire = useCallback(() => setStatus("signedOut"), []);

  return (
    <Ctx.Provider value={{ status, controlPlane, email, signIn, signOut, setControlPlane, expire, recheck }}>
      {children}
    </Ctx.Provider>
  );
}

export function useAuth(): AuthValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth must be used within AuthProvider");
  return v;
}
