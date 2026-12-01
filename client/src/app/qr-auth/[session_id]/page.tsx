"use client";

import { useEffect, useState, useRef } from "react";
import { useParams, useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase/client";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type Phase = "idle" | "signing_in" | "confirming" | "done" | "error";

export default function QRAuthPage() {
  const { session_id } = useParams<{ session_id: string }>();
  const router  = useRouter();
  const supabase = createClient();

  const [phase, setPhase]     = useState<Phase>("idle");
  const [message, setMessage] = useState("");
  const confirmedRef = useRef(false);

  // ── On mount: handle callback redirect OR mark scanned ───────────────────
  useEffect(() => {
    if (!session_id) return;

    const searchParams = new URLSearchParams(window.location.search);

    // Server-side callback already confirmed — just show done
    if (searchParams.get("confirmed") === "1") {
      confirmedRef.current = true;
      setPhase("done");
      setMessage("Your desktop is now signed in!");
      return;
    }

    // Error from callback
    const err = searchParams.get("error");
    if (err) {
      setPhase("error");
      setMessage(decodeURIComponent(err));
      return;
    }

    // Tell desktop "QR was scanned"
    fetch(`${API_URL}/api/v1/auth/qr/scan/${session_id}`, { method: "POST" })
      .catch(() => {});  // best-effort

    // Check if phone already has a session
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (session) {
        confirmSession(session.access_token, session.refresh_token ?? "");
      }
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session_id]);

  // ── Google sign-in on phone ───────────────────────────────────────────────
  async function handleGoogleSignIn() {
    setPhase("signing_in");
    setMessage("Redirecting to Google…");

    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: {
        // After Google login, come back to this same page (phone)
        redirectTo: `${window.location.origin}/qr-auth/${session_id}/callback`,
        queryParams: { access_type: "offline", prompt: "consent" },
      },
    });

    if (error) {
      setPhase("error");
      setMessage(error.message);
    }
  }

  // ── Confirm session to desktop ────────────────────────────────────────────
  async function confirmSession(accessToken: string, refreshToken: string) {
    if (confirmedRef.current) return;
    confirmedRef.current = true;

    setPhase("confirming");
    setMessage("Sending login to your desktop…");

    try {
      const res = await fetch(
        `${API_URL}/api/v1/auth/qr/confirm/${session_id}`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${accessToken}`,
          },
          body: JSON.stringify({
            access_token: accessToken,
            refresh_token: refreshToken,
          }),
        },
      );

      if (!res.ok) throw new Error(await res.text());

      setPhase("done");
      setMessage("Your desktop is now signed in!");
    } catch (err: unknown) {
      setPhase("error");
      setMessage(err instanceof Error ? err.message : "Something went wrong");
    }
  }

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-gray-950 px-4">
      <div className="w-full max-w-sm rounded-2xl border border-gray-800 bg-gray-900 p-8 text-center shadow-2xl">

        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-indigo-600 text-2xl">
          🤖
        </div>
        <h1 className="mb-1 text-xl font-bold text-white">Pico Bot</h1>
        <p className="mb-6 text-sm text-gray-400">QR Login — Phone Sign In</p>

        {/* Idle: show sign-in button */}
        {phase === "idle" && (
          <>
            <p className="mb-4 text-sm text-gray-300">
              Sign in with Google on this phone to log in your desktop.
            </p>
            <button
              onClick={handleGoogleSignIn}
              className="flex w-full items-center justify-center gap-3 rounded-lg border border-gray-700 bg-white px-4 py-3 text-sm font-medium text-gray-900 hover:bg-gray-50 active:scale-95 transition-all"
            >
              <GoogleIcon />
              Continue with Google
            </button>
          </>
        )}

        {/* Signing in spinner */}
        {(phase === "signing_in" || phase === "confirming") && (
          <div className="flex flex-col items-center gap-3">
            <div className="h-8 w-8 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent" />
            <p className="text-sm text-gray-400">{message}</p>
          </div>
        )}

        {/* Done */}
        {phase === "done" && (
          <div className="flex flex-col items-center gap-3">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-green-900/40">
              <svg className="h-8 w-8 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            </div>
            <p className="text-sm font-medium text-green-400">{message}</p>
            <p className="text-xs text-gray-500">You can close this tab.</p>
          </div>
        )}

        {/* Error */}
        {phase === "error" && (
          <div className="flex flex-col items-center gap-3">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-red-900/40">
              <svg className="h-8 w-8 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M6 18L18 6M6 6l12 12" />
              </svg>
            </div>
            <p className="text-sm text-red-400">{message}</p>
            <button
              onClick={() => { confirmedRef.current = false; setPhase("idle"); }}
              className="mt-1 rounded-lg border border-gray-700 px-4 py-2 text-xs text-gray-300 hover:border-indigo-500 hover:text-indigo-400 transition-colors"
            >
              Try again
            </button>
          </div>
        )}
      </div>
    </main>
  );
}

function GoogleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
      <path fill="#4285F4" d="M17.64 9.2c0-.637-.057-1.251-.164-1.84H9v3.481h4.844a4.14 4.14 0 0 1-1.796 2.716v2.259h2.908c1.702-1.567 2.684-3.875 2.684-6.615Z"/>
      <path fill="#34A853" d="M9 18c2.43 0 4.467-.806 5.956-2.18l-2.908-2.259c-.806.54-1.837.86-3.048.86-2.344 0-4.328-1.584-5.036-3.711H.957v2.332A8.997 8.997 0 0 0 9 18Z"/>
      <path fill="#FBBC05" d="M3.964 10.71A5.41 5.41 0 0 1 3.682 9c0-.593.102-1.17.282-1.71V4.958H.957A8.996 8.996 0 0 0 0 9c0 1.452.348 2.827.957 4.042l3.007-2.332Z"/>
      <path fill="#EA4335" d="M9 3.58c1.321 0 2.508.454 3.44 1.345l2.582-2.58C13.463.891 11.426 0 9 0A8.997 8.997 0 0 0 .957 4.958L3.964 7.29C4.672 5.163 6.656 3.58 9 3.58Z"/>
    </svg>
  );
}
