"use client";

import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase/client";
import { logoutFromBackend } from "@/lib/api";

export function SignOutButton() {
  const router = useRouter();
  const supabase = createClient();

  async function handleSignOut() {
    // 1. Backend session revoke (best-effort)
    try {
      const { data: { session } } = await supabase.auth.getSession();
      if (session?.access_token) {
        await logoutFromBackend(session.access_token);
      }
    } catch (_err) {
      // ignore
    }

    // 2. Supabase client-side sign out
    await supabase.auth.signOut();
    router.replace("/login");
  }

  return (
    <button
      onClick={handleSignOut}
      className="rounded-lg border border-gray-700 px-4 py-2 text-sm text-gray-300 transition-colors hover:border-red-500 hover:text-red-400"
    >
      Sign out
    </button>
  );
}
