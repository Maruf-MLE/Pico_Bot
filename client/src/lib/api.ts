import type { AuthResponse, UserProfile } from "@/types/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// ── AI / Voice Bot ─────────────────────────────────────────────────────────

export interface AudioChatResult {
  transcript: string;
  answer: string;
  session_id: string;
}

/**
 * Sends a recorded audio blob to POST /api/v1/ai/audio-chat.
 * Returns the transcript (what the user said) and the AI answer.
 */
export async function audioChatWithBackend({
  audioBlob,
  sessionId,
  accessToken,
  encoding = "WEBM_OPUS",
  languageCode = "en-US",
  sampleRate = 16000,
}: {
  audioBlob: Blob;
  sessionId: string;
  accessToken: string;
  encoding?: string;
  languageCode?: string;
  sampleRate?: number;
}): Promise<AudioChatResult> {
  const form = new FormData();
  form.append("audio", audioBlob, "recording.webm");
  form.append("session_id", sessionId);
  form.append("language_code", languageCode);
  form.append("encoding", encoding);
  form.append("sample_rate", String(sampleRate));

  const res = await fetch(`${API_URL}/api/v1/ai/audio-chat`, {
    method: "POST",
    headers: { Authorization: `Bearer ${accessToken}` },
    body: form,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Unknown error" }));
    throw new Error(err.detail ?? "Audio chat request failed");
  }

  return res.json() as Promise<AudioChatResult>;
}

/**
 * FastAPI backend এ Supabase access_token পাঠিয়ে verify করে UserProfile পায়।
 * Google sign-in callback এর পরে ডাকা হয়।
 */
export async function verifyTokenWithBackend(
  accessToken: string,
): Promise<AuthResponse> {
  const res = await fetch(`${API_URL}/api/v1/auth/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ access_token: accessToken }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Unknown error" }));
    throw new Error(err.detail ?? "Backend verification failed");
  }

  return res.json() as Promise<AuthResponse>;
}

/**
 * Protected backend endpoint — user profile পড়ে।
 * Authorization: Bearer <token> header পাঠায়।
 */
export async function fetchMe(accessToken: string): Promise<UserProfile> {
  const res = await fetch(`${API_URL}/api/v1/auth/me`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });

  if (!res.ok) {
    throw new Error("Unauthorized");
  }

  return res.json() as Promise<UserProfile>;
}

/**
 * Backend এ server-side logout — সব session revoke করে।
 */
export async function logoutFromBackend(accessToken: string): Promise<void> {
  await fetch(`${API_URL}/api/v1/auth/logout`, {
    method: "POST",
    headers: { Authorization: `Bearer ${accessToken}` },
  });
}
