import { Lock, Mail, ShieldCheck } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import solarSweeperMark from "../assets/mark-for-light-bg.svg";
import solarFieldImage from "../assets/solar-field-login.jpg";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";
import { useToast } from "../hooks/useToast";

interface LocationState {
  from?: string;
}

export function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState("");
  const [demo, setDemo] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const { isAuthenticated, login } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as LocationState | null;

  useEffect(() => {
    api<{ mode: string }>("/health").then((health) => setDemo(health.mode === "demo")).catch(() => {});
  }, []);

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(email, password, remember);
      addToast("Login successful", "Welcome to Solar Sweeper operations.", "success");
      navigate(state?.from ?? "/dashboard", { replace: true });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Sign-in failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="grid min-h-screen bg-slate-100 lg:grid-cols-[1.05fr_0.95fr]">
      <section className="relative hidden overflow-hidden bg-navy-900 lg:block">
        <img
          src={solarFieldImage}
          alt="Solar panel array in a green field"
          className="h-full min-h-screen w-full object-cover"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-navy-900/35 via-transparent to-transparent" />
      </section>
      <section className="flex items-center justify-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-md">
          <div className="mb-7 text-center">
            <img src={solarSweeperMark} alt="" className="mx-auto h-14 w-14 object-contain" />
            <h1 className="mt-4 text-3xl font-bold text-slate-950">Solar Sweeper</h1>
            <p className="mt-2 text-sm leading-6 text-slate-600">
              Solar monitoring and cleaning
            </p>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-2xl shadow-slate-200/70">
            <div className="mb-6 flex items-center gap-3">
              <div className="rounded-lg bg-blue-50 p-3 text-blue-700">
                <ShieldCheck className="h-6 w-6" />
              </div>
              <div>
                <h2 className="text-2xl font-bold text-slate-950">Operator Login</h2>
                <p className="text-sm text-slate-500">Access the control dashboard</p>
              </div>
            </div>
            <form onSubmit={handleSubmit} className="space-y-4">
              <label className="block">
                <span className="text-sm font-semibold text-slate-700">Email</span>
                <span className="mt-2 flex items-center rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 transition focus-within:border-blue-400 focus-within:bg-white focus-within:ring-2 focus-within:ring-blue-100">
                  <Mail className="h-4 w-4 flex-none text-slate-400" />
                  <input
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    required
                    type="email"
                    className="ml-2 w-full min-w-0 bg-transparent text-sm outline-none"
                    autoComplete="email"
                  />
                </span>
              </label>
              <label className="block">
                <span className="text-sm font-semibold text-slate-700">Password</span>
                <span className="mt-2 flex items-center rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 transition focus-within:border-blue-400 focus-within:bg-white focus-within:ring-2 focus-within:ring-blue-100">
                  <Lock className="h-4 w-4 flex-none text-slate-400" />
                  <input
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    required
                    type="password"
                    className="ml-2 w-full min-w-0 bg-transparent text-sm outline-none"
                    autoComplete="current-password"
                  />
                </span>
              </label>
              <div className="flex items-center justify-between gap-4 text-sm">
                <label className="flex items-center gap-2 font-semibold text-slate-700">
                  <input
                    type="checkbox"
                    checked={remember}
                    onChange={(event) => setRemember(event.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-blue-600"
                  />
                  Remember me
                </label>
              </div>
              {error ? <p className="rounded-lg bg-red-50 px-3 py-2 text-sm font-semibold text-red-700">{error}</p> : null}
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-lg bg-blue-600 px-4 py-3 text-sm font-bold text-white shadow-lg shadow-blue-600/20 hover:bg-blue-700"
              >
                {submitting ? "Signing in…" : "Login"}
              </button>
            </form>
            {demo ? (
              <button type="button" onClick={() => { setEmail("admin@solarsweeper.com"); setPassword("admin123"); }}
                className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm font-semibold text-blue-700">
                Fill demo credentials
              </button>
            ) : null}
          </div>
        </div>
      </section>
    </main>
  );
}
