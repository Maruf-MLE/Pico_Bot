"use client";

import { useEffect, useRef, useState } from "react";
import { useVoiceBot, type BotStatus, type ChatMessage, type TimingInfo } from "@/hooks/useVoiceBot";

// ── Status labels ─────────────────────────────────────────────────────────────

const STATUS_LABEL: Record<BotStatus, string> = {
  idle: "Press to speak",
  recording: "Listening…",
  transcribing: "Transcribing…",
  thinking: "AI Thinking…",
  speaking: "Speaking…",
  error: "Error — tap to retry",
};

const STATUS_COLOR: Record<BotStatus, string> = {
  idle: "text-gray-400",
  recording: "text-red-400",
  transcribing: "text-yellow-400",
  thinking: "text-indigo-400",
  speaking: "text-emerald-400",
  error: "text-red-500",
};

// ── Mic button ────────────────────────────────────────────────────────────────

function MicButton({
  status,
  onClick,
}: {
  status: BotStatus;
  onClick: () => void;
}) {
  const isRecording = status === "recording";
  const isProcessing = status === "transcribing" || status === "thinking";
  const isSpeaking = status === "speaking";
  const disabled = isProcessing;

  return (
    <button
      onClick={onClick}
      disabled={disabled}
      aria-label={STATUS_LABEL[status]}
      className={[
        "relative flex h-20 w-20 items-center justify-center rounded-full",
        "transition-all duration-200 focus:outline-none focus-visible:ring-4 focus-visible:ring-indigo-500/60",
        disabled
          ? "cursor-not-allowed opacity-50"
          : "cursor-pointer active:scale-95",
        isRecording
          ? "bg-red-500 shadow-[0_0_0_0_rgba(239,68,68,0.4)]"
          : isSpeaking
          ? "bg-emerald-500"
          : "bg-indigo-600 hover:bg-indigo-500",
      ].join(" ")}
    >
      {/* Pulse ring while recording */}
      {isRecording && (
        <span className="absolute inset-0 animate-ping rounded-full bg-red-500 opacity-30" />
      )}

      {/* Ripple rings while speaking */}
      {isSpeaking && (
        <>
          <span className="absolute inset-0 animate-ping rounded-full bg-emerald-500 opacity-20" />
          <span
            className="absolute inset-[-8px] animate-ping rounded-full bg-emerald-500 opacity-10"
            style={{ animationDelay: "0.3s" }}
          />
        </>
      )}

      {/* Icon */}
      <span className="relative z-10 text-white">
        {isProcessing ? (
          <SpinnerIcon />
        ) : isSpeaking ? (
          <SpeakerIcon />
        ) : (
          <MicIcon active={isRecording} />
        )}
      </span>
    </button>
  );
}

// ── Waveform bars (shown while recording) ─────────────────────────────────────

function WaveformBars() {
  return (
    <div className="flex h-8 items-end gap-[3px]">
      {Array.from({ length: 7 }).map((_, i) => (
        <div
          key={i}
          className="w-1 rounded-full bg-red-400"
          style={{
            height: `${30 + Math.random() * 70}%`,
            animation: `wave 0.8s ease-in-out infinite alternate`,
            animationDelay: `${i * 0.1}s`,
          }}
        />
      ))}
    </div>
  );
}

// ── Chat bubble ───────────────────────────────────────────────────────────────

function ChatBubble({ msg }: { msg: ChatMessage }) {
  const isUser = msg.role === "user";
  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      {/* Bot avatar */}
      {!isUser && (
        <div className="mr-2 mt-1 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-full bg-indigo-600 text-xs font-bold text-white">
          P
        </div>
      )}

      <div
        className={[
          "max-w-[80%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed",
          isUser
            ? "rounded-br-sm bg-indigo-600 text-white"
            : "rounded-bl-sm bg-gray-800 text-gray-100",
        ].join(" ")}
      >
        {msg.text}
        <p
          className={`mt-1 text-right text-[10px] ${
            isUser ? "text-indigo-300" : "text-gray-500"
          }`}
        >
          {msg.timestamp.toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          })}
        </p>
      </div>

      {/* User avatar */}
      {isUser && (
        <div className="ml-2 mt-1 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-full bg-gray-700 text-xs font-bold text-white">
          U
        </div>
      )}
    </div>
  );
}

// ── Timing Display ────────────────────────────────────────────────────────────

function TimingDisplay({ timingInfo }: { timingInfo: TimingInfo }) {
  if (!timingInfo.totalDuration) return null;

  return (
    <div className="mt-3 w-full rounded-lg border border-gray-700 bg-gray-800/50 p-3">
      <p className="mb-2 text-xs font-semibold text-gray-300">Performance Metrics</p>
      <div className="grid grid-cols-2 gap-2 text-xs">
        {/* Recording */}
        {timingInfo.recordingDuration !== undefined && (
          <div className="flex items-center justify-between rounded bg-gray-700/50 px-2 py-1.5">
            <span className="text-gray-400">🎤 Recording:</span>
            <span className="font-mono font-semibold text-red-400">
              {(timingInfo.recordingDuration / 1000).toFixed(2)}s
            </span>
          </div>
        )}

        {/* Transcribe */}
        {timingInfo.transcribeDuration !== undefined && (
          <div className="flex items-center justify-between rounded bg-gray-700/50 px-2 py-1.5">
            <span className="text-gray-400">📝 Transcribe:</span>
            <span className="font-mono font-semibold text-yellow-400">
              {(timingInfo.transcribeDuration / 1000).toFixed(2)}s
            </span>
          </div>
        )}

        {/* LLM */}
        {timingInfo.llmDuration !== undefined && (
          <div className="flex items-center justify-between rounded bg-gray-700/50 px-2 py-1.5">
            <span className="text-gray-400">🧠 AI Response:</span>
            <span className="font-mono font-semibold text-indigo-400">
              {(timingInfo.llmDuration / 1000).toFixed(2)}s
            </span>
          </div>
        )}

        {/* TTS */}
        {timingInfo.ttsDuration !== undefined && (
          <div className="flex items-center justify-between rounded bg-gray-700/50 px-2 py-1.5">
            <span className="text-gray-400">🔊 TTS:</span>
            <span className="font-mono font-semibold text-emerald-400">
              {(timingInfo.ttsDuration / 1000).toFixed(2)}s
            </span>
          </div>
        )}
      </div>

      {/* Total */}
      <div className="mt-2 flex items-center justify-between rounded bg-indigo-900/30 px-2 py-1.5">
        <span className="text-xs font-semibold text-gray-300">⚡ Total Time:</span>
        <span className="font-mono text-sm font-bold text-indigo-300">
          {(timingInfo.totalDuration / 1000).toFixed(2)}s
        </span>
      </div>
    </div>
  );
}

// ── Main VoiceBot component ───────────────────────────────────────────────────

export function VoiceBot({ sessionId }: { sessionId: string }) {
  const [selectedLanguage, setSelectedLanguage] = useState<string>("en-US");
  const { status, messages, errorMessage, timingInfo, detailedStatus, realtimeTranscript, availableVoices, toggle } = useVoiceBot(sessionId, selectedLanguage);
  const bottomRef = useRef<HTMLDivElement>(null);

  // Check if the selected language has available voices
  const hasVoiceForLanguage = (langCode: string) => {
    const baseLanguage = langCode.split("-")[0].toLowerCase();
    return availableVoices.some(v => 
      v.lang.toLowerCase() === langCode.toLowerCase() ||
      v.lang.toLowerCase().startsWith(baseLanguage)
    );
  };

  const languageHasVoice = hasVoiceForLanguage(selectedLanguage);

  // Auto-scroll to latest message
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  return (
    <div className="flex flex-col rounded-2xl border border-gray-800 bg-gray-900 overflow-hidden">
      {/* Header */}
      <div className="flex items-center gap-3 border-b border-gray-800 px-4 py-3">
        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-600 text-sm font-bold text-white">
          P
        </div>
        <div>
          <p className="text-sm font-semibold text-white">Pico Bot</p>
          <p className="text-xs text-gray-400">AI Voice Assistant (Real-time ⚡)</p>
        </div>
        
        {/* Language Selector */}
        <div className="ml-auto mr-3">
          <select
            value={selectedLanguage}
            onChange={(e) => setSelectedLanguage(e.target.value)}
            disabled={status !== "idle" && status !== "error"}
            className="rounded-md border border-gray-700 bg-gray-800 px-2 py-1 text-xs text-gray-300 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <option value="en-US">🇺🇸 English</option>
            <option value="bn-BD">🇧🇩 Bengali</option>
            <option value="hi-IN">🇮🇳 Hindi</option>
            <option value="es-ES">🇪🇸 Spanish</option>
            <option value="fr-FR">🇫🇷 French</option>
            <option value="de-DE">🇩🇪 German</option>
            <option value="ja-JP">🇯🇵 Japanese</option>
            <option value="zh-CN">🇨🇳 Chinese</option>
          </select>
        </div>
        
        {/* Live status dot */}
        <div className="flex items-center gap-1.5">
          <span
            className={`h-2 w-2 rounded-full ${
              status === "idle" || status === "error"
                ? "bg-gray-600"
                : status === "recording"
                ? "animate-pulse bg-red-500"
                : status === "transcribing"
                ? "animate-pulse bg-yellow-400"
                : status === "thinking"
                ? "animate-pulse bg-indigo-400"
                : "animate-pulse bg-emerald-400"
            }`}
          />
          <span className="text-xs text-gray-500">
            {status === "idle" ? "Ready" : STATUS_LABEL[status]}
          </span>
        </div>
      </div>

      {/* Chat history */}
      <div className="flex h-72 flex-col gap-3 overflow-y-auto p-4 scroll-smooth">
        {/* Voice availability info */}
        {!languageHasVoice && selectedLanguage !== "en-US" && (
          <div className="rounded-lg border border-blue-600 bg-blue-900/20 px-3 py-2">
            <p className="text-xs text-blue-400">
              ℹ️ Using server-side TTS for {selectedLanguage.split("-")[0].toUpperCase()}. 
              Audio will be generated by the backend service.
              <br/>
              <span className="text-blue-500 mt-1 block text-[10px]">
                Your browser doesn't have {selectedLanguage.split("-")[0].toUpperCase()} voices, so we're using Google TTS instead.
              </span>
            </p>
          </div>
        )}
        
        {messages.length === 0 ? (
          <div className="flex h-full items-center justify-center">
            <p className="text-center text-sm text-gray-600">
              Press the mic button below and start talking to Pico Bot.<br/>
              <span className="text-xs text-gray-700 mt-1 block">Real-time transcription enabled ⚡</span>
            </p>
          </div>
        ) : (
          messages.map((msg) => <ChatBubble key={msg.id} msg={msg} />)
        )}
        
        {/* Real-time transcript preview (while recording) */}
        {status === "recording" && realtimeTranscript && (
          <div className="flex justify-end">
            <div className="max-w-[80%] rounded-2xl rounded-br-sm bg-indigo-600/50 px-4 py-2.5 text-sm leading-relaxed text-white animate-pulse border border-indigo-400">
              {realtimeTranscript}
              <p className="mt-1 text-right text-[10px] text-indigo-300">
                Live transcription...
              </p>
            </div>
          </div>
        )}
        
        <div ref={bottomRef} />
      </div>

      {/* Controls */}
      <div className="flex flex-col items-center gap-3 border-t border-gray-800 bg-gray-900/80 px-4 py-5">
        {/* Detailed Status Display */}
        <div className="w-full text-center">
          <p className={`text-sm font-medium transition-colors ${STATUS_COLOR[status]}`}>
            {detailedStatus}
          </p>
        </div>

        {/* Waveform (recording only) */}
        <div className="h-8">
          {status === "recording" ? <WaveformBars /> : null}
        </div>

        <MicButton status={status} onClick={toggle} />

        {/* Error message or status */}
        <p
          className={`text-xs font-medium transition-colors ${STATUS_COLOR[status]}`}
        >
          {errorMessage && status === "error"
            ? errorMessage
            : STATUS_LABEL[status]}
        </p>

        {/* Timing Display */}
        <TimingDisplay timingInfo={timingInfo} />
      </div>
    </div>
  );
}

// ── SVG icons ─────────────────────────────────────────────────────────────────

function MicIcon({ active }: { active: boolean }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      className="h-8 w-8"
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth={active ? 2.5 : 2}
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M12 1a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V4a3 3 0 0 1 3-3z"
      />
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M19 10a7 7 0 0 1-14 0M12 19v4M8 23h8"
      />
    </svg>
  );
}

function SpeakerIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      className="h-8 w-8"
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth={2}
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M11 5 6 9H2v6h4l5 4V5zM19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07"
      />
    </svg>
  );
}

function SpinnerIcon() {
  return (
    <svg
      className="h-8 w-8 animate-spin"
      xmlns="http://www.w3.org/2000/svg"
      fill="none"
      viewBox="0 0 24 24"
    >
      <circle
        className="opacity-25"
        cx="12"
        cy="12"
        r="10"
        stroke="currentColor"
        strokeWidth="4"
      />
      <path
        className="opacity-75"
        fill="currentColor"
        d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z"
      />
    </svg>
  );
}
