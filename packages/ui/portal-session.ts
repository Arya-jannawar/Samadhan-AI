type Token = { access_token: string; expires_in: number };
export type DemoRole = "citizen" | "police" | "duty" | "supervisor" | "senior";

type SessionOptions<Account> = {
  lab: boolean;
  clear: () => void;
  login: (email: string, password: string) => Promise<Token>;
  demo: (role: DemoRole) => Promise<Token>;
  profile: () => Promise<Account>;
  cancelled: () => Error;
};

export function portalSession<Account>(options: SessionOptions<Account>) {
  let token = "";
  let account: Account | null = null;
  let epoch = 0;
  let expiry: ReturnType<typeof setTimeout> | undefined;
  const listeners = new Set<() => void>();
  const key = "samadhan.lab.session";
  function remember(value?: object) {
    if (!options.lab) return;
    try {
      if (value) sessionStorage.setItem(key, JSON.stringify(value));
      else sessionStorage.removeItem(key);
    } catch {
      // Storage may be disabled. The active page can still use its session.
    }
  }
  function logout() {
    epoch++;
    token = "";
    account = null;
    clearTimeout(expiry);
    remember();
    options.clear();
    listeners.forEach(listener => listener());
  }
  async function begin(request: () => Promise<Token>, role?: DemoRole) {
    logout();
    const attempt = epoch;
    const data = await request();
    if (epoch !== attempt) throw options.cancelled();
    token = data.access_token;
    const until = Date.now() + data.expires_in * 1000;
    try {
      const me = await options.profile();
      if (epoch !== attempt) throw options.cancelled();
      account = me;
      remember(role ? {role} : {token, until});
      const renew = async () => {
        if (!role) return logout();
        try {
          const next = await options.demo(role);
          if (epoch !== attempt) return;
          token = next.access_token;
          expiry = setTimeout(renew, next.expires_in * 900);
        } catch {
          if (epoch === attempt) logout();
        }
      };
      expiry = setTimeout(renew, Math.min((until - Date.now()) * (role ? 0.9 : 1), 2147483647));
      listeners.forEach(listener => listener());
    } catch (error) {
      if (epoch === attempt) logout();
      throw error;
    }
  }
  function demo(role: DemoRole) {
    if (!options.lab) throw options.cancelled();
    return begin(() => options.demo(role), role);
  }
  async function restore() {
    if (!options.lab) return;
    try {
      const saved = JSON.parse(sessionStorage.getItem(key) || "null");
      if (saved?.role && ["citizen","police","duty","supervisor","senior"].includes(saved.role)) {
        await demo(saved.role);
      } else if (typeof saved?.token === "string" && saved.until > Date.now()) {
        await begin(async () => ({
          access_token:saved.token, expires_in:(saved.until - Date.now()) / 1000,
        }));
      } else remember();
    } catch {
      logout();
    }
  }
  return {
    get: () => account,
    credentials: () => ({token, epoch}),
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => { listeners.delete(listener); };
    },
    logout, restore, demo,
    login: (email: string, password: string) => begin(() => options.login(email, password)),
  };
}
