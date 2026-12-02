"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { createClient } from "@/lib/supabase/client";
import { audioChatWithBackend, audioChatStreamWithBackend } from "@/lib/api";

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
  | "transcribing" // audio being transcribed to text
  | "thinking"   // AI generating response
  | "speaking"   // TTS audio is playing back
  | "error";     // something went wrong

export interface TimingInfo {
  recordingStart?: number;
  recordingEnd?: number;
  transcribeStart?: number;
  transcribeEnd?: number;
  llmStart?: number;
  llmEnd?: number;
  ttsStart?: number;
  ttsEnd?: number;
  recordingDuration?: number;
  transcribeDuration?: number;
  llmDuration?: number;
  ttsDuration?: number;
  totalDuration?: number;
}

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
  const [timingInfo, setTimingInfo] = useState<TimingInfo>({});
  const [detailedStatus, setDetailedStatus] = useState<string>("Ready");
  const [realtimeTranscript, setRealtimeTranscript] = useState<string>("");

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const finalTranscriptRef = useRef<string>("");

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      stopStream();
      disconnectWebSocket();
      audioRef.current?.pause();
    };
  }, []);

  const stopStream = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  };

  const disconnectWebSocket = () => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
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
      
      // Skip if text is too short or just a single letter
      const trimmed = text.trim();
      if (!trimmed || trimmed.length <= 1) {
        resolve();
        return;
      }
      
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(trimmed);
      utterance.lang = "en-US";
      utterance.rate = 1.0;
      utterance.pitch = 1.0;
      utterance.volume = 1.0;
      utterance.onend = () => resolve();
      utterance.onerror = () => resolve();
      window.speechSynthesis.speak(utterance);
    });
  }, []);

  // ── Connect to real-time WebSocket ─────────────────────────────────────────
  const connectWebSocket = useCallback(() => {
    return new Promise<void>((resolve, reject) => {
      try {
        const ws = new WebSocket("ws://localhost:8000/api/v1/realtime/stt");
        
        ws.onopen = () => {
          console.log("✅ Real-time WebSocket connected");
          resolve();
        };
        
        ws.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data);
            
            if (data.type === "ready") {
              console.log("✅ WebSocket ready");
            } else if (data.type === "transcript") {
              const text = data.text;
              
              console.log("📨 Transcript received:", {
                text,
                is_final: data.is_final,
                speech_final: data.speech_final,
                length: text.length
              });
              
              // Always update finalTranscriptRef with latest transcript
              // Keep the longest/most complete version
              if (text && text.length > 0) {
                // Update if this is longer or if it's a final result
                if (!finalTranscriptRef.current || 
                    text.length > finalTranscriptRef.current.length || 
                    data.is_final || 
                    data.speech_final) {
                  finalTranscriptRef.current = text;
                  console.log("💾 Saved final transcript:", text);
                }
              }
              
              if (data.is_final || data.speech_final) {
                // Final transcript - definitive
                setRealtimeTranscript(text);
                setDetailedStatus(`🎤 "${text}"`);
                console.log("✅ Final transcript confirmed:", text);
              } else {
                // Interim transcript
                setRealtimeTranscript(text);
                setDetailedStatus(`🎤 "${text}..."`);
              }
            } else if (data.type === "error") {
              console.error("WebSocket STT error:", data.message);
            }
          } catch (err) {
            console.error("Failed to parse WebSocket message:", err);
          }
        };
        
        ws.onerror = (err) => {
          console.error("WebSocket error:", err);
          reject(new Error("WebSocket connection failed"));
        };
        
        ws.onclose = () => {
          console.log("🔒 WebSocket closed");
        };
        
        wsRef.current = ws;
      } catch (err) {
        reject(err);
      }
    });
  }, []);

  // ── Start recording with real-time transcription ───────────────────────────
  const startRecording = useCallback(async () => {
    if (status === "recording") return;

    setErrorMessage(null);
    setTimingInfo({});
    setRealtimeTranscript("");
    finalTranscriptRef.current = "";
    setDetailedStatus("Starting microphone...");

    try {
      // Connect to WebSocket first
      await connectWebSocket();
      
      // Request optimized audio constraints for faster transcription
      const stream = await navigator.mediaDevices.getUserMedia({ 
        audio: {
          channelCount: 1,  // Mono
          sampleRate: 16000,  // 16kHz optimal for STT
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        } 
      });
      streamRef.current = stream;

      // Use WebM for real-time streaming
      const mimeType = [
        "audio/webm;codecs=opus",
        "audio/webm",
      ].find((m) => MediaRecorder.isTypeSupported(m)) ?? "audio/webm";

      const recorder = new MediaRecorder(stream, { mimeType });
      mediaRecorderRef.current = recorder;
      audioChunksRef.current = [];

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) {
          audioChunksRef.current.push(e.data);
          
          // Stream to WebSocket for real-time transcription
          if (wsRef.current?.readyState === WebSocket.OPEN) {
            wsRef.current.send(e.data);
          }
        }
      };

      recorder.onstop = async () => {
        console.log("🛑 Recording stopped, waiting for final transcript...");
        console.log("📊 Current finalTranscriptRef:", finalTranscriptRef.current);
        console.log("📊 Current realtimeTranscript:", realtimeTranscript);
        
        // Don't stop stream and disconnect immediately
        // Wait for final transcript from WebSocket
        setDetailedStatus("⏳ Waiting for final transcript...");
        
        // Wait 3 seconds for Deepgram to process remaining audio and send final transcript
        await new Promise(resolve => setTimeout(resolve, 3000));
        
        console.log("⏰ Wait complete. Final transcript:", finalTranscriptRef.current);
        
        // Now close connections
        stopStream();
        disconnectWebSocket();
        
        const blob = new Blob(audioChunksRef.current, {
          type: mimeType || "audio/webm",
        });
        
        // Use the final transcript from WebSocket
        // Fallback to realtimeTranscript if finalTranscriptRef is empty
        let transcript = finalTranscriptRef.current || "";
        
        // If still empty, try to use the last interim transcript we received
        if (!transcript && realtimeTranscript) {
          console.log("⚠️ Using interim transcript as fallback:", realtimeTranscript);
          transcript = realtimeTranscript;
        }
        
        console.log("📤 Final transcript to send:", transcript);
        
        if (transcript && transcript.trim().length > 0) {
          addMessage("user", transcript);
          await sendTranscriptToAI(transcript);
        } else {
          console.error("❌ No transcript available after wait");
          setErrorMessage("No speech detected. Please try again.");
          setStatus("error");
          setDetailedStatus("❌ No speech detected");
        }
      };

      // Stream in 100ms chunks for real-time
      recorder.start(100);
      const startTime = Date.now();
      setTimingInfo({ recordingStart: startTime });
      setStatus("recording");
      setDetailedStatus("🎤 Speak now...");
    } catch (err) {
      console.error("Microphone error:", err);
      setErrorMessage("Microphone access denied. Please allow mic permission.");
      setStatus("error");
      setDetailedStatus("❌ Microphone error");
      disconnectWebSocket();
    }
  }, [status, connectWebSocket]);

  // ── Stop recording ─────────────────────────────────────────────────────────
  const stopRecording = useCallback(() => {
    if (mediaRecorderRef.current?.state === "recording") {
      const endTime = Date.now();
      setTimingInfo((prev) => ({
        ...prev,
        recordingEnd: endTime,
        recordingDuration: prev.recordingStart ? endTime - prev.recordingStart : 0,
      }));
      
      // Stop the recorder (triggers onstop event)
      mediaRecorderRef.current.stop();
      
      // Don't change status immediately - wait for final transcript
      setDetailedStatus("⏳ Processing final transcript...");
    }
  }, []);

  // ── Send transcript to AI (with streaming response) ───────────────────────
  const sendTranscriptToAI = async (transcript: string) => {
    try {
      const token = await getAccessToken();

      let botAnswer = "";
      let botMessageId = "";
      
      const llmStart = Date.now();
      setTimingInfo((prev) => ({ ...prev, llmStart }));
      setStatus("thinking");
      setDetailedStatus("🧠 AI generating response...");

      // Use text chat endpoint (since we already have transcript)
      const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const response = await fetch(`${API_URL}/api/v1/ai/chat-stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          text: transcript,
          session_id: sessionId,
        }),
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error("No response body");

      const decoder = new TextDecoder();
      
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        
        const chunk = decoder.decode(value, { stream: true });
        const lines = chunk.split("\n");
        
        for (const line of lines) {
          if (line.startsWith("data: ")) {
            const data = JSON.parse(line.slice(6));
            
            if (data.type === "answer") {
              botAnswer += data.text;
              
              // Update bot message in real-time
              if (!botMessageId) {
                botMessageId = `${Date.now()}-${Math.random()}`;
                setMessages((prev) => [
                  ...prev,
                  {
                    id: botMessageId,
                    role: "bot",
                    text: botAnswer,
                    timestamp: new Date(),
                  },
                ]);
                setDetailedStatus("💬 Receiving response...");
              } else {
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === botMessageId
                      ? { ...msg, text: botAnswer }
                      : msg
                  )
                );
              }
            } else if (data.type === "complete") {
              const llmEnd = Date.now();
              const cleanReply = cleanBotAnswer(botAnswer);
              
              setTimingInfo((prev) => ({
                ...prev,
                llmEnd,
                llmDuration: prev.llmStart ? llmEnd - prev.llmStart : 0,
              }));
              
              // Final update
              if (botMessageId) {
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === botMessageId
                      ? { ...msg, text: cleanReply }
                      : msg
                  )
                );
              }
              
              // Speak the answer
              if (cleanReply) {
                const ttsStart = Date.now();
                setTimingInfo((prev) => ({ ...prev, ttsStart }));
                setStatus("speaking");
                setDetailedStatus("🔊 Speaking...");
                await speak(cleanReply);
                
                const ttsEnd = Date.now();
                setTimingInfo((prev) => ({
                  ...prev,
                  ttsEnd,
                  ttsDuration: ttsEnd - ttsStart,
                  totalDuration: prev.recordingStart ? ttsEnd - prev.recordingStart : 0,
                }));
              }
              
              setStatus("idle");
              setDetailedStatus("✅ Ready");
            } else if (data.type === "error") {
              throw new Error(data.text || "AI error");
            }
          }
        }
      }
    } catch (err: unknown) {
      console.error("AI error:", err);
      const msg = err instanceof Error ? err.message : "Something went wrong";
      setErrorMessage(msg);
      setStatus("error");
      setDetailedStatus("❌ Error: " + msg);
    }
  };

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

  return {
    status,
    messages,
    errorMessage,
    timingInfo,
    detailedStatus,
    realtimeTranscript,
    toggle,
    startRecording,
    stopRecording,
  };
}
