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
import { ProductPreview } from "./landing";
import { PendingRegistration } from "./pendingRegistration";

export function Protected() {
  const me = useSyncExternalStore(session.subscribe, session.get),
    loc = useLocation();
  return me ? (
    <div key={me.id}>
      <PendingRegistration actor={me.id} />
      <Outlet />
    </div>
  ) : (
    <Navigate to="/login" replace state={{ to: loc.pathname + loc.search }} />
  );
}

export function Auth({ registering = false }: { registering?: boolean }) {
  const { t, tr } = useLang(),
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
    /^\/(?:intake|draft|track|dashboard|whatsapp-sandbox|citizen)(?:\/|\?|$)/.test(loc.state.to)
      ? loc.state.to
      : "/dashboard";
  return (
    <section className="auth-split">
      <div className="auth-intro">
        <p className="product-kicker">{t("portal")}</p>
        <p className="product-title">{tr("From report to resolution", "शिकायत से समाधान तक", "तक्रारीपासून समाधानापर्यंत")}</p>
        <ProductPreview />
      </div>
      <div className="auth-form">
          <span className="tile-icon mb-4"><LockKeyhole /></span>
          <h1 className="product-title">{t(registering ? "register" : "login")}</h1>
          <p>{t("authNote")}</p>
          {loc.state?.created && (
            <p
              role="status"
              className="mb-4 rounded-[var(--radius-gov)] border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-900"
            >
              {t("created")}
            </p>
          )}
          <form
            noValidate
            className="space-y-1"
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
            {registering && (
              <small className="mb-3 block text-xs text-gov-muted">
                {t("passwordHint")}
              </small>
            )}
            {Object.keys(errors).length > 0 && (
              <p role="alert" className="text-sm text-red-700">
                {t("required")}
              </p>
            )}
            <Notice error={a.error} login />
            <Button className="mt-2 w-full" disabled={a.pending}>
              {t(a.pending ? "wait" : registering ? "register" : "login")}
            </Button>
          </form>
          <p className="mt-5 text-center text-sm text-gov-muted">
            {t(registering ? "existing" : "newAccount")}{" "}
            <Link
              className="font-semibold text-gov-blue hover:underline"
              to={registering ? "/login" : "/register"}
              state={{ to }}
            >
              {t(registering ? "login" : "register")}
            </Link>
          </p>
      </div>
    </section>
  );
}
