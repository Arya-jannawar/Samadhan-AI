import { useSyncExternalStore } from "react";
import {
  Link,
  Navigate,
  Outlet,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { LockKeyhole } from "lucide-react";
import { session, api } from "./api";
import { profile } from "./contracts";
import { Button } from "./components/ui/button";
import { Field, Notice, useAction } from "./common";
import { useLang } from "./i18n";
export function Protected() {
  const me = useSyncExternalStore(session.subscribe, session.get),
    loc = useLocation();
  return me ? (
    <Outlet key={me.id} />
  ) : (
    <Navigate to="/login" replace state={{ to: loc.pathname }} />
  );
}
export function Auth({ registering = false }: { registering?: boolean }) {
  const { t } = useLang(),
    nav = useNavigate(),
    loc = useLocation(),
    a = useAction();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<{ display_name: string; email: string; password: string }>();
  const to =
    typeof loc.state?.to === "string" &&
    /^\/(?:intake|draft|track|dashboard)(?:\/|$)/.test(loc.state.to)
      ? loc.state.to
      : "/dashboard";
  return (
    <section className="auth panel">
      <div className="symbol">
        <LockKeyhole />
      </div>
      <h1>{t(registering ? "register" : "login")}</h1>
      <p>{t("authNote")}</p>
      {loc.state?.created && <p role="status">{t("created")}</p>}
      <form
        noValidate
        onSubmit={handleSubmit((v) =>
          a.act(async () => {
            if (registering) {
              await api("/auth/register", profile, { method: "POST", body: v });
              nav("/login", { replace: true, state: { created: true, to } });
            } else {
              await session.login(v.email, v.password);
              nav(to, { replace: true });
            }
          }),
        )}
      >
        {registering && (
          <Field label={t("name")}>
            <input
              autoComplete="name"
              maxLength={255}
              aria-invalid={!!errors.display_name}
              {...register("display_name", { validate: (v) => !!v.trim() })}
            />
          </Field>
        )}
        <Field label={t("email")}>
          <input
            type="email"
            autoComplete="username"
            maxLength={320}
            aria-invalid={!!errors.email}
            {...register("email", {
              validate: (v) => z.email().safeParse(v).success,
            })}
          />
        </Field>
        <Field label={t("password")}>
          <input
            type="password"
            autoComplete={registering ? "new-password" : "current-password"}
            aria-invalid={!!errors.password}
            {...register("password", {
              required: true,
              minLength: registering ? 12 : 1,
              maxLength: 128,
            })}
          />
        </Field>
        {registering && <small>{t("passwordHint")}</small>}
        {Object.keys(errors).length > 0 && <p role="alert">{t("required")}</p>}
        <Notice error={a.error} login />
        <Button disabled={a.pending}>
          {t(a.pending ? "wait" : registering ? "register" : "login")}
        </Button>
      </form>
      <p>
        {t(registering ? "existing" : "newAccount")}{" "}
        <Link to={registering ? "/login" : "/register"} state={{ to }}>
          {t(registering ? "login" : "register")}
        </Link>
      </p>
    </section>
  );
}
