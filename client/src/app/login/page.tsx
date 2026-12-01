"use client";

import { useAuth } from "@/hooks/useAuth";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { QRLoginPanel } from "@/components/QRLoginPanel";

type Tab = "google" | "qr";

export default function LoginPage() {
  const { user, loading, signInWithGoogle } = useAuth();
  const router  = useRouter();
  const [tab, setTab] = useState<Tab>("google");

  useEffect(() => {
    if (!loading && user) router.replace("/dashboard");
  }, [user, loading, router]);

  if (loading) return <LoadingScreen />;

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-gray-950 px-4">
      <div className="w-full max-w-sm rounded-2xl border border-gray-800 bg-gray-900 p-8 shadow-2xl">

        {/* Logo */}
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-full bg-indigo-600 text-2xl">
            🤖
          </div>
          <h1 className="text-2xl font-bold text-white">Pico Bot</h1>
          <p className="mt-1 text-sm text-gray-400">Sign in to continue</p>
        </div>

        {/* Tab switcher */}
        <div className="mb-6 flex rounded-xl bg-gray-800 p-1">
          <TabButton active={tab === "google"} onClick={() => setTab("google")}>
            Google
          </TabButton>
          <TabButton active={tab === "qr"} onClick={() => setTab("qr")}>
            QR Code
          </TabButton>
        </div>

        {/* Tab content */}
        {tab === "google" ? (
          <div className="flex flex-col gap-4">
            <button
              onClick={signInWithGoogle}
              className="flex w-full items-center justify-center gap-3 rounded-lg border border-gray-700 bg-white px-4 py-3 text-sm font-medium text-gray-900 transition-all hover:bg-gray-50 hover:shadow-md active:scale-95"
            >
              <GoogleIcon />
              Continue with Google
            </button>
            <p className="text-center text-xs text-gray-500">
              You will be redirected to Google to sign in.
            </p>
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            <QRLoginPanel />
            <p className="text-center text-xs text-gray-500">
              Open on your phone, scan & sign in with Google there.
            </p>
          </div>
        )}

        <p className="mt-6 text-center text-xs text-gray-600">
          By signing in you agree to our{" "}
          <span className="cursor-pointer text-indigo-400 hover:underline">Terms</span>.
        </p>
      </div>
    </main>
  );
}

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className={`flex-1 rounded-lg py-2 text-sm font-medium transition-all ${
        active
          ? "bg-indigo-600 text-white shadow"
          : "text-gray-400 hover:text-white"
      }`}
    >
      {children}
    </button>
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

function LoadingScreen() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gray-950">
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-indigo-600 border-t-transparent" />
    </div>
  );
}
