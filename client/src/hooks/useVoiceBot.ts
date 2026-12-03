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
  
  console.log("🧹 cleanBotAnswer input:", trimmed.substring(0, 200));
  
  // Handle Python repr list of dicts: [{'type': 'text', 'text': '...'}]
  if (trimmed.startsWith("[{") && trimmed.includes("'text':")) {
    // Extract ALL text values from the concatenated chunks
    const textMatches = trimmed.matchAll(/'text':\s*['"]([^'"]*)['"]/g);
    const texts = Array.from(textMatches, match => match[1]);
    
    if (texts.length > 0) {
      const result = texts.join("").replace(/\\n/g, "\n").replace(/\\'/g, "'");
      console.log("🧹 Extracted from Python repr:", result.substring(0, 200), `(${result.length} chars)`);
      return result;
    }
  }
  
  // Handle JSON
  if (trimmed.startsWith("[{") || trimmed.startsWith("{")) {
    try {
      const parsed = JSON.parse(trimmed);
      if (Array.isArray(parsed) && parsed[0]?.text) {
        const result = parsed.map((p) => p.text || "").join("").trim();
        console.log("🧹 Extracted from JSON:", result.substring(0, 200), `(${result.length} chars)`);
        return result;
      }
      if (parsed?.text) {
        console.log("🧹 Extracted from single JSON object:", parsed.text);
        return parsed.text;
      }
    } catch (e) {
      console.warn("⚠️ JSON parse failed:", e);
    }
  }
  
  console.log("🧹 Returning text as-is:", trimmed.substring(0, 200));
  return text;
}

// ── Hook ──────────────────────────────────────────────────────────────────────

export function useVoiceBot(sessionId: string, languageCode: string = "en-US") {
  const [status, setStatus] = useState<BotStatus>("idle");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [timingInfo, setTimingInfo] = useState<TimingInfo>({});
  const [detailedStatus, setDetailedStatus] = useState<string>("Ready");
  const [realtimeTranscript, setRealtimeTranscript] = useState<string>("");
  const [availableVoices, setAvailableVoices] = useState<SpeechSynthesisVoice[]>([]);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const finalTranscriptRef = useRef<string>("");

  // Load available voices
  useEffect(() => {
    const loadVoices = () => {
      const voices = window.speechSynthesis?.getVoices() || [];
      setAvailableVoices(voices);
      console.log(`🔊 Loaded ${voices.length} voices:`, voices.map(v => `${v.name} (${v.lang})`));
    };

    // Load voices initially
    loadVoices();

    // Chrome loads voices asynchronously
    if (window.speechSynthesis) {
      window.speechSynthesis.onvoiceschanged = loadVoices;
    }

    return () => {
      if (window.speechSynthesis) {
        window.speechSynthesis.onvoiceschanged = null;
      }
    };
  }, []);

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

  // ── Backend TTS fallback (for languages without browser voices) ───────────
  const speakWithBackendTTS = async (text: string): Promise<void> => {
    try {
      const token = await getAccessToken();
      const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      
      console.log(`🌐 Using backend TTS for ${languageCode}`);
      
      const formData = new FormData();
      formData.append("text", text);
      formData.append("language_code", languageCode);
      
      const response = await fetch(`${API_URL}/api/v1/ai/text-to-speech`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: formData,
      });
      
      if (!response.ok) {
        throw new Error(`Backend TTS failed: ${response.status}`);
      }
      
      // Get audio blob
      const audioBlob = await response.blob();
      console.log(`📥 Received audio: ${audioBlob.size} bytes`);
      
      // Play the audio
      return new Promise<void>((resolve, reject) => {
        const audio = new Audio(URL.createObjectURL(audioBlob));
        
        audio.onended = () => {
          console.log("✅ Backend TTS playback complete");
          URL.revokeObjectURL(audio.src);
          resolve();
        };
        
        audio.onerror = (e) => {
          console.error("❌ Audio playback error:", e);
          URL.revokeObjectURL(audio.src);
          reject(e);
        };
        
        audio.play().catch(reject);
      });
    } catch (error) {
      console.error("❌ Backend TTS error:", error);
      throw error;
    }
  };

  // ── Play TTS using browser Web Speech API ─────────────────────────────────
  const speak = useCallback((text: string): Promise<void> => {
    return new Promise((resolve) => {
      if (!window.speechSynthesis) {
        console.warn("⚠️ speechSynthesis not available");
        resolve();
        return;
      }
      
      // Skip if text is too short or just a single letter
      const trimmed = text.trim();
      if (!trimmed || trimmed.length <= 1) {
        console.log("⏭️ Skipping TTS - text too short");
        resolve();
        return;
      }
      
      console.log(`🎤 Starting TTS - Text length: ${trimmed.length} chars, Language: ${languageCode}`);
      
      // Cancel any ongoing speech
      window.speechSynthesis.cancel();
      
      // Get available voices
      const voices = window.speechSynthesis.getVoices();
      console.log(`🔊 Available voices:`, voices.map(v => `${v.name} (${v.lang})`));
      
      // Find best voice for the selected language
      const langCode = languageCode.toLowerCase();
      const baseLanguage = langCode.split("-")[0]; // e.g., "bn" from "bn-BD"
      
      // Try to find a voice matching the language
      let selectedVoice = voices.find(v => v.lang.toLowerCase() === langCode) || // Exact match (bn-BD)
                          voices.find(v => v.lang.toLowerCase().startsWith(baseLanguage)) || // Base match (bn)
                          voices.find(v => v.lang.toLowerCase().includes(baseLanguage)) || // Partial match
                          null;
      
      if (selectedVoice) {
        console.log(`✅ Selected voice: ${selectedVoice.name} (${selectedVoice.lang})`);
      } else {
        console.warn(`⚠️ No ${languageCode} voice found. Trying backend TTS...`);
        // Use backend TTS as fallback
        speakWithBackendTTS(trimmed).then(resolve).catch((err) => {
          console.error("Backend TTS failed, skipping audio:", err);
          resolve();
        });
        return;
      }
      
      // For long text (>200 chars), split into sentences to avoid browser TTS cutoff
      const sentences = trimmed.match(/[^.!?।]+[.!?।]+/g) || [trimmed]; // Added Bengali danda (।)
      console.log(`📋 Split into ${sentences.length} sentences for TTS`);
      
      let currentIndex = 0;
      
      const speakNextSentence = () => {
        if (currentIndex >= sentences.length) {
          console.log("✅ All sentences spoken");
          resolve();
          return;
        }
        
        const sentence = sentences[currentIndex].trim();
        if (!sentence) {
          currentIndex++;
          speakNextSentence();
          return;
        }
        
        console.log(`🔊 Speaking sentence ${currentIndex + 1}/${sentences.length}: "${sentence.substring(0, 50)}..."`);
        
        const utterance = new SpeechSynthesisUtterance(sentence);
        utterance.lang = languageCode;
        
        // Set the selected voice if available
        if (selectedVoice) {
          utterance.voice = selectedVoice;
        }
        
        utterance.rate = 1.0;
        utterance.pitch = 1.0;
        utterance.volume = 1.0;
        
        utterance.onend = () => {
          console.log(`✅ Sentence ${currentIndex + 1} complete`);
          currentIndex++;
          // Small pause between sentences
          setTimeout(speakNextSentence, 100);
        };
        
        utterance.onerror = (event) => {
          console.error(`❌ TTS error on sentence ${currentIndex + 1}:`, event.error, event);
          currentIndex++;
          speakNextSentence();
        };
        
        window.speechSynthesis.speak(utterance);
      };
      
      speakNextSentence();
    });
  }, [languageCode]);

  // ── Connect to real-time WebSocket ─────────────────────────────────────────
  const connectWebSocket = useCallback(() => {
    return new Promise<void>((resolve, reject) => {
      try {
        // Extract language code (e.g., "bn-BD" -> "bn", "en-US" -> "en")
        const langCode = languageCode.split("-")[0].toLowerCase();
        const wsUrl = `ws://localhost:8000/api/v1/realtime/stt?language=${langCode}`;
        
        console.log(`🌐 Connecting to WebSocket with language: ${langCode}`);
        const ws = new WebSocket(wsUrl);
        
        ws.onopen = () => {
          console.log(`✅ Real-time WebSocket connected (language=${langCode})`);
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
  }, [languageCode]);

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

  // ── Send transcript to AI (with streaming response AND real-time TTS) ─────
  const sendTranscriptToAI = async (transcript: string) => {
    try {
      const token = await getAccessToken();

      let botAnswer = "";
      let botMessageId = "";
      let isStreamingComplete = false;
      
      // For real-time TTS
      let sentenceBuffer = "";
      let isSpeaking = false;
      let speechQueue: string[] = [];
      const ttsStart = Date.now();
      
      const llmStart = Date.now();
      setTimingInfo((prev) => ({ ...prev, llmStart, ttsStart }));
      setStatus("thinking");
      setDetailedStatus("🧠 AI generating response...");

      console.log("🚀 Starting AI request for transcript:", transcript);

      // Helper function to speak queued sentences
      const speakNextInQueue = async () => {
        if (isSpeaking || speechQueue.length === 0) return;
        
        isSpeaking = true;
        const sentence = speechQueue.shift()!;
        
        console.log(`🔊 Speaking from queue: "${sentence.substring(0, 50)}..." (${speechQueue.length} remaining)`);
        
        // Check if browser has voice for this language
        const voices = window.speechSynthesis?.getVoices() || [];
        const langCode = languageCode.toLowerCase();
        const baseLanguage = langCode.split("-")[0];
        
        const selectedVoice = voices.find(v => v.lang.toLowerCase() === langCode) ||
                             voices.find(v => v.lang.toLowerCase().startsWith(baseLanguage)) ||
                             voices.find(v => v.lang.toLowerCase().includes(baseLanguage)) ||
                             null;
        
        if (!selectedVoice) {
          // Use backend TTS as fallback
          console.log(`🌐 No browser voice for ${languageCode}, using backend TTS`);
          try {
            await speakWithBackendTTS(sentence);
            console.log(`✅ Backend TTS finished speaking: "${sentence}"`);
          } catch (error) {
            console.error(`❌ Backend TTS error:`, error);
          }
          isSpeaking = false;
          
          // Continue with next in queue
          if (speechQueue.length > 0) {
            speakNextInQueue();
          } else if (isStreamingComplete) {
            const ttsEnd = Date.now();
            console.log(`✅ All TTS complete (duration: ${(ttsEnd - ttsStart) / 1000}s)`);
            
            setTimingInfo((prev) => ({
              ...prev,
              ttsEnd,
              ttsDuration: ttsEnd - ttsStart,
              totalDuration: prev.recordingStart ? ttsEnd - prev.recordingStart : 0,
            }));
            
            setStatus("idle");
            setDetailedStatus("✅ Ready");
            console.log("🏁 Full conversation cycle complete");
          }
          return;
        }
        
        // Use browser TTS
        await new Promise<void>((resolve) => {
          if (!window.speechSynthesis) {
            resolve();
            return;
          }
          
          const utterance = new SpeechSynthesisUtterance(sentence);
          utterance.lang = languageCode;
          utterance.voice = selectedVoice;
          
          console.log(`🎤 Using voice: ${selectedVoice.name} (${selectedVoice.lang})`);
          
          utterance.rate = 1.0;
          utterance.pitch = 1.0;
          utterance.volume = 1.0;
          
          utterance.onend = () => {
            console.log(`✅ Finished speaking: "${sentence}"`);
            resolve();
          };
          
          utterance.onerror = (event) => {
            console.error(`❌ TTS error:`, event.error);
            resolve();
          };
          
          window.speechSynthesis.speak(utterance);
        });
        
        isSpeaking = false;
        
        // Speak next in queue if available
        if (speechQueue.length > 0) {
          speakNextInQueue();
        } else if (isStreamingComplete) {
          // All done
          const ttsEnd = Date.now();
          console.log(`✅ All TTS complete (duration: ${(ttsEnd - ttsStart) / 1000}s)`);
          
          setTimingInfo((prev) => ({
            ...prev,
            ttsEnd,
            ttsDuration: ttsEnd - ttsStart,
            totalDuration: prev.recordingStart ? ttsEnd - prev.recordingStart : 0,
          }));
          
          setStatus("idle");
          setDetailedStatus("✅ Ready");
          console.log("🏁 Full conversation cycle complete");
        }
      };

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
      
      console.log("📡 Starting to read streaming response with real-time TTS...");
      
      // Start speaking immediately when first chunk arrives
      setStatus("speaking");
      setDetailedStatus("🔊 Speaking...");
      
      while (true) {
        const { done, value } = await reader.read();
        if (done) {
          console.log("✅ Stream reading complete");
          
          // Mark streaming as complete FIRST
          isStreamingComplete = true;
          
          // Speak any remaining sentence buffer (even without ending punctuation)
          if (sentenceBuffer.trim()) {
            console.log(`📝 Final sentence buffer: "${sentenceBuffer}"`);
            speechQueue.push(sentenceBuffer.trim());
            sentenceBuffer = ""; // Clear the buffer
            
            // Trigger speaking if not already speaking
            if (!isSpeaking) {
              console.log("🎤 Triggering final sentence speech");
              speakNextInQueue();
            }
          } else {
            console.log("ℹ️ No remaining buffer, checking if speech queue is done");
            // If no buffer and not speaking, finish immediately
            if (!isSpeaking && speechQueue.length === 0) {
              const ttsEnd = Date.now();
              setTimingInfo((prev) => ({
                ...prev,
                ttsEnd,
                ttsDuration: ttsEnd - ttsStart,
                totalDuration: prev.recordingStart ? ttsEnd - prev.recordingStart : 0,
              }));
              
              setStatus("idle");
              setDetailedStatus("✅ Ready");
              console.log("🏁 Full conversation cycle complete (no final buffer)");
            }
          }
          
          break;
        }
        
        const chunk = decoder.decode(value, { stream: true });
        const lines = chunk.split("\n");
        
        for (const line of lines) {
          if (line.startsWith("data: ")) {
            const data = JSON.parse(line.slice(6));
            
            if (data.type === "answer") {
              const rawChunk = data.text;
              botAnswer += rawChunk;
              
              // Extract clean text from Python dict format: [{'type': 'text', 'text': '...'}]
              let cleanChunk = rawChunk;
              
              // Try to extract text from Python dict format
              if (rawChunk.includes("'text':") || rawChunk.includes('"text":')) {
                const textMatches = rawChunk.matchAll(/['"]text['"]\s*:\s*['"]([^'"]*)['"]/g);
                const extractedTexts = Array.from(textMatches, (match: RegExpMatchArray) => match[1]);
                if (extractedTexts.length > 0) {
                  cleanChunk = extractedTexts.join("");
                  console.log(`🧹 Extracted clean text from chunk: "${cleanChunk}"`);
                }
              }
              
              // Skip if chunk is just metadata (no actual text)
              if (!cleanChunk || cleanChunk.trim().length === 0) {
                console.log(`⏭️ Skipping metadata-only chunk`);
                continue;
              }
              
              // Remove newlines and extra whitespace for TTS
              cleanChunk = cleanChunk.replace(/\\n/g, ' ').replace(/\n/g, ' ').replace(/\s+/g, ' ');
              
              sentenceBuffer += cleanChunk;
              
              console.log(`📝 Received chunk: "${cleanChunk}" (buffer: ${sentenceBuffer.length} chars)`);
              
              // Check if we have complete sentences to speak
              const sentences = sentenceBuffer.match(/[^.!?]+[.!?]+/g);
              console.log(`🔍 Sentence detection - Buffer: "${sentenceBuffer}", Found sentences: ${sentences ? sentences.length : 0}`);
              
              if (sentences && sentences.length > 0) {
                console.log(`📋 All matched sentences:`, sentences);
                
                // Check if the buffer ends with punctuation (meaning all sentences are complete)
                const endsWithPunctuation = /[.!?]$/.test(sentenceBuffer.trim());
                console.log(`🎯 Buffer ends with punctuation: ${endsWithPunctuation}`);
                
                // If buffer ends with punctuation, speak ALL sentences
                // Otherwise, keep the last one in buffer (it might be incomplete)
                const completeSentences = endsWithPunctuation ? sentences : sentences.slice(0, -1);
                
                if (completeSentences.length > 0) {
                  console.log(`🎯 Found ${completeSentences.length} complete sentences to speak now`);
                  
                  // Add to speech queue
                  completeSentences.forEach(s => {
                    const trimmed = s.trim();
                    if (trimmed) {
                      speechQueue.push(trimmed);
                      console.log(`➕ Added to queue: "${trimmed}"`);
                    }
                  });
                  
                  // Keep only the incomplete part in buffer (if any)
                  if (endsWithPunctuation) {
                    sentenceBuffer = "";
                    console.log(`📦 Buffer cleared (all sentences were complete)`);
                  } else {
                    // Keep the last sentence that might be incomplete
                    const lastSentence = sentences[sentences.length - 1];
                    const lastIndex = sentenceBuffer.lastIndexOf(lastSentence) + lastSentence.length;
                    sentenceBuffer = sentenceBuffer.substring(lastIndex);
                    console.log(`📦 Remaining buffer (incomplete sentence): "${sentenceBuffer}"`);
                  }
                  
                  // Start speaking if not already
                  speakNextInQueue();
                }
              }
              
              // Update bot message in real-time
              if (!botMessageId) {
                botMessageId = `${Date.now()}-${Math.random()}`;
                console.log(`✨ Creating new bot message with ID: ${botMessageId}`);
                setMessages((prev) => [
                  ...prev,
                  {
                    id: botMessageId,
                    role: "bot",
                    text: botAnswer,
                    timestamp: new Date(),
                  },
                ]);
                setDetailedStatus("💬 Speaking response...");
              } else {
                // Only update if streaming is NOT complete
                if (!isStreamingComplete) {
                  setMessages((prev) =>
                    prev.map((msg) =>
                      msg.id === botMessageId
                        ? { ...msg, text: botAnswer }
                        : msg
                    )
                  );
                }
              }
            } else if (data.type === "complete") {
              console.log(`✅ Stream complete signal received. Final answer length: ${botAnswer.length}`);
              console.log(`📦 Current sentence buffer: "${sentenceBuffer}"`);
              console.log(`📋 Speech queue length: ${speechQueue.length}, isSpeaking: ${isSpeaking}`);
              
              // IMPORTANT: Speak any remaining sentence buffer NOW
              if (sentenceBuffer.trim()) {
                console.log(`🎯 Adding final sentence buffer to queue: "${sentenceBuffer.trim()}"`);
                speechQueue.push(sentenceBuffer.trim());
                sentenceBuffer = ""; // Clear the buffer
                
                // Trigger speaking if not already speaking
                if (!isSpeaking) {
                  console.log("🔊 Starting to speak final sentence");
                  speakNextInQueue();
                }
              }
              
              isStreamingComplete = true;
              const llmEnd = Date.now();
              const cleanReply = cleanBotAnswer(botAnswer);
              
              console.log(`🧹 Cleaned answer: "${cleanReply.substring(0, 100)}..." (length: ${cleanReply.length})`);
              
              setTimingInfo((prev) => ({
                ...prev,
                llmEnd,
                llmDuration: prev.llmStart ? llmEnd - prev.llmStart : 0,
              }));
              
              // Final update - set the complete text and lock it
              if (botMessageId) {
                console.log(`💾 Setting final message text (ID: ${botMessageId})`);
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === botMessageId
                      ? { ...msg, text: cleanReply }
                      : msg
                  )
                );
              }
              
              // If no speech queue and not speaking, we're done
              if (speechQueue.length === 0 && !isSpeaking) {
                const ttsEnd = Date.now();
                setTimingInfo((prev) => ({
                  ...prev,
                  ttsEnd,
                  ttsDuration: ttsEnd - ttsStart,
                  totalDuration: prev.recordingStart ? ttsEnd - prev.recordingStart : 0,
                }));
                
                setStatus("idle");
                setDetailedStatus("✅ Ready");
                console.log("🏁 Full conversation cycle complete");
              }
            } else if (data.type === "error") {
              console.error("❌ Server error:", data.text);
              throw new Error(data.text || "AI error");
            }
          }
        }
      }
    } catch (err: unknown) {
      console.error("❌ AI error:", err);
      const msg = err instanceof Error ? err.message : "Something went wrong";
      setErrorMessage(msg);
      setStatus("error");
      setDetailedStatus("❌ Error: " + msg);
      
      // Cancel any ongoing speech
      window.speechSynthesis?.cancel();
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
    availableVoices,
    toggle,
    startRecording,
    stopRecording,
  };
}
