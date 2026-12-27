import { useState, lazy, Suspense } from "react";
import { Routes, Route, Navigate, Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  ArrowLeft,
  Eye,
  EyeOff,
  LogOut,
  ShieldCheck,
} from "lucide-react";
import { useForm, type UseFormRegisterReturn } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  getProfile,
  submitAccount,
  SessionExpired,
  type Profile,
} from "./api/auth";
import AlertNotice from "./AlertNotice";
import LiveLogs from "./LiveLogs";
import App from "./App";
import Applications from "./Applications";
import Explorer from "./Explorer";
import "./session.css";

const Reports = lazy(() => import("./Reports"));
const Assistant = lazy(() => import("./Assistant"));
const Incidents = lazy(() => import("./Incidents"));
const ML=lazy(()=>import("./MachineLearning"))
const Alerts = lazy(() => import("./Alerts"));
const Rankings = lazy(() => import("./Rankings"));
const Dashboard = lazy(() => import("./Dashboard"));
type Mode = "login" | "register" | "change-password";
type Update = (user: Profile | null, message?: string) => Promise<void>;
const email = z.string().trim().email("Enter a valid email address.");
const newPassword = z
  .string()
  .min(15, "Use at least 15 characters.")
  .max(128, "Use at most 128 characters.");
const required = z.string().min(1, "Enter your password.").max(128);
function schema(mode: Mode) {
  return z.object({
    full_name:
      mode === "register"
        ? z.string().trim().min(1, "Enter your name.").max(100)
        : z.string().optional(),
    email: mode === "change-password" ? z.string().optional() : email,
    password: mode === "login" ? required : newPassword,
    current_password:
      mode === "change-password" ? required : z.string().optional(),
  });
}

function PasswordField({
  label,
  field,
  error,
  fresh = false,
}: {
  label: string;
  field: UseFormRegisterReturn;
  error?: string;
  fresh?: boolean;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div>
      <label htmlFor={field.name}>{label}</label>
      <div className="password-wrap">
        <input
          id={field.name}
          {...field}
          type={visible ? "text" : "password"}
          autoComplete={fresh ? "new-password" : "current-password"}
          aria-invalid={!!error}
        />
        <button
          type="button"
          onClick={() => setVisible(!visible)}
          aria-label={(visible ? "Hide " : "Show ") + label.toLowerCase()}
        >
          {visible ? <EyeOff /> : <Eye />}
        </button>
      </div>
      {error ? (
        <p className="bad" role="alert">
          {error}
        </p>
      ) : fresh ? (
        <p className="hint">Use 15–128 characters. A passphrase works well.</p>
      ) : null}
    </div>
  );
}

function AccountForm({ mode, update }: { mode: Mode; update: Update }) {
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    setError,
  } = useForm({ resolver: zodResolver(schema(mode)) });
  const change = mode === "change-password";
  const signup = mode === "register";
  const submit = handleSubmit(async (data) => {
    try {
      const result = await submitAccount(
        mode,
        change
          ? {
              current_password: data.current_password,
              new_password: data.password,
            }
          : data,
      );
      await update(
        result,
        change
          ? "Password changed. Sign in with your new password."
          : undefined,
      );
    } catch (e) {
      if (e instanceof SessionExpired) {
        await update(
          null,
          "Session expired. Sign in before changing your password.",
        );
        return;
      }
      setError("root", {
        message: e instanceof Error ? e.message : "Please try again.",
      });
    }
  });
  return (
    <form noValidate onSubmit={submit}>
      {signup && (
        <div>
          <label htmlFor="name">Full name</label>
          <input
            id="name"
            autoComplete="name"
            {...register("full_name")}
            maxLength={100}
            aria-invalid={!!errors.full_name}
          />
          {errors.full_name && (
            <p role="alert" className="bad">
              {errors.full_name.message}
            </p>
          )}
        </div>
      )}
      {change ? (
        <PasswordField
          label="Current password"
          field={register("current_password")}
          error={errors.current_password?.message}
        />
      ) : (
        <div>
          <label htmlFor="email">Email address</label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            placeholder="you@example.com"
            {...register("email")}
            aria-invalid={!!errors.email}
          />
          {errors.email && (
            <p role="alert" className="bad">
              {errors.email.message}
            </p>
          )}
        </div>
      )}
      <PasswordField
        label={change ? "New password" : "Password"}
        field={register("password")}
        fresh={mode !== "login"}
        error={errors.password?.message}
      />
      {errors.root && (
        <p role="alert" className="bad">
          {errors.root.message}
        </p>
      )}
      <button className="refresh submit" disabled={isSubmitting}>
        {isSubmitting
          ? "Please wait…"
          : change
            ? "Change password"
            : signup
              ? "Create account"
              : "Sign in"}
        <ArrowRight size={17} />
      </button>
    </form>
  );
}

function Brand() {
  return (
    <div className="brand">
      <span className="logo">
        <Activity size={23} />
      </span>
      <span>
        LogMind <b>AI</b>
      </span>
    </div>
  );
}

function Welcome({
  signup,
  update,
  message,
}: {
  signup: boolean;
  update: Update;
  message: string;
}) {
  return (
    <div className="welcome">
      <div className="visual">
        <Brand />
        <div className="intro">
          <div className="eyebrow">LOCAL OBSERVABILITY</div>
          <h1>
            System health,
            <br />
            <em>at a glance.</em>
          </h1>
          <p>
            Check the connection from your browser to FastAPI and SQLite in one
            workspace.
          </p>
        </div>
        <svg
          aria-hidden="true"
          className="signal"
          viewBox="0 0 700 310"
          preserveAspectRatio="none"
        >
          <defs>
            <linearGradient id="wave">
              <stop stopColor="#5144ff" />
              <stop offset=".55" stopColor="#b4aaff" />
              <stop offset="1" stopColor="#36d4fa" />
            </linearGradient>
          </defs>
          {Array.from({ length: 38 }, (_, i) => (
            <path
              key={i}
              fill="none"
              stroke="url(#wave)"
              strokeWidth="1.2"
              opacity={0.86 - i * 0.018}
              d={`M-5 ${144 + i * 3} Q 92 ${154 + i * 3} 166 ${110 + i * 3} T 300 ${128 + i * 3} C 456 ${270 - i * 4} 453 ${-110 + i * 5} 580 ${60 + i * 4} S 704 ${91 + i * 3} 738 110`}
            />
          ))}
        </svg>
      </div>
      <div className="entry">
        <div>
          <h1>{signup ? "Create your account" : "Welcome back"}</h1>
          <p>
            {signup
              ? "Join this local workspace as a developer."
              : "Sign in to your LogMind AI workspace."}
          </p>
          {message && !signup && (
            <p className="notice" role="status">
              {message}
            </p>
          )}
          <AccountForm
            key={String(signup)}
            mode={signup ? "register" : "login"}
            update={update}
          />
          <p className="switch">
            {signup ? "Already have an account? " : "New to LogMind AI? "}
            <Link to={signup ? "/login" : "/register"}>
              {signup ? "Sign in" : "Create account"}
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}

function Account({ user, update }: { user: Profile; update: Update }) {
  const [error, setError] = useState("");
  const [signingOut, setSigningOut] = useState(false);
  async function logout(all = false) {
    setSigningOut(true);
    setError("");
    try {
      await submitAccount(all ? "logout-all" : "logout", {});
      await update(null, all ? "Signed out on all devices." : "Signed out.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Sign out failed.");
      setSigningOut(false);
    }
  }
  return (
    <main className="account">
      <Link to="/">
        <ArrowLeft size={17} />
        System health
      </Link>
      <div className="card">
        <h2>
          <ShieldCheck />
          Account security
        </h2>
        <div className="profile">
          <div>
            <strong>{user.full_name}</strong>
            <p>{user.email}</p>
            <code>{user.role}</code>
          </div>
          <button disabled={signingOut} onClick={() => void logout()}>
            <LogOut size={16} />
            Sign out
          </button>
        </div>
        {error && (
          <p role="alert" className="bad">
            {error}
          </p>
        )}
        <div className="security">
          <h3>Browser sessions</h3>
          <p>End all sessions, including this one. Application API keys stay active.</p>
          <button className="refresh mt-4" disabled={signingOut} onClick={() => void logout(true)}>
            End all sessions
          </button>
        </div>
        <div className="security">
          <h3>Change password</h3>
          <p>Changing your password signs you out on every device.</p>
          <AccountForm mode="change-password" update={update} />
        </div>
      </div>
    </main>
  );
}

export default function Session() {
  const cache = useQueryClient();
  const navigate = useNavigate();
  const [message, setMessage] = useState("");
  const {
    data: user,
    isPending,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["me"],
    queryFn: ({ signal }) => getProfile(signal),
    retry: false,
    refetchInterval: 30000,
  });
  const update: Update = async (user, message = "") => {
    await cache.cancelQueries();
    cache.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
    cache.setQueryData(["me"], user);
    setMessage(message);
    navigate(user ? "/" : "/login", { replace: true });
  };
  if (isPending) return <main role="status">Checking session…</main>;
  if (isError)
    return (
      <main>
        <p role="alert">
          Unable to check your session. Is the backend running?
        </p>
        <button className="refresh mt-4" onClick={() => void refetch()}>
          Retry
        </button>
      </main>
    );
  return (
    <>
      {user && <AlertNotice key={user.id} user={user.id} />}
      <Routes>
        {user ? (
          <>
            <Route
              path="/reports"
              element={
                <App reports key={user.id}>
                  <Suspense
                    fallback={<main role="status">Loading reports…</main>}
                  >
                    <Reports user={user.id} writer={user.role !== "viewer"} />
                  </Suspense>
                </App>
              }
            />
            <Route
              path="/assistant"
              element={
                <App assistant key={user.id}>
                  <Suspense
                    fallback={<main role="status">Loading assistant…</main>}
                  >
                    <Assistant user={user.id} />
                  </Suspense>
                </App>
              }
            />
            <Route
              path="/incidents"
              element={
                <App incidents key={user.id}>
                  <Suspense
                    fallback={<main role="status">Loading incidents…</main>}
                  >
                    <Incidents
                      user={user.id}
                      writer={user.role !== "viewer"}
                    />
                  </Suspense>
                </App>
              }
            />
            <Route
              path="/ml" element={<App ml key={user.id}><Suspense fallback={<main role="status">Loading models…</main>}><ML user={user.id} writer={user.role!=="viewer"}/></Suspense></App>}/>
              <Route path="/alerts"
              element={
                <App alerts key={user.id}>
                  <Suspense
                    fallback={<main role="status">Loading alerts…</main>}
                  >
                    <Alerts user={user.id} writer={user.role !== "viewer"} />
                  </Suspense>
                </App>
              }
            />
            <Route
              path="/analytics"
              element={
                <App dashboard key={user.id}>
                  <Suspense
                    fallback={<main role="status">Loading rankings…</main>}
                  >
                    <Rankings user={user.id} />
                  </Suspense>
                </App>
              }
            />
            <Route
              path="/dashboard"
              element={
                <App dashboard key={user.id}>
                  <Suspense
                    fallback={<main role="status">Loading dashboard…</main>}
                  >
                    <Dashboard user={user.id} />
                  </Suspense>
                </App>
              }
            />
            <Route
              path="/live"
              element={
                <App live key={user.id}>
                  <LiveLogs user={user.id} />
                </App>
              }
            />
            <Route path="/" element={<App key={user.id} />} />
            <Route
              path="/logs"
              element={
                <App explorer key={user.id}>
                  <Explorer user={user.id} />
                </App>
              }
            />
            <Route
              path="/applications/:id?"
              element={
                <App key={user.id}>
                  <Applications user={user} />
                </App>
              }
            />
            <Route
              path="/account"
              element={<Account user={user} update={update} />}
            />
          </>
        ) : (
          <>
            <Route
              path="/login"
              element={
                <Welcome signup={false} message={message} update={update} />
              }
            />
            <Route
              path="/register"
              element={<Welcome signup message="" update={update} />}
            />
          </>
        )}
        <Route
          path="*"
          element={<Navigate to={user ? "/" : "/login"} replace />}
        />
      </Routes>
    </>
  );
}
