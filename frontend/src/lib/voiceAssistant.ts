/**
 * Female Voice Assistant Engine (Speech-to-Text + Female Text-to-Speech)
 * Handles live microphone recognition, Hinglish/Hindi/English detection,
 * markdown-to-speech cleaning, and priority female voice selection.
 */

export type VoiceInputLang = "en-IN" | "hi-IN" | "en-US";

export interface FemaleVoiceOption {
  voiceURI: string;
  name: string;
  lang: string;
  voice: SpeechSynthesisVoice;
}

const MALE_VOICE_KEYWORDS = [
  "david",
  "mark",
  "george",
  "daniel",
  "ravi",
  "hemant",
  "prabhat",
  "madhur",
  "guy",
  "ryan",
  "liam",
  "christopher",
  "eric",
  "roger",
  "steffan",
  "tony",
  "davis",
  "jason",
  "andrew",
  "brian",
  "alex",
  "fred",
  "aaron",
  "arthur",
  "oliver",
  "thomas",
  "male",
  "man ",
  "boy",
];

const FEMALE_PRIORITY_HINDI = [
  "swara",
  "google हिन्दी",
  "google hindi",
  "neerja",
  "heera",
  "kalpana",
  "veena",
  "lekha",
  "aditi",
  "raveena",
  "priya",
  "kavya",
];

const FEMALE_PRIORITY_ENGLISH = [
  "neerja",
  "heera",
  "aria",
  "jenny",
  "ava",
  "emma",
  "sonia",
  "libby",
  "natasha",
  "google uk english female",
  "google us english",
  "zira",
  "samantha",
  "victoria",
  "karen",
  "moira",
  "tessa",
  "serena",
  "catherine",
  "susan",
  "hazel",
  "linda",
  "eva",
  "female",
];

const HINGLISH_HINT_RE =
  /\b(kya|kaise|kyu|kyon|bhai|yaar|bata|batao|samjha|karo|karna|chahiye|bana|banao|mera|meri|mere|tera|teri|hai|hain|nahi|nhi|haan|han|sun|bolo|bol|awaj|ladki|kar|raha|rahi|hoon|hun|aap|tum|acha|accha|theek|thik)\b/i;

function isMaleVoice(name: string): boolean {
  const lower = name.toLowerCase();
  if (lower.includes("female")) return false;
  return MALE_VOICE_KEYWORDS.some((kw) => lower.includes(kw));
}

function scoreFemaleVoice(voice: SpeechSynthesisVoice, preferHindi: boolean): number {
  const name = voice.name.toLowerCase();
  const lang = (voice.lang || "").toLowerCase();
  if (isMaleVoice(name)) return -1000;

  let score = 0;
  if (name.includes("natural") || name.includes("online") || name.includes("neural")) score += 180;
  if (name.includes("google")) score += 90;
  if (name.includes("female")) score += 60;

  const priorityList = preferHindi
    ? [...FEMALE_PRIORITY_HINDI, ...FEMALE_PRIORITY_ENGLISH]
    : [...FEMALE_PRIORITY_ENGLISH, ...FEMALE_PRIORITY_HINDI];

  const idx = priorityList.findIndex((kw) => name.includes(kw));
  if (idx !== -1) {
    score += 200 - idx * 5;
  }

  if (preferHindi) {
    if (lang.startsWith("hi")) score += 90;
    else if (lang === "en-in") score += 70;
    else if (lang.startsWith("en")) score += 20;
  } else {
    if (lang === "en-in") score += 75;
    else if (lang.startsWith("en")) score += 65;
    else if (lang.startsWith("hi")) score += 25;
  }

  return score;
}

export function isSpeechRecognitionSupported(): boolean {
  if (typeof window === "undefined") return false;
  const win = window as unknown as {
    SpeechRecognition?: unknown;
    webkitSpeechRecognition?: unknown;
  };
  return Boolean(win.SpeechRecognition || win.webkitSpeechRecognition);
}

export function isSpeechSynthesisSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function getFemaleVoices(preferHindi = false): FemaleVoiceOption[] {
  if (!isSpeechSynthesisSupported()) return [];
  const all = window.speechSynthesis.getVoices();
  const ranked = all
    .filter((v) => !isMaleVoice(v.name))
    .sort((a, b) => scoreFemaleVoice(b, preferHindi) - scoreFemaleVoice(a, preferHindi));

  const pool = ranked.length > 0 ? ranked : all;
  return pool.map((voice) => ({
    voiceURI: voice.voiceURI,
    name: voice.name,
    lang: voice.lang,
    voice,
  }));
}

export function pickBestFemaleVoice(
  text: string,
  preferredVoiceURI?: string
): { voice: SpeechSynthesisVoice | null; isHindiLike: boolean } {
  if (!isSpeechSynthesisSupported()) return { voice: null, isHindiLike: false };
  const all = window.speechSynthesis.getVoices();
  if (all.length === 0) return { voice: null, isHindiLike: false };

  const hasDevanagari = /[\u0900-\u097F]/.test(text);
  const isHindiLike = hasDevanagari || HINGLISH_HINT_RE.test(text);

  if (preferredVoiceURI) {
    const manual = all.find((v) => v.voiceURI === preferredVoiceURI && !isMaleVoice(v.name));
    if (manual) return { voice: manual, isHindiLike };
  }

  const ranked = [...all].sort(
    (a, b) => scoreFemaleVoice(b, isHindiLike) - scoreFemaleVoice(a, isHindiLike)
  );
  return { voice: ranked[0] || all[0], isHindiLike };
}

export function cleanTextForSpeech(markdown: string): string {
  if (!markdown) return "";
  let text = markdown;

  // Replace fenced code blocks with a brief spoken note instead of reading syntax
  text = text.replace(/```[\s\S]*?```/g, " Code snippet workspace mein tayyar hai. ");
  // Remove inline code backticks while keeping identifiers readable
  text = text.replace(/`([^`]+)`/g, "$1");
  // Convert markdown links [label](url) -> label
  text = text.replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, "$1");
  // Remove raw URLs
  text = text.replace(/https?:\/\/\S+/g, "");
  // Remove LaTeX math delimiters
  text = text.replace(/\$\$[\s\S]*?\$\$/g, " formula ");
  text = text.replace(/\$([^$]+)\$/g, "$1");
  // Strip markdown headers, blockquotes, bold/italic, list markers, table pipes, emojis
  text = text.replace(/^#{1,6}\s+/gm, "");
  text = text.replace(/^>\s?/gm, "");
  text = text.replace(/[*_~]+/g, "");
  text = text.replace(/^\s*[-+•]\s+/gm, "");
  text = text.replace(/\|/g, ", ");
  text = text.replace(/[—–·]+/g, ", ");
  text = text.replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\uFE0F]/gu, " ");
  // Collapse whitespace
  text = text.replace(/\s+/g, " ").trim();
  return text;
}

function splitIntoSpeechChunks(text: string, maxLen = 190): string[] {
  if (!text) return [];
  const sentences = text.split(/(?<=[.!?।\n])\s+/);
  const chunks: string[] = [];
  let current = "";

  for (const sentence of sentences) {
    const clean = sentence.trim();
    if (!clean) continue;
    if (clean.length > maxLen) {
      if (current) {
        chunks.push(current);
        current = "";
      }
      const words = clean.split(" ");
      let part = "";
      for (const word of words) {
        if ((part + " " + word).trim().length > maxLen) {
          if (part) chunks.push(part);
          part = word;
        } else {
          part = part ? `${part} ${word}` : word;
        }
      }
      if (part) chunks.push(part);
      continue;
    }

    if ((current + " " + clean).trim().length > maxLen) {
      if (current) chunks.push(current);
      current = clean;
    } else {
      current = current ? `${current} ${clean}` : clean;
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

let activeSpeechSessionId = 0;

export function primeSpeechSynthesis(): void {
  if (!isSpeechSynthesisSupported()) return;
  try {
    const u = new SpeechSynthesisUtterance(" ");
    u.volume = 0;
    u.rate = 10;
    window.speechSynthesis.speak(u);
  } catch {
    // non-fatal
  }
}

export function stopSpeaking(): void {
  activeSpeechSessionId += 1;
  if (isSpeechSynthesisSupported()) {
    window.speechSynthesis.cancel();
  }
}

export function speakAsFemale(
  text: string,
  options?: {
    preferredVoiceURI?: string;
    onStart?: () => void;
    onEnd?: () => void;
    onError?: () => void;
  }
): void {
  if (!isSpeechSynthesisSupported()) {
    options?.onError?.();
    return;
  }

  const speakable = cleanTextForSpeech(text);
  if (!speakable) {
    options?.onEnd?.();
    return;
  }

  activeSpeechSessionId += 1;
  const sessionId = activeSpeechSessionId;
  window.speechSynthesis.cancel();

  const chunks = splitIntoSpeechChunks(speakable);
  if (chunks.length === 0) {
    options?.onEnd?.();
    return;
  }

  const { voice, isHindiLike } = pickBestFemaleVoice(speakable, options?.preferredVoiceURI);
  const isKnownFemale = voice ? !isMaleVoice(voice.name) : false;
  const isNeural = voice
    ? voice.name.toLowerCase().includes("natural") ||
      voice.name.toLowerCase().includes("online") ||
      voice.name.toLowerCase().includes("neural") ||
      voice.name.toLowerCase().includes("google")
    : false;

  let index = 0;
  let started = false;

  const speakNext = () => {
    if (sessionId !== activeSpeechSessionId) return;
    if (index >= chunks.length) {
      options?.onEnd?.();
      return;
    }
    const utterance = new SpeechSynthesisUtterance(chunks[index]);
    if (voice) {
      utterance.voice = voice;
      utterance.lang = voice.lang || (isHindiLike ? "hi-IN" : "en-IN");
    } else {
      utterance.lang = isHindiLike ? "hi-IN" : "en-IN";
    }
    // Warm, natural human female pitch & comfortable unhurried cadence
    utterance.pitch = isNeural ? 1.03 : isKnownFemale ? 1.07 : 1.18;
    utterance.rate = isNeural ? 0.99 : 0.97;
    utterance.volume = 1.0;

    utterance.onstart = () => {
      if (sessionId !== activeSpeechSessionId) return;
      if (!started) {
        started = true;
        options?.onStart?.();
      }
    };
    utterance.onend = () => {
      if (sessionId !== activeSpeechSessionId) return;
      index += 1;
      speakNext();
    };
    utterance.onerror = () => {
      if (sessionId !== activeSpeechSessionId) return;
      options?.onEnd?.();
    };

    window.speechSynthesis.speak(utterance);
    window.speechSynthesis.resume();
  };

  // Allow Web Speech API cancel() queue to flush cleanly before speaking new session
  setTimeout(() => {
    if (sessionId === activeSpeechSessionId) {
      speakNext();
    }
  }, 45);
}

export interface SpeechRecognizerHandle {
  stop: () => void;
  abort: () => void;
}

export function startVoiceListening(options: {
  lang: VoiceInputLang;
  silenceMs?: number;
  onInterim?: (text: string) => void;
  onFinal: (transcript: string) => void;
  onNoSpeech?: () => void;
  onError?: (message: string, fatal?: boolean) => void;
  onEnd?: () => void;
}): SpeechRecognizerHandle | null {
  const win = window as unknown as {
    SpeechRecognition?: new () => {
      lang: string;
      continuous: boolean;
      interimResults: boolean;
      maxAlternatives: number;
      onresult: (ev: {
        resultIndex: number;
        results: ArrayLike<{ isFinal?: boolean } & ArrayLike<{ transcript: string }>>;
      }) => void;
      onerror: (ev: { error?: string }) => void;
      onend: () => void;
      start: () => void;
      stop: () => void;
      abort: () => void;
    };
    webkitSpeechRecognition?: new () => {
      lang: string;
      continuous: boolean;
      interimResults: boolean;
      maxAlternatives: number;
      onresult: (ev: {
        resultIndex: number;
        results: ArrayLike<{ isFinal?: boolean } & ArrayLike<{ transcript: string }>>;
      }) => void;
      onerror: (ev: { error?: string }) => void;
      onend: () => void;
      start: () => void;
      stop: () => void;
      abort: () => void;
    };
  };

  const SpeechRec = win.SpeechRecognition || win.webkitSpeechRecognition;
  if (!SpeechRec) {
    options.onError?.(
      "Voice microphone (Web Speech API) is not supported in this browser. Please use Chrome or Edge.",
      true
    );
    return null;
  }

  const rec = new SpeechRec();
  rec.lang = options.lang;
  rec.continuous = true;
  rec.interimResults = true;
  rec.maxAlternatives = 1;

  const silenceDelay = options.silenceMs ?? 950;
  let latestTranscript = "";
  let deliveredFinal = false;
  let aborted = false;
  let silenceTimer: ReturnType<typeof setTimeout> | null = null;

  const clearSilenceTimer = () => {
    if (silenceTimer !== null) {
      clearTimeout(silenceTimer);
      silenceTimer = null;
    }
  };

  const flushAndStop = () => {
    clearSilenceTimer();
    const spoken = latestTranscript.trim();
    if (spoken && !deliveredFinal && !aborted) {
      deliveredFinal = true;
      options.onFinal(spoken);
    }
    try {
      rec.stop();
    } catch {
      // already stopped
    }
  };

  rec.onresult = (ev) => {
    const parts: string[] = [];
    for (let i = 0; i < ev.results.length; i += 1) {
      const t = ev.results[i]?.[0]?.transcript?.trim();
      if (t) parts.push(t);
    }
    const combined = parts.join(" ").trim();
    if (combined) {
      latestTranscript = combined;
      options.onInterim?.(combined);
      clearSilenceTimer();
      // Auto-send immediately after user pauses speaking
      silenceTimer = setTimeout(flushAndStop, silenceDelay);
    }
  };

  rec.onerror = (ev) => {
    const code = ev?.error || "unknown";
    clearSilenceTimer();
    if (code === "no-speech") {
      if (options.onNoSpeech) {
        options.onNoSpeech();
      } else {
        options.onError?.("Koi awaj sunai nahi di — mic ke paas bolkar dubara try karo.");
      }
    } else if (code === "not-allowed" || code === "service-not-allowed") {
      options.onError?.("Microphone permission blocked hai — browser me mic allow karo.", true);
    } else if (code !== "aborted") {
      options.onError?.(`Voice input error: ${code}`, false);
    }
  };

  rec.onend = () => {
    clearSilenceTimer();
    const spoken = latestTranscript.trim();
    if (spoken && !deliveredFinal && !aborted) {
      deliveredFinal = true;
      options.onFinal(spoken);
    }
    options.onEnd?.();
  };

  rec.start();
  return {
    stop: () => {
      flushAndStop();
    },
    abort: () => {
      aborted = true;
      clearSilenceTimer();
      try {
        rec.abort();
      } catch {
        // ignore
      }
    },
  };
}
