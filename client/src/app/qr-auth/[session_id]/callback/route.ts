import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";

/**
 * /qr-auth/[session_id]/callback
 * Phone এর Google OAuth redirect এখানে আসে।
 * Code exchange করে session পায়, তারপর backend confirm করে session_id page এ redirect করে।
 */
export async function GET(
  request: Request,
  { params }: { params: Promise<{ session_id: string }> },
) {
  const { session_id } = await params;
  const { searchParams, origin } = new URL(request.url);
  const code  = searchParams.get("code");
  const error = searchParams.get("error");

  if (error || !code) {
    return NextResponse.redirect(
      `${origin}/qr-auth/${session_id}?error=${encodeURIComponent(error ?? "missing_code")}`,
    );
  }

  const supabase = await createClient();
  const { data, error: exchangeError } = await supabase.auth.exchangeCodeForSession(code);

  if (exchangeError || !data.session) {
    return NextResponse.redirect(
      `${origin}/qr-auth/${session_id}?error=auth_failed`,
    );
  }

  // Confirm via backend — server-side (no CORS issue here)
  try {
    const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
    await fetch(`${apiUrl}/api/v1/auth/qr/confirm/${session_id}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${data.session.access_token}`,
      },
      body: JSON.stringify({
        access_token:  data.session.access_token,
        refresh_token: data.session.refresh_token,
      }),
    });
  } catch {
    // If backend confirm fails, redirect to page to retry manually
    return NextResponse.redirect(
      `${origin}/qr-auth/${session_id}?error=confirm_failed`,
    );
  }

  // Redirect phone to a "done" page
  return NextResponse.redirect(`${origin}/qr-auth/${session_id}?confirmed=1`);
}
