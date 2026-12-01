"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase/client";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type QRPhase =
  | "loading"   // fetching QR from backend
  | "ready"     // showing QR, waiting for scan
  | "scanned"   // phone scanned, waiting for Google login
  | "confirmed" // login done — redirecting
  | "expired"   // 5 min timeout
  | "error";

interface QRData {
  session_id: string;
  qr_image_b64: string;
  expires_in: number;
}

export function QRLoginPanel() {
  const router = useRouter();
  const supabase = createClient();

  const [phase, setPhase]     = useState<QRPhase>("loading");
  const [qrData, setQrData]   = useState<QRData | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(300);

  const sseRef      = useRef<EventSource | null>(null);
  const timerRef    = useRef<ReturnType<typeof setInterval> | null>(null);
  const mountedRef  = useRef(true);

  // ── Cleanup ────────────────────────────────────────────────────────────────
  const cleanup = useCallback(() => {
    sseRef.current?.close();
    sseRef.current = null;
    if (timerRef.current) clearInterval(timerRef.current);
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cleanup();
    };
  }, [cleanup]);

  // ── Fetch QR + open SSE ────────────────────────────────────────────────────
  const startQRSession = useCallback(async () => {
    cleanup();
    if (mountedRef.current) {
      setPhase("loading");
      setSecondsLeft(300);
    }

    try {
      const res = await fetch(`${API_URL}/api/v1/auth/qr/create`, {
        method: "POST",
      });
      if (!res.ok) throw new Error("Failed to create QR session");
      const data: QRData = await res.json();

      if (!mountedRef.current) return;
      setQrData(data);
      setPhase("ready");

      // Countdown timer
      timerRef.current = setInterval(() => {
        setSecondsLeft((s) => {
          if (s <= 1) {
            cleanup();
            if (mountedRef.current) setPhase("expired");
            return 0;
          }
          return s - 1;
        });
      }, 1000);

      // SSE status stream
      const sse = new EventSource(
        `${API_URL}/api/v1/auth/qr/status/${data.session_id}`,
      );
      sseRef.current = sse;

      sse.onmessage = async (e) => {
        if (!mountedRef.current) return;
        const payload = JSON.parse(e.data) as {
          status: string;
          access_token?: string;
          refresh_token?: string;
          user_email?: string;
        };

        if (payload.status === "scanned") {
          setPhase("scanned");
        }

        if (payload.status === "confirmed" && payload.access_token && payload.refresh_token) {
          cleanup();
          setPhase("confirmed");

          // Set session in Supabase client using the tokens from phone
          await supabase.auth.setSession({
            access_token: payload.access_token,
            refresh_token: payload.refresh_token,
          });

          router.replace("/dashboard");
        }

        if (payload.status === "expired") {
          cleanup();
          if (mountedRef.current) setPhase("expired");
        }
      };

      sse.onerror = () => {
        cleanup();
        if (mountedRef.current) setPhase("error");
      };
    } catch {
      if (mountedRef.current) setPhase("error");
    }
  }, [cleanup, router, supabase]);

  useEffect(() => {
    startQRSession();
  }, [startQRSession]);

  // ── Render ─────────────────────────────────────────────────────────────────
  return (
    <div className="flex flex-col items-center gap-4">
      {/* QR image area */}
      <div className="relative flex h-52 w-52 items-center justify-center rounded-2xl bg-gray-100 overflow-hidden">
        {phase === "loading" && (
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent" />
        )}

        {(phase === "ready" || phase === "scanned") && qrData && (
          <>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={`data:image/png;base64,${qrData.qr_image_b64}`}
              alt="QR Code"
              className={`h-full w-full object-contain transition-all duration-300 ${
                phase === "scanned" ? "opacity-30 blur-[1px]" : ""
              }`}
            />
            {phase === "scanned" && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2">
                <div className="h-8 w-8 animate-spin rounded-full border-4 border-indigo-500 border-t-transparent" />
                <p className="text-xs font-medium text-gray-700">Signing in…</p>
              </div>
            )}
          </>
        )}

        {phase === "confirmed" && (
          <div className="flex flex-col items-center gap-2 text-green-600">
            <svg className="h-12 w-12" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
            </svg>
            <span className="text-sm font-medium">Done!</span>
          </div>
        )}

        {(phase === "expired" || phase === "error") && (
          <div className="flex flex-col items-center gap-2 text-gray-400">
            <svg className="h-10 w-10" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <span className="text-xs">{phase === "expired" ? "Expired" : "Connection error"}</span>
          </div>
        )}
      </div>

      {/* Status text */}
      <div className="text-center text-sm">
        {phase === "loading"   && <p className="text-gray-400">Generating QR code…</p>}
        {phase === "ready"     && (
          <p className="text-gray-400">
            Scan with your phone to sign in
            <br />
            <span className="text-xs text-gray-500">
              Expires in {Math.floor(secondsLeft / 60)}:{String(secondsLeft % 60).padStart(2, "0")}
            </span>
          </p>
        )}
        {phase === "scanned"   && <p className="text-indigo-400">QR scanned — complete sign in on your phone</p>}
        {phase === "confirmed" && <p className="text-green-400">Signed in! Redirecting…</p>}
        {(phase === "expired" || phase === "error") && (
          <button
            onClick={startQRSession}
            className="mt-1 rounded-lg border border-gray-700 px-4 py-1.5 text-xs text-gray-300 hover:border-indigo-500 hover:text-indigo-400 transition-colors"
          >
            Generate new QR
          </button>
        )}
      </div>
    </div>
  );
}
