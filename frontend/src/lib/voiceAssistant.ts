/**
 * Female Voice Assistant Engine (Speech-to-Text, Natural Fast Female TTS,
 * Real-Time Barge-In Interruption, Boss Spectral Voice ID, and Room-Aware Filter)
 */

export type VoiceInputLang = "en-IN" | "hi-IN" | "en-US";

export interface FemaleVoiceOption {
  voiceURI: string;
  name: string;
  lang: string;
  voice: SpeechSynthesisVoice;
}

export interface BossVoiceProfile {
  vector: number[];
  centroidHz: number;
  rmsBaseline: number;
  samplesCount: number;
  enrolledAt: string;
}

export interface AmbientDecision {
  action: "respond" | "ambient_observe" | "ignore_noise";
  speakerLabel: "Boss" | "Other Person";
  reason: string;
}

const BOSS_VOICEPRINT_STORAGE_KEY = "barbarik_boss_voiceprint";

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
  /\b(kya|kaise|kyu|kyon|bhai|yaar|bata|batao|samjha|karo|karna|chahiye|bana|banao|mera|meri|mere|tera|teri|hai|hain|nahi|nhi|haan|han|sun|bolo|bol|awaj|ladki|kar|raha|rahi|hoon|hun|aap|tum|acha|accha|theek|thik|boss|sonu)\b/i;

const WAKE_OR_DIRECT_ADDRESS_RE =
  /\b(barbarik|sonu|boss|hey|hello|suno|sun na|ok ai|sun|madam|laptop|computer|volume|brightness|battery|screenshot|open|kholo|khol|banao|create|project|ram|cpu|disk)\b/i;

const THIRD_PARTY_CHATTER_RE =
  /\b(bhai|bro|mummy|papa|didi|bhaiya|sir|mam|uncle|aunty|rahul|amit|rohit|aman|ankit|priya|neha|vikas|pooja|arjun)\b/i;

const INTERRUPT_CMD_RE =
  /\b(stop|ruko|wait|chup|bas|pause|band|sun|suno|sonu|boss|hello|hey|barbarik)\b/i;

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

  text = text.replace(/```[\s\S]*?```/g, " Code snippet workspace mein tayyar hai. ");
  text = text.replace(/`([^`]+)`/g, "$1");
  text = text.replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, "$1");
  text = text.replace(/https?:\/\/\S+/g, "");
  text = text.replace(/\$\$[\s\S]*?\$\$/g, " formula ");
  text = text.replace(/\$([^$]+)\$/g, "$1");
  text = text.replace(/^#{1,6}\s+/gm, "");
  text = text.replace(/^>\s?/gm, "");
  text = text.replace(/[*_~]+/g, "");
  text = text.replace(/^\s*[-+•]\s+/gm, "");
  text = text.replace(/\|/g, ", ");
  text = text.replace(/[—–·]+/g, ", ");
  text = text.replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\uFE0F]/gu, " ");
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
let activeSpokenText = "";

export function getActiveSpokenText(): string {
  return activeSpokenText;
}

export function isEchoOfCurrentSpeech(heardText: string, spokenText = activeSpokenText): boolean {
  const cleanHeard = heardText.toLowerCase().replace(/[^a-z0-9\u0900-\u097f\s]/g, " ").trim();
  if (!cleanHeard) return true;
  if (INTERRUPT_CMD_RE.test(cleanHeard) && cleanHeard.split(/\s+/).length <= 3) {
    return false;
  }
  if (!spokenText) return false;
  const cleanSpoken = spokenText.toLowerCase().replace(/[^a-z0-9\u0900-\u097f\s]/g, " ");
  const heardWords = cleanHeard.split(/\s+/).filter((w) => w.length >= 2);
  if (heardWords.length === 0) return true;
  const spokenSet = new Set(cleanSpoken.split(/\s+/));
  const overlap = heardWords.filter((w) => spokenSet.has(w)).length;
  return overlap / heardWords.length >= 0.65;
}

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
  activeSpokenText = "";
  if (isSpeechSynthesisSupported()) {
    window.speechSynthesis.cancel();
  }
}

export function speakAsFemale(
  text: string,
  options?: {
    preferredVoiceURI?: string;
    rate?: number;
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
  activeSpokenText = speakable;
  window.speechSynthesis.cancel();

  const chunks = splitIntoSpeechChunks(speakable);
  if (chunks.length === 0) {
    activeSpokenText = "";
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
  const targetRate = Math.max(0.85, Math.min(1.6, options?.rate ?? 1.18));

  let index = 0;
  let started = false;

  const speakNext = () => {
    if (sessionId !== activeSpeechSessionId) return;
    if (index >= chunks.length) {
      activeSpokenText = "";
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
    utterance.pitch = isNeural ? 1.03 : isKnownFemale ? 1.07 : 1.18;
    utterance.rate = targetRate;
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
      activeSpokenText = "";
      options?.onEnd?.();
    };

    window.speechSynthesis.speak(utterance);
    window.speechSynthesis.resume();
  };

  setTimeout(() => {
    if (sessionId === activeSpeechSessionId) {
      speakNext();
    }
  }, 40);
}

// --- Boss Voice ID (Web Audio Spectral Voiceprint) ---

function extractAcousticFeatures(freqBins: Uint8Array, sampleRate: number) {
  const binCount = freqBins.length;
  const nyquist = sampleRate / 2;
  const hzPerBin = nyquist / binCount;

  const bands = [
    [85, 255],
    [255, 500],
    [500, 1000],
    [1000, 2000],
    [2000, 3800],
    [3800, 6500],
  ];

  const bandEnergy = new Array<number>(bands.length).fill(0);
  let weightedFreqSum = 0;
  let totalMag = 0;

  for (let i = 1; i < binCount; i += 1) {
    const hz = i * hzPerBin;
    if (hz < 80 || hz > 6500) continue;
    const mag = freqBins[i];
    weightedFreqSum += hz * mag;
    totalMag += mag;
    for (let b = 0; b < bands.length; b += 1) {
      if (hz >= bands[b][0] && hz < bands[b][1]) {
        bandEnergy[b] += mag;
        break;
      }
    }
  }

  const norm = Math.sqrt(bandEnergy.reduce((acc, v) => acc + v * v, 0)) || 1;
  const vector = bandEnergy.map((v) => v / norm);
  const centroidHz = totalMag > 0 ? weightedFreqSum / totalMag : 0;
  return { vector, centroidHz };
}

function cosineSimilarity(a: number[], b: number[]): number {
  const len = Math.min(a.length, b.length);
  let dot = 0;
  let ma = 0;
  let mb = 0;
  for (let i = 0; i < len; i += 1) {
    dot += a[i] * b[i];
    ma += a[i] * a[i];
    mb += b[i] * b[i];
  }
  const denom = Math.sqrt(ma) * Math.sqrt(mb);
  return denom > 0 ? dot / denom : 0;
}

export function getSavedBossVoiceProfile(): BossVoiceProfile | null {
  try {
    const raw = localStorage.getItem(BOSS_VOICEPRINT_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as BossVoiceProfile;
    if (Array.isArray(parsed.vector) && parsed.vector.length > 0) return parsed;
    return null;
  } catch {
    return null;
  }
}

export function clearBossVoiceProfile(): void {
  localStorage.removeItem(BOSS_VOICEPRINT_STORAGE_KEY);
}

export async function enrollBossVoice(
  onProgress?: (percent: number) => void
): Promise<BossVoiceProfile> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });

  const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const ctx = new AudioCtx();
  const source = ctx.createMediaStreamSource(stream);
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 2048;
  source.connect(analyser);

  const freqData = new Uint8Array(analyser.frequencyBinCount);
  const timeData = new Uint8Array(analyser.fftSize);
  const vectors: number[][] = [];
  const centroids: number[] = [];
  const rmsValues: number[] = [];

  try {
    const totalMs = 3600;
    const stepMs = 75;
    const steps = Math.floor(totalMs / stepMs);

    for (let s = 0; s < steps; s += 1) {
      await new Promise((r) => setTimeout(r, stepMs));
      analyser.getByteTimeDomainData(timeData);
      let sq = 0;
      for (let i = 0; i < timeData.length; i += 1) {
        const centered = (timeData[i] - 128) / 128;
        sq += centered * centered;
      }
      const rms = Math.sqrt(sq / timeData.length);
      if (rms > 0.015) {
        analyser.getByteFrequencyData(freqData);
        const feat = extractAcousticFeatures(freqData, ctx.sampleRate);
        if (feat.centroidHz > 120) {
          vectors.push(feat.vector);
          centroids.push(feat.centroidHz);
          rmsValues.push(rms);
        }
      }
      onProgress?.(Math.min(100, Math.round(((s + 1) / steps) * 100)));
    }

    if (vectors.length < 6) {
      throw new Error("Aapki awaz clear record nahi hui — mic ke paas 3-4 second bol kar dubara try karein.");
    }

    const avgVec = new Array<number>(vectors[0].length).fill(0);
    for (const v of vectors) {
      for (let i = 0; i < avgVec.length; i += 1) avgVec[i] += v[i];
    }
    const norm = Math.sqrt(avgVec.reduce((acc, v) => acc + v * v, 0)) || 1;
    const normalized = avgVec.map((v) => v / norm);
    const avgCentroid = centroids.reduce((a, b) => a + b, 0) / centroids.length;
    const avgRms = rmsValues.reduce((a, b) => a + b, 0) / rmsValues.length;

    const profile: BossVoiceProfile = {
      vector: normalized,
      centroidHz: Math.round(avgCentroid),
      rmsBaseline: Number(avgRms.toFixed(4)),
      samplesCount: vectors.length,
      enrolledAt: new Date().toISOString(),
    };
    localStorage.setItem(BOSS_VOICEPRINT_STORAGE_KEY, JSON.stringify(profile));
    return profile;
  } finally {
    stream.getTracks().forEach((t) => t.stop());
    await ctx.close().catch(() => undefined);
  }
}

export interface LiveVoiceMatcherHandle {
  getRecentSimilarity: () => number | null;
  stop: () => void;
}

export async function startLiveVoiceMatcher(
  profile: BossVoiceProfile | null
): Promise<LiveVoiceMatcherHandle | null> {
  if (!profile || !navigator.mediaDevices?.getUserMedia) return null;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    const ctx = new AudioCtx();
    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 2048;
    source.connect(analyser);

    const freqData = new Uint8Array(analyser.frequencyBinCount);
    const timeData = new Uint8Array(analyser.fftSize);
    const recentScores: number[] = [];

    const timer = setInterval(() => {
      analyser.getByteTimeDomainData(timeData);
      let sq = 0;
      for (let i = 0; i < timeData.length; i += 1) {
        const centered = (timeData[i] - 128) / 128;
        sq += centered * centered;
      }
      const rms = Math.sqrt(sq / timeData.length);
      if (rms > Math.max(0.012, profile.rmsBaseline * 0.3)) {
        analyser.getByteFrequencyData(freqData);
        const feat = extractAcousticFeatures(freqData, ctx.sampleRate);
        if (feat.centroidHz > 120) {
          const cos = cosineSimilarity(feat.vector, profile.vector);
          const centroidFactor = Math.max(
            0,
            1 - Math.abs(feat.centroidHz - profile.centroidHz) / Math.max(profile.centroidHz, 600)
          );
          const score = cos * 0.72 + centroidFactor * 0.28;
          recentScores.push(score);
          if (recentScores.length > 18) recentScores.shift();
        }
      }
    }, 90);

    return {
      getRecentSimilarity: () => {
        if (recentScores.length === 0) return null;
        return recentScores.reduce((a, b) => a + b, 0) / recentScores.length;
      },
      stop: () => {
        clearInterval(timer);
        stream.getTracks().forEach((t) => t.stop());
        void ctx.close().catch(() => undefined);
      },
    };
  } catch {
    return null;
  }
}

export function classifyAmbientSpeech(params: {
  transcript: string;
  confidence: number;
  voiceSimilarity: number | null;
  hasVoiceProfile: boolean;
  roomAwareMode: boolean;
}): AmbientDecision {
  const clean = params.transcript.trim();
  const words = clean.split(/\s+/).filter(Boolean);

  if (clean.length < 2 || (params.confidence > 0 && params.confidence < 0.4 && words.length < 2)) {
    return { action: "ignore_noise", speakerLabel: "Other Person", reason: "Low confidence background sound" };
  }

  if (!params.roomAwareMode) {
    return { action: "respond", speakerLabel: "Boss", reason: "Direct talk mode" };
  }

  const mentionsDirectAddress = WAKE_OR_DIRECT_ADDRESS_RE.test(clean);
  const soundsLikeOtherPersonChatter = THIRD_PARTY_CHATTER_RE.test(clean) && !mentionsDirectAddress;

  if (soundsLikeOtherPersonChatter) {
    return {
      action: "ambient_observe",
      speakerLabel: "Other Person",
      reason: "Third-party conversation observed silently",
    };
  }

  if (params.hasVoiceProfile && params.voiceSimilarity !== null) {
    if (params.voiceSimilarity < 0.66 && !mentionsDirectAddress) {
      return {
        action: "ambient_observe",
        speakerLabel: "Other Person",
        reason: `Voice ID mismatch (${Math.round(params.voiceSimilarity * 100)}%)`,
      };
    }
  }

  return {
    action: "respond",
    speakerLabel: "Boss",
    reason: mentionsDirectAddress ? "Direct address detected" : "Boss voice confirmed",
  };
}

export interface SpeechRecognizerHandle {
  stop: () => void;
  abort: () => void;
}

export function startVoiceListening(options: {
  lang: VoiceInputLang;
  silenceMs?: number;
  bargeInMode?: boolean;
  onInterim?: (text: string) => void;
  onBargeIn?: (text: string) => void;
  onFinal: (transcript: string, confidence?: number) => void;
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
        results: ArrayLike<{ isFinal?: boolean } & ArrayLike<{ transcript: string; confidence?: number }>>;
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
        results: ArrayLike<{ isFinal?: boolean } & ArrayLike<{ transcript: string; confidence?: number }>>;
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

  const silenceDelay = options.silenceMs ?? 750;
  let latestTranscript = "";
  let latestConfidence = 0;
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
      options.onFinal(spoken, latestConfidence);
    }
    try {
      rec.stop();
    } catch {
      // already stopped
    }
  };

  rec.onresult = (ev) => {
    const parts: string[] = [];
    let confSum = 0;
    let confCount = 0;
    for (let i = 0; i < ev.results.length; i += 1) {
      const alt = ev.results[i]?.[0];
      const t = alt?.transcript?.trim();
      if (t) parts.push(t);
      if (typeof alt?.confidence === "number" && alt.confidence > 0) {
        confSum += alt.confidence;
        confCount += 1;
      }
    }
    const combined = parts.join(" ").trim();
    const avgConf = confCount > 0 ? confSum / confCount : 0;

    if (combined) {
      if (options.bargeInMode) {
        if (!isEchoOfCurrentSpeech(combined) && combined.length >= 2) {
          options.onBargeIn?.(combined);
        }
        return;
      }

      latestTranscript = combined;
      latestConfidence = avgConf;
      options.onInterim?.(combined);
      clearSilenceTimer();
      silenceTimer = setTimeout(flushAndStop, silenceDelay);
    }
  };

  rec.onerror = (ev) => {
    const code = ev?.error || "unknown";
    clearSilenceTimer();
    if (code === "no-speech") {
      if (!options.bargeInMode) {
        if (options.onNoSpeech) {
          options.onNoSpeech();
        } else {
          options.onError?.("Koi awaj sunai nahi di — mic ke paas bolkar dubara try karo.");
        }
      }
    } else if (code === "not-allowed" || code === "service-not-allowed") {
      options.onError?.("Microphone permission blocked hai — browser me mic allow karo.", true);
    } else if (code !== "aborted" && !options.bargeInMode) {
      options.onError?.(`Voice input error: ${code}`, false);
    }
  };

  rec.onend = () => {
    clearSilenceTimer();
    const spoken = latestTranscript.trim();
    if (!options.bargeInMode && spoken && !deliveredFinal && !aborted) {
      deliveredFinal = true;
      options.onFinal(spoken, latestConfidence);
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
