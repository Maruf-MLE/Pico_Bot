import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";

/**
 * /auth/callback — Supabase Google OAuth এর পরে এখানে redirect আসে।
 * PKCE code exchange করে session cookie সেট করে, তারপর backend verify করে dashboard এ পাঠায়।
 */
export async function GET(request: Request) {
  const { searchParams, origin } = new URL(request.url);
  const code = searchParams.get("code");
  const error = searchParams.get("error");
  const next = searchParams.get("next") ?? "/dashboard";

  // OAuth error
  if (error) {
    console.error("[auth/callback] OAuth error:", error);
    return NextResponse.redirect(`${origin}/login?error=${encodeURIComponent(error)}`);
  }

  if (!code) {
    return NextResponse.redirect(`${origin}/login?error=missing_code`);
  }

  const supabase = await createClient();

  // PKCE code → session exchange
  const { data, error: exchangeError } = await supabase.auth.exchangeCodeForSession(code);

  if (exchangeError || !data.session) {
    console.error("[auth/callback] Code exchange failed:", exchangeError?.message);
    return NextResponse.redirect(`${origin}/login?error=auth_failed`);
  }

  // Backend এ token verify করে (optional — backend-side user record তৈরির জন্য)
  try {
    const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
    await fetch(`${apiUrl}/api/v1/auth/verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ access_token: data.session.access_token }),
    });
  } catch (err) {
    // Backend down হলেও login সফল হবে — শুধু warn করো
    console.warn("[auth/callback] Backend verify warning:", err);
  }

  return NextResponse.redirect(`${origin}${next}`);
}
