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

const STRICT_WAKE_RE =
  /\b(barbarik|hey\s+barbarik|ok\s+barbarik|hi\s+barbarik|sun\s+barbarik|suno\s+barbarik|barbarik\s+ji|hey\s+ai|ok\s+ai|sun\s+ai|suno\s+ai)\b/i;

const THIRD_PARTY_CHATTER_RE =
  /\b(bhai|bro|mummy|papa|didi|bhaiya|sir|mam|uncle|aunty|rahul|amit|rohit|aman|ankit|priya|neha|vikas|pooja|arjun)\b/i;

const TV_MEDIA_HINT_RE =
  /\b(breaking news|headlines|subscribe|like and share|bell icon|sponsored|advertisement|order now|call now|namaskar dosto|swagat hai|aaj ke samachar|taza khabar|match summary|wicket|innings|episode|promo|serial|commercial|channel ko)\b/i;

const EXPLICIT_BARGE_STOP_RE =
  /\b(barbarik\s+ruko|barbarik\s+stop|stop\s+barbarik|ruko\s+barbarik|hey\s+barbarik\s+(?:stop|ruko)|stop\s+speaking|stop\s+talking|shut\s+up|chup\s+raho|chup\s+ho\s+jao|bas\s+karo|band\s+karo|ruk\s+jao)\b/i;

const PURE_STOP_CMD_RE =
  /^(?:hey\s+|ok\s+|sun\s+|suno\s+)?(?:barbarik\s*)?(?:stop|ruko|ruk\s+jao|chup|chup\s+raho|chup\s+ho\s+jao|bas|bas\s+karo|band\s+karo|stop\s+speaking|stop\s+talking|shut\s+up)(?:\s+barbarik)?[.!?]*$/i;

export function isStrictWakeCommand(text: string): boolean {
  return STRICT_WAKE_RE.test(text);
}

export function isPureStopCommand(text: string): boolean {
  return PURE_STOP_CMD_RE.test(text.trim());
}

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
let lastSpokenText = "";
let lastSpokenEndedAt = 0;
let speechStartedAt = 0;

export function getActiveSpokenText(): string {
  return activeSpokenText;
}

export function getSpeechStartedAt(): number {
  return speechStartedAt;
}

function archiveActiveSpokenText(): void {
  if (activeSpokenText) {
    lastSpokenText = activeSpokenText;
    lastSpokenEndedAt = Date.now();
  }
  activeSpokenText = "";
}

function normalizeEchoWords(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9\u0900-\u097f\s]/g, " ")
    .trim()
    .split(/\s+/)
    .filter((w) => w.length >= 2);
}

export function isEchoOfCurrentSpeech(heardText: string, spokenText = activeSpokenText): boolean {
  const cleanHeard = heardText.toLowerCase().replace(/[^a-z0-9\u0900-\u097f\s]/g, " ").trim();
  if (!cleanHeard) return true;

  const candidateTexts: string[] = [];
  if (spokenText) candidateTexts.push(spokenText);
  if (lastSpokenText && Date.now() - lastSpokenEndedAt <= 2800) {
    candidateTexts.push(lastSpokenText);
  }
  if (candidateTexts.length === 0) return false;

  const heardWords = normalizeEchoWords(cleanHeard);
  if (heardWords.length === 0) return true;

  for (const candidate of candidateTexts) {
    const cleanSpoken = candidate.toLowerCase().replace(/[^a-z0-9\u0900-\u097f\s]/g, " ");
    if (cleanHeard.length >= 4 && cleanSpoken.includes(cleanHeard)) {
      return true;
    }
    const spokenSet = new Set(cleanSpoken.split(/\s+/));
    const overlap = heardWords.filter((w) => spokenSet.has(w)).length;
    if (overlap / heardWords.length >= 0.5) {
      return true;
    }
  }
  return false;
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
  speechStartedAt = 0;
  archiveActiveSpokenText();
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
  speechStartedAt = Date.now();
  window.speechSynthesis.cancel();

  const chunks = splitIntoSpeechChunks(speakable);
  if (chunks.length === 0) {
    archiveActiveSpokenText();
    options?.onEnd?.();
    return;
  }

  const { voice: initialVoice, isHindiLike } = pickBestFemaleVoice(
    speakable,
    options?.preferredVoiceURI
  );
  const targetRate = Math.max(0.85, Math.min(1.6, options?.rate ?? 1.18));

  const pickLocalFallbackVoice = (excludeUri?: string): SpeechSynthesisVoice | null => {
    const all = window.speechSynthesis.getVoices();
    const localPool = all.filter(
      (v) => v.localService !== false && !isMaleVoice(v.name) && v.voiceURI !== excludeUri
    );
    if (localPool.length > 0) {
      localPool.sort((a, b) => scoreFemaleVoice(b, isHindiLike) - scoreFemaleVoice(a, isHindiLike));
      return localPool[0];
    }
    const anyFemale = all.filter((v) => !isMaleVoice(v.name) && v.voiceURI !== excludeUri);
    return anyFemale[0] || null;
  };

  let activeVoice: SpeechSynthesisVoice | null = initialVoice;
  let usedFallback = false;
  let index = 0;
  let started = false;
  let chunkStartTimer: ReturnType<typeof setTimeout> | null = null;
  let chunkMaxTimer: ReturnType<typeof setTimeout> | null = null;
  let keepAliveTimer: ReturnType<typeof setInterval> | null = null;

  const clearTimers = () => {
    if (chunkStartTimer !== null) {
      clearTimeout(chunkStartTimer);
      chunkStartTimer = null;
    }
    if (chunkMaxTimer !== null) {
      clearTimeout(chunkMaxTimer);
      chunkMaxTimer = null;
    }
  };

  const finishSession = () => {
    clearTimers();
    if (keepAliveTimer !== null) {
      clearInterval(keepAliveTimer);
      keepAliveTimer = null;
    }
    archiveActiveSpokenText();
    speechStartedAt = 0;
    options?.onEnd?.();
  };

  // Chrome pauses long SpeechSynthesis utterances (~14s) unless gently resumed periodically
  keepAliveTimer = setInterval(() => {
    if (sessionId !== activeSpeechSessionId) {
      if (keepAliveTimer !== null) {
        clearInterval(keepAliveTimer);
        keepAliveTimer = null;
      }
      return;
    }
    try {
      if (window.speechSynthesis.paused) {
        window.speechSynthesis.resume();
      }
    } catch {
      // ignore
    }
  }, 3500);

  const speakNext = () => {
    clearTimers();
    if (sessionId !== activeSpeechSessionId) {
      if (keepAliveTimer !== null) {
        clearInterval(keepAliveTimer);
        keepAliveTimer = null;
      }
      return;
    }
    if (index >= chunks.length) {
      finishSession();
      return;
    }

    const chunkText = chunks[index];
    const utterance = new SpeechSynthesisUtterance(chunkText);
    const isKnownFemale = activeVoice ? !isMaleVoice(activeVoice.name) : false;
    const isNeural = activeVoice
      ? activeVoice.name.toLowerCase().includes("natural") ||
        activeVoice.name.toLowerCase().includes("online") ||
        activeVoice.name.toLowerCase().includes("neural") ||
        activeVoice.name.toLowerCase().includes("google")
      : false;

    if (activeVoice) {
      utterance.voice = activeVoice;
      utterance.lang = activeVoice.lang || (isHindiLike ? "hi-IN" : "en-IN");
    } else {
      utterance.lang = isHindiLike ? "hi-IN" : "en-IN";
    }
    utterance.pitch = isNeural ? 1.03 : isKnownFemale ? 1.07 : 1.18;
    utterance.rate = targetRate;
    utterance.volume = 1.0;

    let chunkStarted = false;
    let settled = false;

    const retryWithLocalVoice = () => {
      if (settled || sessionId !== activeSpeechSessionId) return;
      settled = true;
      clearTimers();
      usedFallback = true;
      activeVoice = pickLocalFallbackVoice(activeVoice?.voiceURI);
      try {
        window.speechSynthesis.cancel();
      } catch {
        // ignore
      }
      setTimeout(() => {
        if (sessionId === activeSpeechSessionId) speakNext();
      }, 40);
    };

    utterance.onstart = () => {
      if (settled || sessionId !== activeSpeechSessionId) return;
      chunkStarted = true;
      if (chunkStartTimer !== null) {
        clearTimeout(chunkStartTimer);
        chunkStartTimer = null;
      }
      if (!started) {
        started = true;
        speechStartedAt = Date.now();
        options?.onStart?.();
      }
    };
    utterance.onend = () => {
      if (settled || sessionId !== activeSpeechSessionId) return;
      settled = true;
      clearTimers();
      index += 1;
      speakNext();
    };
    utterance.onerror = () => {
      if (settled || sessionId !== activeSpeechSessionId) return;
      if (!chunkStarted && !usedFallback) {
        retryWithLocalVoice();
        return;
      }
      settled = true;
      finishSession();
    };

    // If selected (e.g. online) voice stalls and never starts within 2s, fall back to local OS voice
    chunkStartTimer = setTimeout(() => {
      if (!chunkStarted && !settled && sessionId === activeSpeechSessionId) {
        if (!usedFallback) {
          retryWithLocalVoice();
        } else {
          // Force finish so isSpeaking never stays permanently stuck true
          settled = true;
          finishSession();
        }
      }
    }, 2200);

    // Safety ceiling per chunk in case Chrome drops onend
    chunkMaxTimer = setTimeout(() => {
      if (!settled && sessionId === activeSpeechSessionId) {
        settled = true;
        index += 1;
        speakNext();
      }
    }, Math.max(12000, chunkText.length * 165));

    window.speechSynthesis.speak(utterance);
    window.speechSynthesis.resume();
  };

  setTimeout(() => {
    if (sessionId === activeSpeechSessionId) {
      speakNext();
    } else if (keepAliveTimer !== null) {
      clearInterval(keepAliveTimer);
      keepAliveTimer = null;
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

    // Keep near-mic active voice frames above 35% of peak RMS so background TV doesn't dilute the print
    const peakObservedRms = Math.max(...rmsValues);
    const activeFloor = Math.max(0.018, peakObservedRms * 0.35);
    const strongIndices = rmsValues
      .map((val, idx) => (val >= activeFloor ? idx : -1))
      .filter((idx) => idx >= 0);
    const chosenIndices = strongIndices.length >= 6 ? strongIndices : vectors.map((_, idx) => idx);

    const avgVec = new Array<number>(vectors[0].length).fill(0);
    let centroidSum = 0;
    let rmsSum = 0;
    for (const idx of chosenIndices) {
      const v = vectors[idx];
      for (let i = 0; i < avgVec.length; i += 1) avgVec[i] += v[i];
      centroidSum += centroids[idx];
      rmsSum += rmsValues[idx];
    }
    const norm = Math.sqrt(avgVec.reduce((acc, v) => acc + v * v, 0)) || 1;
    const normalized = avgVec.map((v) => v / norm);
    const avgCentroid = centroidSum / chosenIndices.length;
    const avgRms = rmsSum / chosenIndices.length;

    const profile: BossVoiceProfile = {
      vector: normalized,
      centroidHz: Math.round(avgCentroid),
      rmsBaseline: Number(avgRms.toFixed(4)),
      samplesCount: chosenIndices.length,
      enrolledAt: new Date().toISOString(),
    };
    localStorage.setItem(BOSS_VOICEPRINT_STORAGE_KEY, JSON.stringify(profile));
    return profile;
  } finally {
    stream.getTracks().forEach((t) => t.stop());
    await ctx.close().catch(() => undefined);
  }
}

export interface LiveVoiceSnapshot {
  similarity: number | null;
  rmsRatio: number | null;
  avgRms: number;
  peakRms: number;
  voicedFrames: number;
}

export interface LiveVoiceMatcherHandle {
  getRecentSimilarity: () => number | null;
  getSnapshot: () => LiveVoiceSnapshot;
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
    const recentRms: number[] = [];
    let peakRms = 0;

    const rmsGate = profile ? Math.max(0.012, profile.rmsBaseline * 0.28) : 0.012;

    const timer = setInterval(() => {
      analyser.getByteTimeDomainData(timeData);
      let sq = 0;
      for (let i = 0; i < timeData.length; i += 1) {
        const centered = (timeData[i] - 128) / 128;
        sq += centered * centered;
      }
      const rms = Math.sqrt(sq / timeData.length);
      if (rms > peakRms) peakRms = rms;

      if (rms > rmsGate) {
        recentRms.push(rms);
        if (recentRms.length > 20) recentRms.shift();

        if (profile) {
          analyser.getByteFrequencyData(freqData);
          const feat = extractAcousticFeatures(freqData, ctx.sampleRate);
          if (feat.centroidHz > 120) {
            const cos = cosineSimilarity(feat.vector, profile.vector);
            const centroidFactor = Math.max(
              0,
              1 - Math.abs(feat.centroidHz - profile.centroidHz) / Math.max(profile.centroidHz, 600)
            );
            const score = cos * 0.74 + centroidFactor * 0.26;
            recentScores.push(score);
            if (recentScores.length > 20) recentScores.shift();
          }
        }
      }
    }, 85);

    const buildSnapshot = (): LiveVoiceSnapshot => {
      const avgRms =
        recentRms.length > 0 ? recentRms.reduce((a, b) => a + b, 0) / recentRms.length : 0;
      const similarity =
        profile && recentScores.length > 0
          ? recentScores.reduce((a, b) => a + b, 0) / recentScores.length
          : null;
      const rmsRatio =
        profile && profile.rmsBaseline > 0 && recentRms.length > 0
          ? Math.max(peakRms, avgRms) / profile.rmsBaseline
          : null;
      return {
        similarity,
        rmsRatio,
        avgRms,
        peakRms,
        voicedFrames: recentRms.length,
      };
    };

    return {
      getRecentSimilarity: () => buildSnapshot().similarity,
      getSnapshot: buildSnapshot,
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

export function shouldTriggerBargeIn(params: {
  transcript: string;
  voiceSnapshot?: LiveVoiceSnapshot | null;
  hasVoiceProfile: boolean;
  roomAwareMode: boolean;
}): boolean {
  const clean = params.transcript.trim();
  if (!clean) return false;
  if (speechStartedAt > 0 && Date.now() - speechStartedAt < 900) {
    return false;
  }
  if (isEchoOfCurrentSpeech(clean)) {
    return false;
  }

  // Only unmistakable explicit stop phrases interrupt TTS mid-sentence so speaker echo and TV never cut off AI.
  if (EXPLICIT_BARGE_STOP_RE.test(clean)) {
    return true;
  }

  if (
    params.hasVoiceProfile &&
    params.voiceSnapshot &&
    params.voiceSnapshot.voicedFrames >= 3 &&
    params.voiceSnapshot.similarity !== null &&
    params.voiceSnapshot.similarity >= 0.78 &&
    (params.voiceSnapshot.rmsRatio ?? 0) >= 0.65 &&
    clean.split(/\s+/).filter(Boolean).length >= 3
  ) {
    return true;
  }

  return false;
}

export function classifyAmbientSpeech(params: {
  transcript: string;
  confidence: number;
  voiceSimilarity?: number | null;
  voiceSnapshot?: LiveVoiceSnapshot | null;
  hasVoiceProfile: boolean;
  roomAwareMode: boolean;
  isContinuousCall?: boolean;
}): AmbientDecision {
  const clean = params.transcript.trim();
  const words = clean.split(/\s+/).filter(Boolean);

  if (isEchoOfCurrentSpeech(clean)) {
    return { action: "ignore_noise", speakerLabel: "Other Person", reason: "Speaker echo ignored" };
  }

  if (clean.length < 2 || (params.confidence > 0 && params.confidence < 0.56 && words.length < 4)) {
    return { action: "ignore_noise", speakerLabel: "Other Person", reason: "Low confidence background sound" };
  }

  if (!params.roomAwareMode) {
    return { action: "respond", speakerLabel: "Boss", reason: "Direct talk mode" };
  }

  const hasStrictWake = STRICT_WAKE_RE.test(clean);
  const soundsLikeTVOrThirdParty =
    (THIRD_PARTY_CHATTER_RE.test(clean) || TV_MEDIA_HINT_RE.test(clean)) && !hasStrictWake;

  if (soundsLikeTVOrThirdParty) {
    return {
      action: "ambient_observe",
      speakerLabel: "Other Person",
      reason: "TV / third-party chatter ignored",
    };
  }

  if (params.hasVoiceProfile) {
    const snap = params.voiceSnapshot;
    const sim = snap ? snap.similarity : (params.voiceSimilarity ?? null);
    const rmsRatio = snap ? snap.rmsRatio : null;
    const voicedFrames = snap ? snap.voicedFrames : sim !== null ? 3 : 0;

    // Only reject when we actually captured enough acoustic voice frames to verify speaker identity;
    // never drop Boss's fast replies just because audio analyzer warmed up slowly.
    if (voicedFrames >= 3 && sim !== null) {
      if (!hasStrictWake && sim < 0.68) {
        return {
          action: "ambient_observe",
          speakerLabel: "Other Person",
          reason: `Voice ID mismatch (${Math.round(sim * 100)}%)`,
        };
      }
      if (!hasStrictWake && rmsRatio !== null && rmsRatio < 0.35) {
        return {
          action: "ambient_observe",
          speakerLabel: "Other Person",
          reason: "Distant TV / low-volume background ignored",
        };
      }
      if (hasStrictWake && sim < 0.52) {
        return {
          action: "ambient_observe",
          speakerLabel: "Other Person",
          reason: `Distant TV wake mismatch (${Math.round(sim * 100)}%)`,
        };
      }
    }

    return {
      action: "respond",
      speakerLabel: "Boss",
      reason: hasStrictWake ? "Boss wake command verified" : "Boss voice confirmed",
    };
  }

  return {
    action: "respond",
    speakerLabel: "Boss",
    reason: hasStrictWake ? "Direct wake address detected" : "Boss speech confirmed",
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
    if (options.bargeInMode) {
      const startIdx = Math.max(0, ev.resultIndex || 0);
      const bargeParts: string[] = [];
      for (let i = startIdx; i < ev.results.length; i += 1) {
        const t = ev.results[i]?.[0]?.transcript?.trim();
        if (t) bargeParts.push(t);
      }
      const bargeSegment = bargeParts.join(" ").trim();
      if (bargeSegment.length >= 2 && !isEchoOfCurrentSpeech(bargeSegment)) {
        options.onBargeIn?.(bargeSegment);
      }
      return;
    }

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
