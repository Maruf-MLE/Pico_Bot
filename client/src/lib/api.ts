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
 * Streaming version: Sends audio blob and streams the AI response in real-time.
 * Uses Server-Sent Events (SSE) for faster perceived response.
 */
export async function audioChatStreamWithBackend({
  audioBlob,
  sessionId,
  accessToken,
  encoding = "WEBM_OPUS",
  languageCode = "en-US",
  sampleRate = 16000,
  onTranscript,
  onChunk,
  onComplete,
  onError,
}: {
  audioBlob: Blob;
  sessionId: string;
  accessToken: string;
  encoding?: string;
  languageCode?: string;
  sampleRate?: number;
  onTranscript?: (transcript: string) => void;
  onChunk?: (chunk: string) => void;
  onComplete?: (fullAnswer: string) => void;
  onError?: (error: string) => void;
}): Promise<void> {
  const form = new FormData();
  form.append("audio", audioBlob, "recording.webm");
  form.append("session_id", sessionId);
  form.append("language_code", languageCode);
  form.append("encoding", encoding);
  form.append("sample_rate", String(sampleRate));

  const res = await fetch(`${API_URL}/api/v1/ai/audio-chat-stream`, {
    method: "POST",
    headers: { Authorization: `Bearer ${accessToken}` },
    body: form,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Unknown error" }));
    onError?.(err.detail ?? "Audio chat request failed");
    throw new Error(err.detail ?? "Audio chat request failed");
  }

  const reader = res.body?.getReader();
  const decoder = new TextDecoder();
  let fullAnswer = "";

  if (!reader) {
    onError?.("No response stream");
    throw new Error("No response stream");
  }

  try {
    let buffer = "";
    let chunkNumber = 0;
    console.log("🔵 Starting SSE stream processing...");
    
    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        console.log("✅ Stream done. Total answer length:", fullAnswer.length);
        break;
      }

      // Decode and add to buffer
      const decodedChunk = decoder.decode(value, { stream: true });
      console.log(`📦 Received chunk #${++chunkNumber}:`, decodedChunk.substring(0, 100));
      buffer += decodedChunk;
      
      // Process complete lines
      const lines = buffer.split("\n");
      // Keep the last incomplete line in buffer
      buffer = lines.pop() || "";
      console.log(`📋 Processing ${lines.length} lines, buffer size: ${buffer.length}`);

      for (const line of lines) {
        if (line.startsWith("data: ")) {
          const data = line.slice(6).trim();
          if (!data) {
            console.log("⚠️ Empty data line, skipping");
            continue;
          }

          console.log(`🔍 Parsing SSE data:`, data.substring(0, 100));
          try {
            const parsed = JSON.parse(data);
            console.log("✅ Parsed SSE event:", { type: parsed.type, textLength: parsed.text?.length });
            
            if (parsed.type === "transcript") {
              console.log("📝 Transcript received:", parsed.text);
              onTranscript?.(parsed.text);
            } else if (parsed.type === "answer") {
              const text = parsed.text;
              console.log("💬 Answer chunk received:", text?.substring(0, 50));
              if (text && text.trim().length > 0) {
                fullAnswer += text;
                console.log("📊 Calling onChunk, fullAnswer length now:", fullAnswer.length);
                onChunk?.(text);
              } else {
                console.log("⚠️ Empty answer chunk, skipping");
              }
            } else if (parsed.type === "complete") {
              console.log("🏁 Stream marked complete");
              break;
            } else if (parsed.type === "error") {
              console.error("❌ Error from server:", parsed.text);
              onError?.(parsed.text);
              throw new Error(parsed.text);
            } else {
              console.warn("⚠️ Unknown event type:", parsed.type);
            }
          } catch (e) {
            console.error("❌ Failed to parse SSE data:", data.substring(0, 200), e);
          }
        } else if (line.trim()) {
          console.log("⚠️ Line doesn't start with 'data: ':", line.substring(0, 100));
        }
      }
    }

    console.log("🎉 Calling onComplete with:", fullAnswer.length, "chars");
    onComplete?.(fullAnswer);
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Stream error";
    console.error("💥 Stream error:", msg, err);
    onError?.(msg);
    throw err;
  }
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
