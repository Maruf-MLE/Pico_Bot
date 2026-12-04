/**
 * Custom hook for real-time speech-to-text using WebSocket
 * Streams audio chunks to backend and receives transcript in real-time
 */

import { useState, useRef, useCallback, useEffect } from "react";
import { createClient } from "@/lib/supabase/client";

// Get API URL from environment variable
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
// Convert HTTP/HTTPS to WS/WSS
const WS_URL = API_URL.replace(/^http/, "ws");

export function useRealtimeSTT() {
  const [isConnected, setIsConnected] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [interimTranscript, setInterimTranscript] = useState("");
  const [error, setError] = useState<string | null>(null);
  
  const wsRef = useRef<WebSocket | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  // Connect to WebSocket
  const connect = useCallback(async () => {
    try {
      setError(null);
      
      // Get access token
      const supabase = createClient();
      const { data } = await (supabase.auth as any).getSession();
      const token = data?.session?.access_token;
      
      // Connect to WebSocket (add token to URL for auth if needed)
      const ws = new WebSocket(
        `${WS_URL}/api/v1/realtime/stt${token ? `?token=${token}` : ""}`
      );
      
      ws.onopen = () => {
        console.log("✅ WebSocket connected");
        setIsConnected(true);
      };
      
      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          
          if (data.type === "ready") {
            console.log("✅ WebSocket ready");
          } else if (data.type === "transcript") {
            if (data.is_final || data.speech_final) {
              // Final transcript - add to main transcript
              setTranscript((prev) => prev + " " + data.text);
              setInterimTranscript("");
            } else {
              // Interim transcript - show temporarily
              setInterimTranscript(data.text);
            }
          } else if (data.type === "error") {
            console.error("WebSocket error:", data.message);
            setError(data.message);
          }
        } catch (err) {
          console.error("Failed to parse WebSocket message:", err);
        }
      };
      
      ws.onerror = (err) => {
        console.error("WebSocket error:", err);
        setError("Connection error");
        setIsConnected(false);
      };
      
      ws.onclose = () => {
        console.log("🔒 WebSocket closed");
        setIsConnected(false);
      };
      
      wsRef.current = ws;
      
    } catch (err) {
      console.error("Failed to connect:", err);
      setError(err instanceof Error ? err.message : "Connection failed");
    }
  }, []);

  // Start recording and streaming
  const startStreaming = useCallback(async () => {
    try {
      // Get microphone
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: 16000,
          echoCancellation: true,
          noiseSuppression: true,
        },
      });
      streamRef.current = stream;

      // Find supported MIME type
      const mimeType = [
        "audio/webm;codecs=opus",
        "audio/webm",
      ].find((m) => MediaRecorder.isTypeSupported(m)) ?? "audio/webm";

      // Create MediaRecorder with small chunks for real-time streaming
      const recorder = new MediaRecorder(stream, { mimeType });
      
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0 && wsRef.current?.readyState === WebSocket.OPEN) {
          // Send audio chunk immediately to backend
          wsRef.current.send(event.data);
        }
      };
      
      // Start recording with 100ms chunks (real-time)
      recorder.start(100);
      mediaRecorderRef.current = recorder;
      
      // Clear previous transcripts
      setTranscript("");
      setInterimTranscript("");
      
    } catch (err) {
      console.error("Failed to start streaming:", err);
      setError(err instanceof Error ? err.message : "Microphone error");
    }
  }, []);

  // Stop recording and streaming
  const stopStreaming = useCallback(() => {
    if (mediaRecorderRef.current?.state === "recording") {
      mediaRecorderRef.current.stop();
    }
    
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  }, []);

  // Disconnect WebSocket
  const disconnect = useCallback(() => {
    stopStreaming();
    
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    
    setIsConnected(false);
  }, [stopStreaming]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      disconnect();
    };
  }, [disconnect]);

  return {
    isConnected,
    transcript,
    interimTranscript,
    error,
    connect,
    startStreaming,
    stopStreaming,
    disconnect,
  };
}
