"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { audioChatWithBackend } from "@/lib/api";

// ── Types ─────────────────────────────────────────────────────────────────────

export type MessageRole = "user" | "bot";

export interface ChatMessage {
  id: string;
  role: MessageRole;
  text: string;
  timestamp: Date;
}

export type BotStatus =
  | "idle"       // waiting for mic press
  | "recording"  // mic is recording user's speech
  | "processing" // audio sent to backend, waiting for AI answer
  | "speaking"   // TTS audio is playing back
  | "error";     // something went wrong

function cleanBotAnswer(text: string): string {
  if (!text) return "";
  const trimmed = text.trim();
  // Handle Python repr list of dicts: [{'type': 'text', 'text': '...'}]
  if (trimmed.startsWith("[{") && trimmed.includes("'text':")) {
    const match = trimmed.match(/'text':\s*['"]([\s\S]*?)['"]/);
    if (match && match[1]) {
      return match[1].replace(/\\n/g, "\n").replace(/\\'/g, "'");
    }
  }
  // Handle JSON
  if (trimmed.startsWith("[{") || trimmed.startsWith("{")) {
    try {
      const parsed = JSON.parse(trimmed);
      if (Array.isArray(parsed) && parsed[0]?.text) {
        return parsed.map((p) => p.text || "").join("\n").trim();
      }
      if (parsed?.text) return parsed.text;
    } catch {
      // ignore
    }
  }
  return text;
}

// ── Hook ──────────────────────────────────────────────────────────────────────

export function useVoiceBot(sessionId: string) {
  const [status, setStatus] = useState<BotStatus>("idle");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      stopStream();
      audioRef.current?.pause();
    };
  }, []);

  const stopStream = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  };

  const addMessage = (role: MessageRole, text: string) => {
    setMessages((prev) => [
      ...prev,
      {
        id: `${Date.now()}-${Math.random()}`,
        role,
        text,
        timestamp: new Date(),
      },
    ]);
  };

  // ── Get Supabase access token ──────────────────────────────────────────────
  const getAccessToken = async (): Promise<string> => {
    const supabase = createClient();
    const { data } = await (supabase.auth as any).getSession();
    const token = data?.session?.access_token;
    if (!token) throw new Error("Not authenticated");
    return token;
  };

  // ── Play TTS using browser Web Speech API ─────────────────────────────────
  const speak = useCallback((text: string): Promise<void> => {
    return new Promise((resolve) => {
      if (!window.speechSynthesis) {
        resolve();
        return;
      }
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = "en-US";
      utterance.rate = 1.0;
      utterance.pitch = 1.0;
      utterance.volume = 1.0;
      utterance.onend = () => resolve();
      utterance.onerror = () => resolve();
      window.speechSynthesis.speak(utterance);
    });
  }, []);

  // ── Start recording ────────────────────────────────────────────────────────
  const startRecording = useCallback(async () => {
    if (status === "recording") return;

    setErrorMessage(null);

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      // Pick the best supported MIME type
      const mimeType = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
        "audio/ogg",
      ].find((m) => MediaRecorder.isTypeSupported(m)) ?? "";

      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : {});
      mediaRecorderRef.current = recorder;
      audioChunksRef.current = [];

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunksRef.current.push(e.data);
      };

      recorder.onstop = async () => {
        stopStream();
        const blob = new Blob(audioChunksRef.current, {
          type: mimeType || "audio/webm",
        });
        await sendAudio(blob, mimeType);
      };

      recorder.start(100); // collect in 100ms chunks
      setStatus("recording");
    } catch (err) {
      console.error("Microphone error:", err);
      setErrorMessage("Microphone access denied. Please allow mic permission.");
      setStatus("error");
    }
  }, [status]);

  // ── Stop recording ─────────────────────────────────────────────────────────
  const stopRecording = useCallback(() => {
    if (mediaRecorderRef.current?.state === "recording") {
      mediaRecorderRef.current.stop();
      setStatus("processing");
    }
  }, []);

  // ── Toggle (press = start, release/tap = stop) ────────────────────────────
  const toggle = useCallback(() => {
    if (status === "idle" || status === "error") {
      startRecording();
    } else if (status === "recording") {
      stopRecording();
    } else if (status === "speaking") {
      // Interrupt ongoing TTS
      window.speechSynthesis?.cancel();
      setStatus("idle");
    }
  }, [status, startRecording, stopRecording]);

  // ── Send audio blob to backend ─────────────────────────────────────────────
  const sendAudio = async (blob: Blob, mimeType: string) => {
    try {
      const token = await getAccessToken();

      // Map browser MIME → Google STT encoding string
      const encoding = mimeType.includes("ogg") ? "OGG_OPUS" : "WEBM_OPUS";

      const { transcript, answer } = await audioChatWithBackend({
        audioBlob: blob,
        sessionId,
        accessToken: token,
        encoding,
      });

      if (transcript) addMessage("user", transcript);
      const cleanReply = cleanBotAnswer(answer);
      if (cleanReply) {
        addMessage("bot", cleanReply);
        setStatus("speaking");
        await speak(cleanReply);
        setStatus("idle");
      } else {
        setStatus("idle");
      }
    } catch (err: unknown) {
      console.error("sendAudio error:", err);
      const msg =
        err instanceof Error ? err.message : "Something went wrong. Try again.";
      setErrorMessage(msg);
      setStatus("error");
    }
  };

  return {
    status,
    messages,
    errorMessage,
    toggle,
    startRecording,
    stopRecording,
  };
}
