import { redirect } from "next/navigation";
import Image from "next/image";
import { createClient } from "@/lib/supabase/server";
import { SignOutButton } from "@/components/SignOutButton";
import { VoiceBot } from "@/components/VoiceBot";

/**
 * Protected Server Component — session না থাকলে login এ redirect করে।
 */
export default async function DashboardPage() {
  const supabase = await createClient();
  const { data: { user }, error } = await supabase.auth.getUser();

  if (error || !user) {
    redirect("/login");
  }

  const meta = user.user_metadata;
  const fullName: string = meta?.full_name ?? meta?.name ?? "User";
  const avatarUrl: string | null = meta?.avatar_url ?? meta?.picture ?? null;
  const email: string = user.email ?? "";

  // Stable session ID per user (same session across page refreshes)
  const sessionId = `pico-${user.id}`;

  return (
    <main className="min-h-screen bg-gray-950 p-6">
      <div className="mx-auto max-w-2xl space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-semibold text-white">Dashboard</h1>
          <SignOutButton />
        </div>

        {/* User card */}
        <div className="rounded-2xl border border-gray-800 bg-gray-900 p-6">
          <div className="flex items-center gap-4">
            {avatarUrl ? (
              <Image
                src={avatarUrl}
                alt={fullName}
                width={64}
                height={64}
                className="rounded-full ring-2 ring-indigo-500"
              />
            ) : (
              <div className="flex h-16 w-16 items-center justify-center rounded-full bg-indigo-600 text-2xl font-bold text-white">
                {fullName.charAt(0).toUpperCase()}
              </div>
            )}
            <div>
              <p className="text-lg font-semibold text-white">{fullName}</p>
              <p className="text-sm text-gray-400">{email}</p>
              <span className="mt-1 inline-block rounded-full bg-indigo-900/50 px-2 py-0.5 text-xs text-indigo-300">
                Google
              </span>
            </div>
          </div>

          <div className="mt-6 grid grid-cols-2 gap-3">
            <InfoCard label="User ID" value={user.id.slice(0, 8) + "..."} />
            <InfoCard
              label="Verified"
              value={user.email_confirmed_at ? "Yes" : "No"}
            />
            <InfoCard
              label="Signed in"
              value={new Date(user.last_sign_in_at ?? "").toLocaleString()}
            />
            <InfoCard label="Provider" value="Google OAuth" />
          </div>
        </div>

        {/* Voice Bot */}
        <VoiceBot sessionId={sessionId} />
      </div>
    </main>
  );
}

function InfoCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-gray-800/60 p-3">
      <p className="text-xs text-gray-400">{label}</p>
      <p className="mt-0.5 truncate text-sm font-medium text-white">{value}</p>
    </div>
  );
}
