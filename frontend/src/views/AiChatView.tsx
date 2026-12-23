import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BookmarkPlus,
  Bot,
  Brain,
  Check,
  Copy,
  Ear,
  Edit3,
  Eraser,
  Laptop,
  Layers,
  Loader2,
  MessageSquarePlus,
  Mic,
  MicOff,
  Paperclip,
  PhoneCall,
  PhoneOff,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  Square,
  Terminal,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { AgentTraceCard } from "../components/AgentTraceCard";
import { AIProviderSetupForm } from "../components/AIProviderSetupForm";
import { MarkdownRenderer } from "../components/MarkdownRenderer";
import { MemoryDrawer } from "../components/MemoryDrawer";
import { StructuredAnalysisCard } from "../components/StructuredAnalysisCard";
import { api, ApiError } from "../lib/api";
import {
  checkLocalPcAgent,
  executeOnLocalPcAgent,
  type PcAgentResult,
} from "../lib/pcBridge";
import {
  classifyAmbientSpeech,
  clearBossVoiceProfile,
  enrollBossVoice,
  getFemaleVoices,
  getSavedBossVoiceProfile,
  isPureStopCommand,
  primeSpeechSynthesis,
  shouldTriggerBargeIn,
  speakAsFemale,
  startLiveVoiceMatcher,
  startVoiceListening,
  stopSpeaking,
  type BossVoiceProfile,
  type FemaleVoiceOption,
  type LiveVoiceMatcherHandle,
  type SpeechRecognizerHandle,
  type VoiceInputLang,
} from "../lib/voiceAssistant";
import type {
  AgentPlanStep,
  AgentToolEvent,
  AIProviderStatus,
  ChatActionType,
  ChatMessage,
  CompanionProfileState,
  ConversationSummary,
  ExpertiseLevel,
  ImageAttachmentInput,
  ProjectDetail,
} from "../types";

interface AiChatViewProps {
  aiStatus: AIProviderStatus | null;
  activeProject: ProjectDetail | null;
  onRefreshDiagnostics?: () => Promise<void>;
  onPromptExecuted?: () => Promise<void>;
}

const CHAT_ACTIONS: Array<{
  id: ChatActionType;
  label: string;
  defaultPrompt: string;
}> = [
  {
    id: "explain",
    label: "Explain this",
    defaultPrompt: "Explain the core technical concepts and subsystem architecture involved here.",
  },
  {
    id: "simplify",
    label: "Simplify this",
    defaultPrompt: "Simplify the previous technical explanation into clear, intuitive language.",
  },
  {
    id: "project_plan",
    label: "Generate project plan",
    defaultPrompt: "Generate a step-by-step engineering project plan with milestones and verification gates.",
  },
  {
    id: "technical_risks",
    label: "Identify technical risks",
    defaultPrompt: "Identify the highest technical, thermal, electrical, RF, and manufacturing risks.",
  },
  {
    id: "suggest_components",
    label: "Suggest components",
    defaultPrompt: "Suggest preliminary component categories and candidate parts with engineering trade-offs.",
  },
  {
    id: "compare_alternatives",
    label: "Compare alternatives",
    defaultPrompt: "Compare the main architectural and component alternatives in a trade-off table.",
  },
  {
    id: "review_design",
    label: "Review my design",
    defaultPrompt: "Perform a senior engineering review of our current design decisions and architecture.",
  },
  {
    id: "missing_requirements",
    label: "Find missing requirements",
    defaultPrompt: "Identify unstated or missing functional, power, mechanical, and compliance requirements.",
  },
  {
    id: "summarize_project",
    label: "Summarize project",
    defaultPrompt: "Summarize the project's objectives, saved decisions, selected components, and next steps.",
  },
];

export const AiChatView: React.FC<AiChatViewProps> = ({
  aiStatus,
  activeProject,
  onRefreshDiagnostics,
  onPromptExecuted,
}) => {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [showProviderSetup, setShowProviderSetup] = useState(false);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [loadingConvs, setLoadingConvs] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);

  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameText, setRenameText] = useState("");
  const [expertiseLevel, setExpertiseLevel] = useState<ExpertiseLevel>("intermediate");

  const [prompt, setPrompt] = useState("");
  const [attachments, setAttachments] = useState<ImageAttachmentInput[]>([]);
  const [agentMode, setAgentMode] = useState(true);
  const [streaming, setStreaming] = useState(false);
  const [streamingContent, setStreamingContent] = useState("");
  const [liveStatus, setLiveStatus] = useState("");
  const [livePlan, setLivePlan] = useState<AgentPlanStep[]>([]);
  const [liveToolEvents, setLiveToolEvents] = useState<AgentToolEvent[]>([]);
  const [busyAction, setBusyAction] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const [memoryDrawerOpen, setMemoryDrawerOpen] = useState(false);
  const [memoryPrefill, setMemoryPrefill] = useState("");
  const [memorySourceMsgId, setMemorySourceMsgId] = useState<string | undefined>(undefined);
  const [memoryCount, setMemoryCount] = useState<number>(0);

  const [voiceReplyEnabled, setVoiceReplyEnabled] = useState(true);
  const [voiceCallActive, setVoiceCallActive] = useState(false);
  const [voiceBlocked, setVoiceBlocked] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [liveTranscript, setLiveTranscript] = useState("");
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const [voiceLang, setVoiceLang] = useState<VoiceInputLang>(() => {
    const saved = localStorage.getItem("barbarik_voice_lang");
    return saved === "en-IN" || saved === "hi-IN" || saved === "en-US" ? saved : "hi-IN";
  });
  const [femaleVoices, setFemaleVoices] = useState<FemaleVoiceOption[]>([]);
  const [selectedVoiceURI, setSelectedVoiceURI] = useState<string>(
    () => localStorage.getItem("barbarik_female_voice_uri") || ""
  );
  const [speechRate, setSpeechRate] = useState<number>(() => {
    const raw = Number(localStorage.getItem("barbarik_voice_rate") || "1.18");
    return Number.isFinite(raw) && raw >= 0.85 && raw <= 1.6 ? raw : 1.18;
  });
  const [roomAwareMode, setRoomAwareMode] = useState<boolean>(
    () => localStorage.getItem("barbarik_room_aware") !== "false"
  );
  const [bossVoiceProfile, setBossVoiceProfile] = useState<BossVoiceProfile | null>(() =>
    getSavedBossVoiceProfile()
  );
  const [enrollingVoice, setEnrollingVoice] = useState(false);
  const [enrollProgress, setEnrollProgress] = useState(0);
  const [ambientNotice, setAmbientNotice] = useState<string | null>(null);
  const [ambientLogs, setAmbientLogs] = useState<Array<{ time: string; speaker: string; text: string }>>([]);
  const [pcAgentInfo, setPcAgentInfo] = useState<PcAgentResult | null>(null);
  const [pcResultsByMsgId, setPcResultsByMsgId] = useState<Record<string, PcAgentResult[]>>({});
  const [showPcSetup, setShowPcSetup] = useState(false);
  const [companionProfile, setCompanionProfile] = useState<CompanionProfileState | null>(null);
  const [showGrowthDrawer, setShowGrowthDrawer] = useState(false);
  const [newPersonName, setNewPersonName] = useState("");
  const [newPersonRole, setNewPersonRole] = useState("father");
  const [newPersonAddress, setNewPersonAddress] = useState("");

  const abortRef = useRef<AbortController | null>(null);
  const activeConvIdRef = useRef<string | null>(null);
  const contextSeqRef = useRef<number>(0);
  const streamingContentRef = useRef<string>("");
  const endOfMessagesRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const speechRecRef = useRef<SpeechRecognizerHandle | null>(null);
  const bargeInRecRef = useRef<SpeechRecognizerHandle | null>(null);
  const voiceMatcherRef = useRef<LiveVoiceMatcherHandle | null>(null);
  const isSendingRef = useRef(false);
  const isSpeakingRef = useRef(false);
  const isListeningRef = useRef(false);
  const lastMicErrorAtRef = useRef(0);
  const voiceReplyRef = useRef(voiceReplyEnabled);
  const voiceCallRef = useRef(voiceCallActive);
  const voiceLangRef = useRef(voiceLang);
  const selectedVoiceURIRef = useRef(selectedVoiceURI);
  const speechRateRef = useRef(speechRate);
  const roomAwareRef = useRef(roomAwareMode);
  const bossVoiceProfileRef = useRef<BossVoiceProfile | null>(bossVoiceProfile);
  const ambientLogsRef = useRef<Array<{ time: string; speaker: string; text: string }>>([]);
  const sendStreamedPromptRef = useRef<
    ((contentText: string, actionType?: ChatActionType, targetText?: string) => Promise<void>) | null
  >(null);
  const beginListeningRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    activeConvIdRef.current = activeConvId;
  }, [activeConvId]);

  useEffect(() => {
    voiceReplyRef.current = voiceReplyEnabled;
  }, [voiceReplyEnabled]);

  useEffect(() => {
    voiceCallRef.current = voiceCallActive;
  }, [voiceCallActive]);

  useEffect(() => {
    isSpeakingRef.current = isSpeaking;
  }, [isSpeaking]);

  useEffect(() => {
    isListeningRef.current = isListening;
  }, [isListening]);

  useEffect(() => {
    voiceLangRef.current = voiceLang;
  }, [voiceLang]);

  useEffect(() => {
    selectedVoiceURIRef.current = selectedVoiceURI;
  }, [selectedVoiceURI]);

  useEffect(() => {
    speechRateRef.current = speechRate;
  }, [speechRate]);

  useEffect(() => {
    roomAwareRef.current = roomAwareMode;
  }, [roomAwareMode]);

  useEffect(() => {
    bossVoiceProfileRef.current = bossVoiceProfile;
  }, [bossVoiceProfile]);

  const refreshCompanion = useCallback(async () => {
    try {
      const prof = await api.getCompanionProfile();
      setCompanionProfile(prof);
    } catch {
      // non-fatal
    }
  }, []);

  useEffect(() => {
    void checkLocalPcAgent().then((res) => setPcAgentInfo(res));
    void refreshCompanion();
  }, [refreshCompanion]);

  useEffect(() => {
    const refreshVoices = () => {
      const list = getFemaleVoices(voiceLang === "hi-IN");
      setFemaleVoices(list);
      if (list.length > 0 && !list.some((v) => v.voiceURI === selectedVoiceURIRef.current)) {
        setSelectedVoiceURI(list[0].voiceURI);
      }
    };
    refreshVoices();
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.addEventListener("voiceschanged", refreshVoices);
      return () => {
        window.speechSynthesis.removeEventListener("voiceschanged", refreshVoices);
        stopSpeaking();
        speechRecRef.current?.abort();
      };
    }
    return () => {
      speechRecRef.current?.abort();
    };
  }, [voiceLang]);

  const haltActiveStreamsAndSpeech = useCallback((stopMic = false) => {
    abortRef.current?.abort();
    abortRef.current = null;
    isSendingRef.current = false;
    streamingContentRef.current = "";
    setStreaming(false);
    setStreamingContent("");
    setLiveStatus("");
    setLivePlan([]);
    setLiveToolEvents([]);

    stopSpeaking();
    isSpeakingRef.current = false;
    setIsSpeaking(false);
    setSpeakingMsgId(null);

    if (stopMic) {
      if (speechRecRef.current) {
        speechRecRef.current.abort();
        speechRecRef.current = null;
      }
      if (bargeInRecRef.current) {
        bargeInRecRef.current.abort();
        bargeInRecRef.current = null;
      }
      if (voiceMatcherRef.current) {
        voiceMatcherRef.current.stop();
        voiceMatcherRef.current = null;
      }
      isListeningRef.current = false;
      setIsListening(false);
      setLiveTranscript("");
    }
  }, []);

  const selectConversation = useCallback(
    (convId: string | null) => {
      if (convId === activeConvIdRef.current) return;
      contextSeqRef.current += 1;
      haltActiveStreamsAndSpeech(true);
      activeConvIdRef.current = convId;
      setActiveConvId(convId);
      if (!convId) setMessages([]);
    },
    [haltActiveStreamsAndSpeech]
  );

  const loadConversations = useCallback(
    async (preferredConvId?: string | null) => {
      const seq = contextSeqRef.current;
      setLoadingConvs(true);
      try {
        const res = await api.listConversations({
          project_id: activeProject?.id,
          search: searchQuery.trim() || undefined,
        });
        if (seq !== contextSeqRef.current) return;
        setConversations(res.items);
        const targetId = preferredConvId !== undefined ? preferredConvId : activeConvIdRef.current;
        if (res.items.length > 0) {
          const stillExists = res.items.some((c) => c.id === targetId);
          if (!stillExists) {
            activeConvIdRef.current = res.items[0].id;
            setActiveConvId(res.items[0].id);
          }
        } else {
          activeConvIdRef.current = null;
          setActiveConvId(null);
          setMessages([]);
        }
      } catch (err) {
        if (seq === contextSeqRef.current) {
          setErrorBanner(err instanceof ApiError ? err.message : "Failed to load conversations.");
        }
      } finally {
        if (seq === contextSeqRef.current) {
          setLoadingConvs(false);
        }
      }
    },
    [activeProject?.id, searchQuery]
  );

  const loadConversationMessages = useCallback(async (convId: string) => {
    const seq = contextSeqRef.current;
    setLoadingMessages(true);
    try {
      const detail = await api.getConversation(convId);
      if (seq !== contextSeqRef.current || convId !== activeConvIdRef.current) return;
      setMessages(detail.messages);
      setExpertiseLevel(detail.expertise_level);
    } catch (err) {
      if (seq === contextSeqRef.current) {
        setErrorBanner(err instanceof ApiError ? err.message : "Failed to load conversation.");
      }
    } finally {
      if (seq === contextSeqRef.current) {
        setLoadingMessages(false);
      }
    }
  }, []);

  const refreshMemoryCount = useCallback(async () => {
    if (!activeProject) {
      setMemoryCount(0);
      return;
    }
    try {
      const res = await api.listProjectMemories(activeProject.id);
      setMemoryCount(res.total);
    } catch {
      // non-fatal
    }
  }, [activeProject]);

  useEffect(() => {
    contextSeqRef.current += 1;
    haltActiveStreamsAndSpeech(true);
    activeConvIdRef.current = null;
    setActiveConvId(null);
    setMessages([]);
    loadConversations(null);
    refreshMemoryCount();
  }, [activeProject?.id]);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadConversations();
    }, 250);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  useEffect(() => {
    if (activeConvId) {
      loadConversationMessages(activeConvId);
    }
  }, [activeConvId, loadConversationMessages]);

  useEffect(() => {
    endOfMessagesRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingContent]);

  const ensureConversation = async (): Promise<string> => {
    if (activeConvIdRef.current) return activeConvIdRef.current;
    const created = await api.createConversation({
      title: activeProject ? `${activeProject.name} — Session` : "Personal & Engineering Session",
      project_id: activeProject?.id || null,
      expertise_level: expertiseLevel,
    });
    activeConvIdRef.current = created.id;
    setConversations((prev) => [created, ...prev]);
    setActiveConvId(created.id);
    setMessages([]);
    return created.id;
  };

  const handleNewConversation = async () => {
    setErrorBanner(null);
    contextSeqRef.current += 1;
    haltActiveStreamsAndSpeech(true);
    const created = await api.createConversation({
      title: activeProject ? `${activeProject.name} — Session` : "New Chat Session",
      project_id: activeProject?.id || null,
      expertise_level: expertiseLevel,
    });
    activeConvIdRef.current = created.id;
    setConversations((prev) => [created, ...prev]);
    setActiveConvId(created.id);
    setMessages([]);
  };

  const handleRenameSubmit = async (convId: string) => {
    if (!renameText.trim()) {
      setRenamingId(null);
      return;
    }
    try {
      const updated = await api.updateConversation(convId, { title: renameText.trim() });
      setConversations((prev) => prev.map((c) => (c.id === convId ? updated : c)));
    } finally {
      setRenamingId(null);
    }
  };

  const handleDeleteConversation = async (convId: string) => {
    await api.deleteConversation(convId);
    setConversations((prev) => prev.filter((c) => c.id !== convId));
    if (activeConvIdRef.current === convId) {
      selectConversation(null);
    }
  };

  const handleClearChat = async () => {
    if (!activeConvId) return;
    const cleared = await api.clearConversationMessages(activeConvId);
    setMessages(cleared.messages);
    await loadConversations();
  };

  const handleExpertiseChange = async (level: ExpertiseLevel) => {
    setExpertiseLevel(level);
    if (activeConvId) {
      const updated = await api.updateConversation(activeConvId, { expertise_level: level });
      setConversations((prev) => prev.map((c) => (c.id === activeConvId ? updated : c)));
    }
  };

  const beginListening = useCallback(() => {
    if (isListeningRef.current || isSendingRef.current || isSpeakingRef.current) return;
    if (bargeInRecRef.current) {
      bargeInRecRef.current.abort();
      bargeInRecRef.current = null;
    }
    stopSpeaking();
    isSpeakingRef.current = false;
    setIsSpeaking(false);
    setSpeakingMsgId(null);
    setErrorBanner(null);
    setLiveTranscript("");

    if (voiceMatcherRef.current) {
      voiceMatcherRef.current.stop();
      voiceMatcherRef.current = null;
    }
    if (bossVoiceProfileRef.current && roomAwareRef.current) {
      void startLiveVoiceMatcher(bossVoiceProfileRef.current).then((matcher) => {
        if (isListeningRef.current) {
          voiceMatcherRef.current = matcher;
        } else {
          matcher?.stop();
        }
      });
    }

    const handle = startVoiceListening({
      lang: voiceLangRef.current,
      silenceMs: 750,
      onInterim: (interimText) => {
        setLiveTranscript(interimText);
      },
      onFinal: (finalText, confidence = 0) => {
        setLiveTranscript("");
        isListeningRef.current = false;
        setIsListening(false);
        const matcher = voiceMatcherRef.current;
        voiceMatcherRef.current = null;
        const snapshot = matcher?.getSnapshot() ?? null;
        matcher?.stop();

        const trimmedSpeech = finalText.trim();
        if (!trimmedSpeech) return;

        const decision = classifyAmbientSpeech({
          transcript: trimmedSpeech,
          confidence,
          voiceSnapshot: snapshot,
          hasVoiceProfile: Boolean(bossVoiceProfileRef.current),
          roomAwareMode: roomAwareRef.current,
          isContinuousCall: voiceCallRef.current,
        });

        if (decision.action === "ignore_noise") {
          return;
        }

        if (decision.action === "ambient_observe") {
          const timeStr = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
          const nextEntry = { time: timeStr, speaker: decision.speakerLabel, text: trimmedSpeech };
          const updated = [...ambientLogsRef.current, nextEntry].slice(-8);
          ambientLogsRef.current = updated;
          setAmbientLogs(updated);
          setAmbientNotice(`TV / Room Guard (${decision.reason})`);
          return;
        }

        setAmbientNotice(null);
        const ambientSnapshot =
          ambientLogsRef.current.length > 0
            ? "[AMBIENT_ROOM_CONTEXT — recent overheard environment speech before Boss spoke]:\n" +
              ambientLogsRef.current
                .map((e) => `- (${e.time}) ${e.speaker}: "${e.text}"`)
                .join("\n")
            : undefined;
        if (ambientSnapshot) {
          ambientLogsRef.current = [];
          setAmbientLogs([]);
        }
        sendStreamedPromptRef.current?.(trimmedSpeech, "chat", ambientSnapshot);
      },
      onNoSpeech: () => {
        isListeningRef.current = false;
        setIsListening(false);
        setLiveTranscript("");
        voiceMatcherRef.current?.stop();
        voiceMatcherRef.current = null;
        if (!voiceCallRef.current) {
          setErrorBanner("Koi awaj sunai nahi di — mic ke paas bolkar dubara try karo.");
        }
      },
      onError: (msg, fatal) => {
        lastMicErrorAtRef.current = Date.now();
        setErrorBanner(msg);
        isListeningRef.current = false;
        setIsListening(false);
        setLiveTranscript("");
        voiceMatcherRef.current?.stop();
        voiceMatcherRef.current = null;
        if (fatal) {
          setVoiceBlocked(true);
          setVoiceCallActive(false);
          voiceCallRef.current = false;
        }
      },
      onEnd: () => {
        isListeningRef.current = false;
        setIsListening(false);
        setLiveTranscript("");
        speechRecRef.current = null;
        voiceMatcherRef.current?.stop();
        voiceMatcherRef.current = null;
      },
    });
    if (handle) {
      speechRecRef.current = handle;
      isListeningRef.current = true;
      setIsListening(true);
    }
  }, []);

  beginListeningRef.current = beginListening;

  // Real-time Barge-In Listener: starts gently 1.1s after TTS begins (no getUserMedia churn)
  // and interrupts ONLY on explicit stop commands ("Barbarik ruko", "Stop speaking", "Bas karo", "Chup raho")
  useEffect(() => {
    if (!isSpeaking || !voiceCallActive || streaming || isListening || voiceBlocked) {
      if (bargeInRecRef.current) {
        bargeInRecRef.current.abort();
        bargeInRecRef.current = null;
      }
      return;
    }

    let cancelled = false;
    let activeHandle: SpeechRecognizerHandle | null = null;
    const armTimer = setTimeout(() => {
      if (cancelled || !isSpeakingRef.current || !voiceCallRef.current) return;
      activeHandle = startVoiceListening({
        lang: voiceLangRef.current,
        bargeInMode: true,
        onBargeIn: (heardText) => {
          if (!isSpeakingRef.current) return;
          const allowInterrupt = shouldTriggerBargeIn({
            transcript: heardText,
            hasVoiceProfile: Boolean(bossVoiceProfileRef.current),
            roomAwareMode: roomAwareRef.current,
          });
          if (!allowInterrupt) {
            return;
          }

          const pureStop = isPureStopCommand(heardText);
          stopSpeaking();
          isSpeakingRef.current = false;
          setIsSpeaking(false);
          setSpeakingMsgId(null);
          bargeInRecRef.current?.abort();
          bargeInRecRef.current = null;

          if (pureStop) {
            setAmbientNotice("Ruk gayi Boss — aage boliye kya karna hai.");
          }

          setTimeout(() => {
            if (voiceCallRef.current && !isListeningRef.current && !isSendingRef.current) {
              beginListeningRef.current?.();
            }
          }, pureStop ? 350 : 180);
        },
        onFinal: () => {
          // bargeInMode handles verified interruption in onBargeIn
        },
        onEnd: () => {
          bargeInRecRef.current = null;
        },
      });
      if (activeHandle && !cancelled) {
        bargeInRecRef.current = activeHandle;
      } else {
        activeHandle?.abort();
      }
    }, 1100);

    return () => {
      cancelled = true;
      clearTimeout(armTimer);
      activeHandle?.abort();
      bargeInRecRef.current?.abort();
      bargeInRecRef.current = null;
    };
  }, [isSpeaking, voiceCallActive, streaming, isListening, voiceBlocked]);

  // Continuous Hands-Free Talk loop: auto-listen with steady cooldown & error backoff
  useEffect(() => {
    if (!voiceCallActive || streaming || busyAction || isSpeaking || isListening || voiceBlocked) {
      return;
    }
    const elapsedSinceErr = Date.now() - lastMicErrorAtRef.current;
    const delayMs = elapsedSinceErr < 3000 ? 2500 : 850;
    const timer = setTimeout(() => {
      if (
        voiceCallRef.current &&
        !isSendingRef.current &&
        !isSpeakingRef.current &&
        !isListeningRef.current
      ) {
        beginListeningRef.current?.();
      }
    }, delayMs);
    return () => clearTimeout(timer);
  }, [voiceCallActive, streaming, busyAction, isSpeaking, isListening, voiceBlocked]);

  const handleToggleMic = () => {
    primeSpeechSynthesis();
    setVoiceBlocked(false);
    setAmbientNotice(null);
    if (isSpeaking) {
      stopSpeaking();
      isSpeakingRef.current = false;
      setIsSpeaking(false);
      setSpeakingMsgId(null);
    }
    if (isListening) {
      speechRecRef.current?.stop();
      isListeningRef.current = false;
      setIsListening(false);
      return;
    }
    setVoiceReplyEnabled(true);
    voiceReplyRef.current = true;
    beginListening();
  };

  const handleToggleVoiceCall = () => {
    primeSpeechSynthesis();
    setVoiceBlocked(false);
    if (voiceCallActive) {
      setVoiceCallActive(false);
      voiceCallRef.current = false;
      speechRecRef.current?.abort();
      bargeInRecRef.current?.abort();
      voiceMatcherRef.current?.stop();
      voiceMatcherRef.current = null;
      isListeningRef.current = false;
      setIsListening(false);
      setLiveTranscript("");
      setAmbientNotice(null);
      stopSpeaking();
      isSpeakingRef.current = false;
      setIsSpeaking(false);
      setSpeakingMsgId(null);
      return;
    }
    setVoiceCallActive(true);
    voiceCallRef.current = true;
    setVoiceReplyEnabled(true);
    voiceReplyRef.current = true;
    if (roomAwareRef.current && !bossVoiceProfileRef.current) {
      setAmbientNotice(
        "Continuous Talk ON — bolna shuru karein. (TV/background filter strong karne ke liye 'Train Voice ID' ON kar sakte hain)"
      );
    }
  };

  const handleEnrollBossVoice = async () => {
    if (enrollingVoice) return;
    if (bossVoiceProfile) {
      clearBossVoiceProfile();
      setBossVoiceProfile(null);
      setAmbientNotice("Boss Voice ID cleared — click Train Voice ID to re-enroll.");
      return;
    }
    setErrorBanner(null);
    setEnrollingVoice(true);
    setEnrollProgress(0);
    try {
      const profile = await enrollBossVoice((pct) => setEnrollProgress(pct));
      setBossVoiceProfile(profile);
      setAmbientNotice(`Boss Voice ID trained (${profile.samplesCount} frames, ~${profile.centroidHz}Hz).`);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Voice enrollment failed.");
    } finally {
      setEnrollingVoice(false);
      setEnrollProgress(0);
    }
  };

  const handleSpeakMessage = (msgId: string, text: string) => {
    primeSpeechSynthesis();
    if (isSpeaking && speakingMsgId === msgId) {
      stopSpeaking();
      isSpeakingRef.current = false;
      setIsSpeaking(false);
      setSpeakingMsgId(null);
      return;
    }
    isSpeakingRef.current = true;
    setIsSpeaking(true);
    setSpeakingMsgId(msgId);
    speakAsFemale(text, {
      preferredVoiceURI: selectedVoiceURIRef.current,
      rate: speechRateRef.current,
      onStart: () => {
        isSpeakingRef.current = true;
        setIsSpeaking(true);
      },
      onEnd: () => {
        isSpeakingRef.current = false;
        setIsSpeaking(false);
        setSpeakingMsgId(null);
      },
      onError: () => {
        isSpeakingRef.current = false;
        setIsSpeaking(false);
        setSpeakingMsgId(null);
      },
    });
  };

  const sendStreamedPrompt = async (
    contentText: string,
    actionType: ChatActionType = "chat",
    targetText?: string
  ) => {
    const trimmed = contentText.trim();
    const pendingAttachments = attachments;
    if ((!trimmed && pendingAttachments.length === 0) || isSendingRef.current || busyAction) return;
    const effectiveContent = trimmed || "Analyze the attached file(s) and summarize key insights.";
    setAttachments([]);

    // Pause active mic while AI runs so typed or spoken instructions never collide
    if (speechRecRef.current) {
      speechRecRef.current.abort();
      speechRecRef.current = null;
      isListeningRef.current = false;
      setIsListening(false);
      setLiveTranscript("");
    }
    stopSpeaking();
    isSpeakingRef.current = false;
    setIsSpeaking(false);
    setSpeakingMsgId(null);
    setErrorBanner(null);
    isSendingRef.current = true;
    setStreaming(true);
    setStreamingContent("");
    setLiveStatus(agentMode ? "Starting autonomous agent..." : "Connecting to BARBARIK AI Brain...");
    setLivePlan([]);
    setLiveToolEvents([]);
    streamingContentRef.current = "";
    const controller = new AbortController();
    abortRef.current = controller;
    const streamSeq = contextSeqRef.current;
    let resolvedConvId = activeConvIdRef.current;

    try {
      const convId = await ensureConversation();
      if (streamSeq !== contextSeqRef.current) return;
      resolvedConvId = convId;
      await api.streamConversationMessage(
        convId,
        {
          content: effectiveContent,
          action_type: actionType,
          target_text: targetText,
          agent_mode: agentMode,
          attachments: pendingAttachments,
        },
        {
          signal: controller.signal,
          onUserMessage: (userMsg) => {
            if (streamSeq !== contextSeqRef.current) return;
            setMessages((prev) => [...prev, userMsg]);
          },
          onStatus: (msg) => {
            if (streamSeq !== contextSeqRef.current) return;
            setLiveStatus(msg);
          },
          onPlan: (steps) => {
            if (streamSeq !== contextSeqRef.current) return;
            setLivePlan(steps);
          },
          onToolCall: (call) => {
            if (streamSeq !== contextSeqRef.current) return;
            setLiveToolEvents((prev) => [...prev, { ...call, summary: "Running..." }]);
          },
          onToolResult: (result) => {
            if (streamSeq !== contextSeqRef.current) return;
            setLiveToolEvents((prev) => {
              const idx = prev.findIndex((item) => item.id === result.id);
              if (idx === -1) return [...prev, result];
              const copy = [...prev];
              copy[idx] = result;
              return copy;
            });
          },
          onToken: (delta) => {
            if (streamSeq !== contextSeqRef.current) return;
            streamingContentRef.current += delta;
            setStreamingContent((prev) => prev + delta);
          },
          onDone: async (assistantMsg) => {
            if (streamSeq !== contextSeqRef.current || convId !== activeConvIdRef.current) return;
            streamingContentRef.current = "";
            setStreamingContent("");
            setLiveStatus("");
            setLivePlan([]);
            setLiveToolEvents([]);
            setMessages((prev) => [...prev, assistantMsg]);

            // Execute any queued laptop_control bridge commands on Boss's Windows Local PC Agent
            const bridgeEvents = (assistantMsg.analysis_json?.agent_trace?.tool_events || []).filter(
              (ev) => ev.bridge_command?.action
            );
            let speakText = assistantMsg.content;
            if (bridgeEvents.length > 0) {
              const collectedPcResults: PcAgentResult[] = [];
              for (const ev of bridgeEvents) {
                try {
                  const pcRes = await executeOnLocalPcAgent(
                    ev.bridge_command!.action,
                    ev.bridge_command!.params || {}
                  );
                  collectedPcResults.push(pcRes);
                  if (pcRes.action === "system_info" && pcRes.ram_total_gb) {
                    speakText = `Boss, aapke laptop me CPU ${pcRes.cpu_load_percent ?? 0}% aur RAM ${pcRes.ram_used_gb} of ${pcRes.ram_total_gb} GB use ho rahi hai${pcRes.battery_percent != null ? `, aur battery ${pcRes.battery_percent}% hai` : ""}.`;
                  }
                } catch (err) {
                  collectedPcResults.push({
                    ok: false,
                    action: ev.bridge_command!.action,
                    error:
                      err instanceof Error
                        ? `${err.message} — Laptop se live control ke liye 'scripts/Start_BARBARIK_PC_Agent.bat' run karein.`
                        : "BARBARIK Local PC Agent (127.0.0.1:8765) offline hai.",
                  });
                }
              }
              setPcResultsByMsgId((prev) => ({ ...prev, [assistantMsg.id]: collectedPcResults }));
              void checkLocalPcAgent().then((info) => setPcAgentInfo(info));
            }

            if (voiceReplyRef.current || voiceCallRef.current) {
              isSpeakingRef.current = true;
              setIsSpeaking(true);
              setSpeakingMsgId(assistantMsg.id);
              speakAsFemale(speakText, {
                preferredVoiceURI: selectedVoiceURIRef.current,
                rate: speechRateRef.current,
                onStart: () => {
                  if (streamSeq !== contextSeqRef.current) return;
                  isSpeakingRef.current = true;
                  setIsSpeaking(true);
                },
                onEnd: () => {
                  isSpeakingRef.current = false;
                  setIsSpeaking(false);
                  setSpeakingMsgId(null);
                },
                onError: () => {
                  isSpeakingRef.current = false;
                  setIsSpeaking(false);
                  setSpeakingMsgId(null);
                },
              });
            }
            await loadConversations(convId);
            await refreshCompanion();
            if (onPromptExecuted) await onPromptExecuted();
          },
          onError: (err) => {
            if (streamSeq !== contextSeqRef.current) return;
            setErrorBanner(
              `${err.message}${err.details?.hint ? ` (${String(err.details.hint)})` : ""}`
            );
          },
        }
      );
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        const partial = streamingContentRef.current.trim();
        streamingContentRef.current = "";
        setStreamingContent("");
        if (partial && resolvedConvId) {
          // Reload persisted stopped message from backend if saved, else show partial output
          try {
            const detail = await api.getConversation(resolvedConvId);
            const lastMsg = detail.messages[detail.messages.length - 1];
            if (lastMsg && lastMsg.role === "assistant") {
              setMessages(detail.messages);
            } else {
              setMessages((prev) => [
                ...prev,
                {
                  id: `stopped-${Date.now()}`,
                  conversation_id: resolvedConvId as string,
                  role: "assistant",
                  content: partial,
                  action_type: actionType,
                  provider: null,
                  model: null,
                  status: "stopped",
                  usage_json: {},
                  analysis_json: {},
                  created_at: new Date().toISOString(),
                },
              ]);
            }
          } catch {
            // non-fatal
          }
        }
      } else if (err instanceof ApiError) {
        setErrorBanner(
          `${err.message}${err.details?.hint ? ` (${String(err.details.hint)})` : ""}`
        );
      } else {
        setErrorBanner("Streaming failed to reach AI provider.");
      }
    } finally {
      abortRef.current = null;
      streamingContentRef.current = "";
      isSendingRef.current = false;
      setStreaming(false);
      setStreamingContent("");
      setLiveStatus("");
      setLivePlan([]);
      setLiveToolEvents([]);
    }
  };

  sendStreamedPromptRef.current = sendStreamedPrompt;

  const handleStopGeneration = () => {
    abortRef.current?.abort();
  };

  const handleRegenerate = async () => {
    if (!activeConvId || streaming || busyAction) return;
    setBusyAction(true);
    setErrorBanner(null);
    try {
      const res = await api.regenerateLastResponse(activeConvId);
      setMessages((prev) => {
        const withoutLastAssistant =
          prev.length > 0 && prev[prev.length - 1].role === "assistant"
            ? prev.slice(0, -1)
            : prev;
        return [...withoutLastAssistant, res.assistant_message];
      });
      await loadConversations();
    } catch (err) {
      setErrorBanner(err instanceof ApiError ? err.message : "Failed to regenerate response.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleRun12StageAnalysis = async () => {
    const idea = prompt.trim() || activeProject?.description || activeProject?.name || "";
    if (idea.length < 3 || streaming || busyAction) {
      setErrorBanner("Enter a gadget idea or open a project brief before running 12-stage analysis.");
      return;
    }
    setBusyAction(true);
    setErrorBanner(null);
    setPrompt("");
    try {
      const convId = await ensureConversation();
      const res = await api.runStructuredAnalysis(convId, idea);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      await loadConversations();
      if (onPromptExecuted) await onPromptExecuted();
    } catch (err) {
      setErrorBanner(
        err instanceof ApiError
          ? `${err.message}${err.details?.hint ? ` (${String(err.details.hint)})` : ""}`
          : "12-stage engineering analysis failed."
      );
    } finally {
      setBusyAction(false);
    }
  };

  const handleChatAction = (action: { id: ChatActionType; defaultPrompt: string }) => {
    const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant");
    const customInput = prompt.trim();
    const contentToRun = customInput || action.defaultPrompt;
    setPrompt("");
    const targetExcerpt =
      (action.id === "explain" || action.id === "simplify") && lastAssistant
        ? lastAssistant.content.slice(0, 2000)
        : undefined;

    sendStreamedPrompt(contentToRun, action.id, targetExcerpt);
  };

  const handleSaveDecisionAction = () => {
    const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant");
    const draft = prompt.trim() || lastAssistant?.content.slice(0, 1200) || "";
    setMemoryPrefill(draft);
    setMemorySourceMsgId(lastAssistant?.id);
    setMemoryDrawerOpen(true);
  };

  const handleCopyMessage = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1600);
  };

  const lastAssistantIdx = (() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === "assistant") return i;
    }
    return -1;
  })();

  return (
    <div className="mx-auto flex h-full max-w-6xl gap-4">
      {/* Left Conversations Column */}
      <div className="panel-surface hidden w-64 shrink-0 flex-col rounded-2xl p-3 md:flex">
        <button
          type="button"
          onClick={handleNewConversation}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-gold-500 to-gold-400 px-3 py-2 text-xs font-semibold text-obsidian-950 shadow-gold hover:brightness-110"
        >
          <MessageSquarePlus className="h-4 w-4" />
          New Conversation
        </button>

        <div className="relative mt-3">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadConversations()}
            placeholder="Search chats..."
            className="w-full rounded-lg border border-slate-800 bg-obsidian-950 py-1.5 pl-8 pr-2.5 text-xs text-slate-100 placeholder-slate-500 focus:border-electric-500 focus:outline-none"
          />
        </div>

        <div className="mt-3 flex-1 space-y-1.5 overflow-y-auto pr-0.5">
          {loadingConvs ? (
            <p className="p-2 text-xs text-slate-500">Loading threads...</p>
          ) : conversations.length === 0 ? (
            <p className="p-2 text-xs text-slate-500">
              No conversations yet. Start a new engineering session.
            </p>
          ) : (
            conversations.map((conv) => {
              const active = conv.id === activeConvId;
              return (
                <div
                  key={conv.id}
                  className={`group rounded-xl border p-2.5 text-xs transition ${
                    active
                      ? "border-electric-500/40 bg-electric-500/10"
                      : "border-transparent bg-obsidian-950/60 hover:border-slate-800"
                  }`}
                >
                  {renamingId === conv.id ? (
                    <input
                      type="text"
                      autoFocus
                      value={renameText}
                      onChange={(e) => setRenameText(e.target.value)}
                      onBlur={() => handleRenameSubmit(conv.id)}
                      onKeyDown={(e) => e.key === "Enter" && handleRenameSubmit(conv.id)}
                      className="w-full rounded border border-electric-500 bg-obsidian-900 px-2 py-1 text-xs text-white focus:outline-none"
                    />
                  ) : (
                    <div className="flex items-start justify-between gap-1">
                      <button
                        type="button"
                        onClick={() => selectConversation(conv.id)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <p className="truncate font-medium text-slate-100">{conv.title}</p>
                        <p className="mt-0.5 font-mono text-[10px] text-slate-500">
                          {conv.message_count} msgs · {conv.expertise_level}
                        </p>
                      </button>
                      <div className="flex shrink-0 items-center gap-0.5 opacity-0 group-hover:opacity-100 transition">
                        <button
                          type="button"
                          onClick={() => {
                            setRenamingId(conv.id);
                            setRenameText(conv.title);
                          }}
                          title="Rename conversation"
                          className="rounded p-1 text-slate-400 hover:text-white"
                        >
                          <Edit3 className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteConversation(conv.id)}
                          title="Delete conversation"
                          className="rounded p-1 text-slate-400 hover:text-rose-400"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Main AI Brain Workspace */}
      <div className="flex min-w-0 flex-1 flex-col space-y-3">
        {/* Top Bar */}
        <div className="panel-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl p-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-gold-500/30 bg-gold-500/10 text-gold-300">
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-sm font-bold text-white">BARBARIK AI Brain</h1>
                <span className="rounded bg-obsidian-800 px-2 py-0.5 font-mono text-[10px] text-electric-300">
                  {activeProject ? `Project: ${activeProject.name}` : "General Mode"}
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Project-aware reasoning, isolated memory, and 12-stage gadget analysis.
              </p>
            </div>
          </div>

          <div className="flex w-full items-center gap-2 md:hidden">
            <select
              value={activeConvId || ""}
              onChange={(e) => e.target.value && selectConversation(e.target.value)}
              className="flex-1 rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-200"
            >
              {conversations.length === 0 && <option value="">No conversations yet</option>}
              {conversations.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={handleNewConversation}
              className="inline-flex items-center gap-1 rounded-lg bg-gold-500 px-2.5 py-1.5 text-xs font-semibold text-obsidian-950"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
              New
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setAgentMode((prev) => !prev)}
              title="Enable autonomous tools: step-by-step plans, website/software builder, web search, and code runner"
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                agentMode
                  ? "border-electric-500/50 bg-electric-500/15 text-electric-300"
                  : "border-slate-800 bg-obsidian-950 text-slate-400 hover:text-slate-200"
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" />
              Agent Mode {agentMode ? "ON" : "OFF"}
            </button>

            <button
              type="button"
              onClick={handleToggleVoiceCall}
              title="On karne ke baad bina button dabaye lagatar baat kar sakte ho; off karne par ruk jayega"
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-semibold transition ${
                voiceCallActive
                  ? "border-rose-500/60 bg-rose-500/20 text-rose-200 animate-pulse"
                  : "border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20"
              }`}
            >
              {voiceCallActive ? (
                <>
                  <PhoneOff className="h-3.5 w-3.5" />
                  Continuous Talk: ON (Tap to OFF)
                </>
              ) : (
                <>
                  <PhoneCall className="h-3.5 w-3.5" />
                  Continuous Talk: OFF
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => {
                if (voiceReplyEnabled) {
                  stopSpeaking();
                  setIsSpeaking(false);
                  setSpeakingMsgId(null);
                }
                setVoiceReplyEnabled((prev) => !prev);
              }}
              title="Auto-speak AI replies in female voice"
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                voiceReplyEnabled
                  ? "border-pink-500/40 bg-pink-500/15 text-pink-200"
                  : "border-slate-800 bg-obsidian-950 text-slate-400 hover:text-slate-200"
              }`}
            >
              {voiceReplyEnabled ? (
                <Volume2 className="h-3.5 w-3.5" />
              ) : (
                <VolumeX className="h-3.5 w-3.5" />
              )}
              {isSpeaking ? "Speaking..." : voiceReplyEnabled ? "Female Voice ON" : "Voice Muted"}
            </button>

            <select
              value={voiceLang}
              onChange={(e) => {
                const next = e.target.value as VoiceInputLang;
                setVoiceLang(next);
                localStorage.setItem("barbarik_voice_lang", next);
              }}
              title="Speech recognition language"
              className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-xs text-slate-200 focus:border-electric-500 focus:outline-none"
            >
              <option value="hi-IN">Hindi / Hinglish (Best)</option>
              <option value="en-IN">English (India)</option>
              <option value="en-US">English (US)</option>
            </select>

            {femaleVoices.length > 0 && (
              <select
                value={selectedVoiceURI}
                onChange={(e) => {
                  const uri = e.target.value;
                  setSelectedVoiceURI(uri);
                  selectedVoiceURIRef.current = uri;
                  localStorage.setItem("barbarik_female_voice_uri", uri);
                  speakAsFemale("Namaste Boss, main Sonu sir ke saath hoon. Bataiye kya command hai?", {
                    preferredVoiceURI: uri,
                    rate: speechRateRef.current,
                    onStart: () => setIsSpeaking(true),
                    onEnd: () => setIsSpeaking(false),
                    onError: () => setIsSpeaking(false),
                  });
                }}
                title="Select female voice"
                className="max-w-[160px] truncate rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-xs text-slate-200 focus:border-pink-500 focus:outline-none"
              >
                {femaleVoices.map((v) => (
                  <option key={v.voiceURI} value={v.voiceURI}>
                    {v.name} ({v.lang})
                  </option>
                ))}
              </select>
            )}

            <select
              value={String(speechRate)}
              onChange={(e) => {
                const nextRate = Number(e.target.value);
                setSpeechRate(nextRate);
                speechRateRef.current = nextRate;
                localStorage.setItem("barbarik_voice_rate", String(nextRate));
              }}
              title="Voice speaking speed"
              className="rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1.5 text-xs text-slate-200 focus:border-pink-500 focus:outline-none"
            >
              <option value="1">Speed 1.0x</option>
              <option value="1.18">Speed 1.2x (Fast)</option>
              <option value="1.35">Speed 1.35x (Turbo)</option>
            </select>

            <button
              type="button"
              onClick={() => {
                const next = !roomAwareMode;
                setRoomAwareMode(next);
                roomAwareRef.current = next;
                localStorage.setItem("barbarik_room_aware", String(next));
              }}
              title="Hears room conversations for context, but replies ONLY when Boss speaks to her"
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                roomAwareMode
                  ? "border-violet-500/45 bg-violet-500/15 text-violet-200"
                  : "border-slate-800 bg-obsidian-950 text-slate-400 hover:text-slate-200"
              }`}
            >
              <Ear className="h-3.5 w-3.5" />
              {roomAwareMode ? "Room Aware: ON" : "Direct Mode"}
            </button>

            <button
              type="button"
              onClick={handleEnrollBossVoice}
              disabled={enrollingVoice}
              title="Train your 3.5-second Boss Voice ID so she recognizes Sonu's voice over others"
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                bossVoiceProfile
                  ? "border-emerald-500/45 bg-emerald-500/15 text-emerald-200"
                  : enrollingVoice
                    ? "border-amber-500/50 bg-amber-500/20 text-amber-200 animate-pulse"
                    : "border-slate-700 bg-obsidian-950 text-slate-300 hover:border-electric-500/50"
              }`}
            >
              <Mic className="h-3.5 w-3.5" />
              {enrollingVoice
                ? `Speak now (${enrollProgress}%)`
                : bossVoiceProfile
                  ? "Boss Voice ID ✓"
                  : "Train Voice ID"}
            </button>

            <button
              type="button"
              onClick={async () => {
                const info = await checkLocalPcAgent();
                setPcAgentInfo(info);
                if (!info) setShowPcSetup((prev) => !prev);
              }}
              title="Check Windows Local PC Agent connection for live laptop inspection & controls"
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                pcAgentInfo?.online
                  ? "border-cyan-500/45 bg-cyan-500/15 text-cyan-200"
                  : "border-slate-800 bg-obsidian-950 text-slate-400 hover:text-slate-200"
              }`}
            >
              <Laptop className="h-3.5 w-3.5" />
              {pcAgentInfo?.online ? `PC: ${pcAgentInfo.hostname || "Online"}` : "Connect Laptop"}
            </button>

            <select
              value={expertiseLevel}
              onChange={(e) => handleExpertiseChange(e.target.value as ExpertiseLevel)}
              title="Engineering depth"
              className="rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-electric-500 focus:outline-none"
            >
              <option value="beginner">Beginner Depth</option>
              <option value="intermediate">Intermediate Depth</option>
              <option value="advanced">Advanced Depth</option>
            </select>

            <button
              type="button"
              onClick={() => setShowGrowthDrawer((prev) => !prev)}
              title="Developmental growth stage, learned lessons, and family relationship memory"
              className="inline-flex items-center gap-1.5 rounded-lg border border-pink-500/35 bg-pink-500/10 px-2.5 py-1.5 text-xs font-medium text-pink-200 hover:bg-pink-500/20"
            >
              <Sparkles className="h-3.5 w-3.5 text-pink-300" />
              {companionProfile
                ? `Stage ${companionProfile.maturity_stage} · ${companionProfile.experience_points} XP`
                : "Growth & Family"}
            </button>

            <button
              type="button"
              onClick={() => {
                setMemoryPrefill("");
                setMemorySourceMsgId(undefined);
                setMemoryDrawerOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-gold-500/35 bg-gold-500/10 px-2.5 py-1.5 text-xs font-medium text-gold-300 hover:bg-gold-500/20"
            >
              <Brain className="h-3.5 w-3.5" />
              Memory {activeProject ? `(${memoryCount})` : ""}
            </button>

            {activeConvId && (
              <button
                type="button"
                onClick={handleClearChat}
                title="Clear chat messages"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
              >
                <Eraser className="h-3.5 w-3.5" />
                Clear
              </button>
            )}

            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px] ${
                aiStatus?.configured
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-amber-500/30 bg-amber-500/10 text-amber-300"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  aiStatus?.configured ? "bg-emerald-400" : "bg-amber-400"
                }`}
              />
              {aiStatus?.configured
                ? `${aiStatus.active_provider} (${aiStatus.model || "default"})`
                : "Provider Not Configured"}
            </span>
          </div>
        </div>

        {/* Provider Setup Notice if Unconfigured */}
        {showGrowthDrawer && companionProfile && (
          <div className="panel-surface rounded-2xl border-pink-500/35 p-3.5 text-xs text-slate-200">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
              <div>
                <p className="font-semibold text-pink-200">
                  {companionProfile.maturity_label} · {companionProfile.experience_points} XP
                  {companionProfile.next_stage_xp ? ` (Next: ${companionProfile.next_stage_xp} XP)` : " (Max Wisdom)"}
                </p>
                <p className="text-[11px] text-slate-400">
                  Boss: <strong className="text-white">{companionProfile.boss_name}</strong> · Shared chats:{" "}
                  {companionProfile.interactions_count}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowGrowthDrawer(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-2.5 grid gap-3 sm:grid-cols-2">
              <div>
                <p className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-pink-300">
                  Family & Relationships ({companionProfile.relationships.length})
                </p>
                <div className="max-h-28 space-y-1 overflow-y-auto pr-1">
                  {companionProfile.relationships.length === 0 ? (
                    <p className="text-[11px] text-slate-500">
                      Abhi koi family member save nahi hai — introduce karein ya neeche add karein.
                    </p>
                  ) : (
                    companionProfile.relationships.map((r) => (
                      <div
                        key={r.id}
                        className="flex items-center justify-between rounded-lg bg-obsidian-950/70 px-2 py-1 text-[11px]"
                      >
                        <span>
                          <strong className="text-white">{r.person_name}</strong> ({r.relation_role}) →{" "}
                          <span className="text-pink-300">{r.how_to_address}</span>
                        </span>
                        <button
                          type="button"
                          onClick={async () => {
                            await api.deleteCompanionRelationship(r.id);
                            await refreshCompanion();
                          }}
                          className="text-slate-500 hover:text-rose-400"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    ))
                  )}
                </div>

                <div className="mt-2 flex flex-wrap gap-1.5">
                  <input
                    type="text"
                    value={newPersonName}
                    onChange={(e) => setNewPersonName(e.target.value)}
                    placeholder="Name (e.g. Papa / Sunita)"
                    className="w-28 flex-1 rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1 text-[11px] text-white"
                  />
                  <select
                    value={newPersonRole}
                    onChange={(e) => setNewPersonRole(e.target.value)}
                    className="rounded-lg border border-slate-800 bg-obsidian-950 px-1.5 py-1 text-[11px] text-white"
                  >
                    <option value="father">Papa / Father</option>
                    <option value="mother">Mummy / Mother</option>
                    <option value="brother">Brother / Bhai</option>
                    <option value="sister">Sister / Didi</option>
                    <option value="child">Child / Bache</option>
                    <option value="elder">Elder</option>
                    <option value="friend">Friend</option>
                  </select>
                  <input
                    type="text"
                    value={newPersonAddress}
                    onChange={(e) => setNewPersonAddress(e.target.value)}
                    placeholder="Call as (e.g. Papa ji)"
                    className="w-24 rounded-lg border border-slate-800 bg-obsidian-950 px-2 py-1 text-[11px] text-white"
                  />
                  <button
                    type="button"
                    onClick={async () => {
                      if (!newPersonName.trim()) return;
                      await api.addCompanionRelationship({
                        person_name: newPersonName.trim(),
                        relation_role: newPersonRole,
                        how_to_address: newPersonAddress.trim(),
                      });
                      setNewPersonName("");
                      setNewPersonAddress("");
                      await refreshCompanion();
                    }}
                    className="rounded-lg bg-pink-500 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-pink-400"
                  >
                    Save
                  </button>
                </div>
              </div>

              <div>
                <p className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-gold-300">
                  Learned Lessons ({companionProfile.learned_lessons.length})
                </p>
                <div className="max-h-36 space-y-1 overflow-y-auto text-[11px] text-slate-300">
                  {companionProfile.learned_lessons.length === 0 ? (
                    <p className="text-slate-500">
                      Baat karte-karte Sonu Boss jo sikhayenge, wo sab yahan yaad rahega.
                    </p>
                  ) : (
                    companionProfile.learned_lessons.map((ls, i) => (
                      <div key={i} className="rounded-lg bg-obsidian-950/70 px-2 py-1">
                        • {ls}
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {!aiStatus?.configured && (
          <div className="panel-surface rounded-2xl border-amber-500/30 p-3.5 text-xs text-amber-100">
            <div className="flex flex-wrap items-start justify-between gap-2.5">
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                <div>
                  <span className="font-semibold">Live LLM Provider Required:</span>{" "}
                  <span className="text-slate-300">{aiStatus?.setup_hint}</span>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowProviderSetup((prev) => !prev)}
                className="rounded-lg border border-amber-400/40 bg-amber-500/15 px-2.5 py-1 text-[11px] font-semibold text-amber-200 hover:bg-amber-500/25"
              >
                {showProviderSetup ? "Hide Setup" : "Configure API Key"}
              </button>
            </div>
            {showProviderSetup && (
              <div className="mt-2 border-t border-amber-500/20 pt-2">
                <AIProviderSetupForm
                  compact
                  aiStatus={aiStatus}
                  onConfigured={async () => {
                    setErrorBanner(null);
                    setShowProviderSetup(false);
                    if (onRefreshDiagnostics) {
                      await onRefreshDiagnostics();
                    }
                  }}
                />
              </div>
            )}
          </div>
        )}

        {errorBanner && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
            {errorBanner}
          </div>
        )}

        {ambientNotice && (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-violet-500/35 bg-violet-500/10 px-3 py-2 text-[11px] text-violet-200">
            <div className="flex items-center gap-2">
              <Ear className="h-3.5 w-3.5 text-violet-300" />
              <span>{ambientNotice}</span>
              {ambientLogs.length > 0 && (
                <span className="rounded bg-violet-500/20 px-1.5 py-0.5 font-mono text-[10px]">
                  {ambientLogs.length} context note(s) stored
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={() => setAmbientNotice(null)}
              className="text-violet-300 hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {showPcSetup && !pcAgentInfo?.online && (
          <div className="rounded-xl border border-cyan-500/35 bg-cyan-500/10 p-3 text-xs text-cyan-100">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="font-semibold text-cyan-200">
                  Live Laptop Control Bridge (for https://barbarik-ai.vercel.app)
                </p>
                <p className="mt-1 text-[11px] text-slate-300">
                  Cloud website se apne Windows laptop ka CPU/RAM, Battery, Brightness, Volume, Apps aur Screenshot control karne ke liye laptop par{" "}
                  <code className="rounded bg-black/40 px-1.5 py-0.5 text-cyan-200">
                    scripts\Start_BARBARIK_PC_Agent.bat
                  </code>{" "}
                  run karein, phir <strong>Connect Laptop</strong> dabayein.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowPcSetup(false)}
                className="text-cyan-300 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* Messages Stream */}
        <div className="panel-surface flex-1 space-y-3 overflow-y-auto rounded-2xl p-4 min-h-[260px]">
          {loadingMessages ? (
            <div className="flex h-full items-center justify-center py-12 text-xs text-slate-400">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Loading conversation history...
            </div>
          ) : messages.length === 0 && !streaming && !streamingContent ? (
            <div className="flex h-full flex-col items-center justify-center py-10 text-center">
              <Terminal className="h-8 w-8 text-slate-600" />
              <p className="mt-2 text-sm font-medium text-slate-200">
                {activeProject
                  ? `AI Brain ready with isolated context for "${activeProject.name}"`
                  : "BARBARIK Autonomous AI Agent Ready"}
              </p>
              <p className="mt-1 max-w-xl text-xs text-slate-500">
                Ask in any language (Hindi, Hinglish, English) — build websites &amp; software with
                live preview, search the internet, execute step-by-step instructions, or design
                electronics, CAD, PCB &amp; hardware.
              </p>
            </div>
          ) : (
            <>
              {messages.map((msg, idx) => (
                <div
                  key={msg.id}
                  className={`rounded-2xl border p-4 ${
                    msg.role === "user"
                      ? "ml-8 border-electric-500/30 bg-electric-500/10"
                      : "mr-4 border-slate-800 bg-obsidian-950/90"
                  }`}
                >
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-slate-400">
                    <div className="flex items-center gap-2">
                      <span className={msg.role === "user" ? "text-electric-300" : "text-gold-300"}>
                        {msg.role === "user" ? "ENGINEER" : "BARBARIK AI BRAIN"}
                      </span>
                      {msg.action_type && msg.action_type !== "chat" && (
                        <span className="rounded bg-obsidian-800 px-1.5 py-0.5 text-[9px] uppercase text-slate-300">
                          {msg.action_type.replace(/_/g, " ")}
                        </span>
                      )}
                      {msg.provider && (
                        <span>
                          {msg.provider} · {msg.model}
                        </span>
                      )}
                    </div>

                    {msg.role === "assistant" && (
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleSpeakMessage(msg.id, msg.content)}
                          className={`inline-flex items-center gap-1 rounded px-2 py-0.5 ${
                            isSpeaking && speakingMsgId === msg.id
                              ? "bg-pink-500/20 text-pink-200"
                              : "text-pink-300 hover:bg-slate-800"
                          }`}
                        >
                          {isSpeaking && speakingMsgId === msg.id ? (
                            <VolumeX className="h-3 w-3" />
                          ) : (
                            <Volume2 className="h-3 w-3" />
                          )}
                          {isSpeaking && speakingMsgId === msg.id ? "Stop" : "Listen"}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleCopyMessage(msg.id, msg.content)}
                          className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-slate-300 hover:bg-slate-800"
                        >
                          {copiedId === msg.id ? (
                            <Check className="h-3 w-3 text-emerald-400" />
                          ) : (
                            <Copy className="h-3 w-3" />
                          )}
                          Copy
                        </button>
                        {idx === lastAssistantIdx && (
                          <button
                            type="button"
                            disabled={busyAction || streaming}
                            onClick={handleRegenerate}
                            className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-slate-300 hover:bg-slate-800 disabled:opacity-50"
                          >
                            <RefreshCw className="h-3 w-3" />
                            Regenerate
                          </button>
                        )}
                        {activeProject && (
                          <button
                            type="button"
                            onClick={() => {
                              setMemoryPrefill(msg.content.slice(0, 1200));
                              setMemorySourceMsgId(msg.id);
                              setMemoryDrawerOpen(true);
                            }}
                            className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-gold-300 hover:bg-gold-500/10"
                          >
                            <BookmarkPlus className="h-3 w-3" />
                            Save to Memory
                          </button>
                        )}
                      </div>
                    )}
                  </div>

                  {msg.role === "user" ? (
                    <p className="whitespace-pre-wrap text-xs leading-relaxed text-slate-100">
                      {msg.content.replace(/\n\nReference Excerpt:\n\[AMBIENT_ROOM_CONTEXT[\s\S]*$/m, "")}
                    </p>
                  ) : (
                    <>
                      {msg.analysis_json?.agent_trace && (
                        <AgentTraceCard trace={msg.analysis_json.agent_trace} />
                      )}
                      {pcResultsByMsgId[msg.id]?.map((pcRes, pIdx) => (
                        <div
                          key={`${msg.id}-pc-${pIdx}`}
                          className="mb-3 rounded-xl border border-cyan-500/35 bg-obsidian-900/90 p-3 text-xs"
                        >
                          <div className="mb-1.5 flex items-center gap-2 font-mono text-[10px] uppercase tracking-wider text-cyan-300">
                            <Laptop className="h-3.5 w-3.5" />
                            Laptop Control · {pcRes.action || "result"}
                          </div>
                          {pcRes.error ? (
                            <p className="text-rose-300">{pcRes.error}</p>
                          ) : pcRes.image_base64 ? (
                            <img
                              src={`data:${pcRes.mime_type || "image/png"};base64,${pcRes.image_base64}`}
                              alt="Laptop screen capture"
                              className="max-h-72 w-full rounded-lg border border-slate-800 object-contain bg-black"
                            />
                          ) : (
                            <div className="grid gap-1.5 font-mono text-[11px] text-slate-200 sm:grid-cols-2">
                              {pcRes.hostname && <div>Host: {pcRes.hostname} ({pcRes.username})</div>}
                              {pcRes.cpu_load_percent != null && <div>CPU Load: {pcRes.cpu_load_percent}%</div>}
                              {pcRes.ram_total_gb != null && (
                                <div>
                                  RAM: {pcRes.ram_used_gb} / {pcRes.ram_total_gb} GB
                                </div>
                              )}
                              {pcRes.battery_percent != null && (
                                <div>
                                  Battery: {pcRes.battery_percent}% {pcRes.battery_charging ? "(Charging)" : ""}
                                </div>
                              )}
                              {pcRes.wifi_ssid && <div>Wi-Fi: {pcRes.wifi_ssid}</div>}
                              {pcRes.volume_percent != null && (
                                <div>
                                  Volume: {pcRes.volume_percent}% {pcRes.muted ? "(Muted)" : ""}
                                </div>
                              )}
                              {pcRes.brightness_percent != null && <div>Brightness: {pcRes.brightness_percent}%</div>}
                              {pcRes.launched && <div>Opened: {pcRes.launched}</div>}
                              {pcRes.disks && pcRes.disks.length > 0 && (
                                <div className="sm:col-span-2">
                                  Disks: {pcRes.disks.map((d) => `${d.drive} ${d.free_gb}/${d.total_gb}GB free`).join(" · ")}
                                </div>
                              )}
                              {pcRes.processes && (
                                <div className="sm:col-span-2 max-h-32 overflow-y-auto text-[10px]">
                                  {pcRes.processes.map((pr) => `${pr.name} (${pr.memory_mb}MB)`).join(" · ")}
                                </div>
                              )}
                              {pcRes.entries && (
                                <div className="sm:col-span-2 max-h-36 overflow-y-auto text-[10px]">
                                  {pcRes.path}: {pcRes.entries.slice(0, 20).map((e) => (e.type === "dir" ? `[${e.name}]` : e.name)).join(", ")}
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      ))}
                      <MarkdownRenderer content={msg.content} />
                      {msg.analysis_json &&
                        Object.keys(msg.analysis_json).some((k) => k !== "agent_trace") && (
                          <StructuredAnalysisCard data={msg.analysis_json} />
                        )}
                    </>
                  )}
                </div>
              ))}

              {(streaming || streamingContent) && (
                <div className="mr-4 rounded-2xl border border-electric-500/30 bg-obsidian-950/90 p-4">
                  <div className="mb-2 flex items-center gap-2 font-mono text-[10px] text-electric-300">
                    <Loader2 className="h-3 w-3 animate-spin" />
                    {agentMode ? "AUTONOMOUS AGENT RUNNING" : "STREAMING RESPONSE"}
                  </div>
                  {agentMode && (
                    <AgentTraceCard
                      isStreaming
                      liveStatus={liveStatus}
                      trace={{
                        workspace_id: activeProject ? `proj_${activeProject.id}` : `conv_${activeConvId || ""}`,
                        plan: livePlan,
                        tool_events: liveToolEvents,
                        files_changed: [],
                      }}
                    />
                  )}
                  {streamingContent && <MarkdownRenderer content={streamingContent} />}
                </div>
              )}
              <div ref={endOfMessagesRef} />
            </>
          )}
        </div>

        {/* Chat Action Pills */}
        <div className="flex flex-wrap items-center gap-1.5">
          {CHAT_ACTIONS.map((act) => (
            <button
              key={act.id}
              type="button"
              disabled={streaming || busyAction}
              onClick={() => handleChatAction(act)}
              className="rounded-lg border border-slate-800 bg-obsidian-900/90 px-2.5 py-1 text-[11px] text-slate-300 transition hover:border-electric-500/40 hover:text-electric-300 disabled:opacity-50"
            >
              {act.label}
            </button>
          ))}
          <button
            type="button"
            disabled={streaming || busyAction}
            onClick={handleSaveDecisionAction}
            className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-300 transition hover:bg-emerald-500/20 disabled:opacity-50"
          >
            <BookmarkPlus className="h-3 w-3" />
            Save decision to memory
          </button>
          <button
            type="button"
            disabled={streaming || busyAction}
            onClick={handleRun12StageAnalysis}
            className="inline-flex items-center gap-1 rounded-lg border border-gold-500/40 bg-gold-500/10 px-2.5 py-1 text-[11px] font-semibold text-gold-300 transition hover:bg-gold-500/20 disabled:opacity-50"
          >
            <Layers className="h-3 w-3" />
            12-Stage Reasoning
          </button>
        </div>

        {/* Live Voice Status Banner */}
        {(isListening || isSpeaking || voiceCallActive) && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-pink-500/30 bg-pink-500/10 px-3 py-2 text-xs text-pink-100">
            <div className="flex min-w-0 flex-1 items-center gap-2">
              {isListening ? (
                <>
                  <span className="h-2 w-2 shrink-0 rounded-full bg-rose-400 animate-ping" />
                  <span className="truncate">
                    {liveTranscript
                      ? `Sun rahi hoon: "${liveTranscript}"`
                      : `Sun rahi hoon... bolo (${voiceLang}) — bolte hi ya likh kar bhej sakte ho`}
                  </span>
                </>
              ) : isSpeaking ? (
                <>
                  <Volume2 className="h-3.5 w-3.5 shrink-0 text-pink-300 animate-pulse" />
                  <span>Female voice me bol rahi hoon...</span>
                </>
              ) : (
                <>
                  <PhoneCall className="h-3.5 w-3.5 shrink-0 text-emerald-300" />
                  <span>
                    Continuous Talk ON hai — bol kar ya likh kar instruction do, reply ke baad mic fir chalu ho jayega
                  </span>
                </>
              )}
            </div>
            <div className="flex items-center gap-1.5">
              {isSpeaking && (
                <button
                  type="button"
                  onClick={() => {
                    stopSpeaking();
                    isSpeakingRef.current = false;
                    setIsSpeaking(false);
                    setSpeakingMsgId(null);
                  }}
                  className="rounded border border-pink-400/40 px-2 py-0.5 text-[11px] hover:bg-pink-500/20"
                >
                  Stop Voice
                </button>
              )}
              {voiceCallActive && (
                <button
                  type="button"
                  onClick={handleToggleVoiceCall}
                  className="rounded border border-rose-400/50 bg-rose-500/20 px-2 py-0.5 text-[11px] font-semibold text-rose-200 hover:bg-rose-500/30"
                >
                  Turn OFF
                </button>
              )}
            </div>
          </div>
        )}

        {/* Attachment Chips */}
        {attachments.length > 0 && (
          <div className="max-h-24 overflow-y-auto rounded-xl border border-slate-800/80 bg-obsidian-950/60 p-2">
            <div className="mb-1.5 flex items-center justify-between text-[10px] font-mono text-electric-300">
              <span>{attachments.length} file(s) attached (max 30)</span>
              <button
                type="button"
                onClick={() => setAttachments([])}
                className="text-slate-400 hover:text-rose-300"
              >
                Clear all
              </button>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {attachments.map((att, idx) => (
                <span
                  key={`${att.filename}-${idx}`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-electric-500/40 bg-electric-500/10 px-2 py-0.5 text-[11px] text-electric-200"
                >
                  <Paperclip className="h-3 w-3" />
                  <span className="max-w-[160px] truncate">{att.filename}</span>
                  <button
                    type="button"
                    onClick={() => setAttachments((prev) => prev.filter((_, i) => i !== idx))}
                    className="text-slate-400 hover:text-white"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Input Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            primeSpeechSynthesis();
            const text = prompt;
            setPrompt("");
            sendStreamedPrompt(text, "chat");
          }}
          className="panel-surface flex flex-col gap-2 rounded-2xl p-3 sm:flex-row sm:items-end"
        >
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept="image/*,.pdf,.csv,.json,.txt,.md,.py,.ts,.tsx,.js,.html,.css,.sql"
            className="hidden"
            onChange={async (e) => {
              const files = Array.from(e.target.files || []).slice(0, 30);
              const loaded: ImageAttachmentInput[] = [];
              for (const f of files) {
                if (f.size > 8_500_000) {
                  setErrorBanner(`File '${f.name}' exceeds 8.5 MB per-file limit.`);
                  continue;
                }
                const dataUrl = await new Promise<string>((resolve) => {
                  const reader = new FileReader();
                  reader.onload = () => resolve(String(reader.result || ""));
                  reader.readAsDataURL(f);
                });
                const b64 = dataUrl.includes(",") ? dataUrl.split(",")[1] : dataUrl;
                loaded.push({
                  filename: f.name,
                  mime_type: f.type || "application/octet-stream",
                  base64_data: b64,
                });
              }
              if (loaded.length > 0) {
                setAttachments((prev) => [...prev, ...loaded].slice(0, 30));
              }
              e.target.value = "";
            }}
          />

          <textarea
            rows={2}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                primeSpeechSynthesis();
                const text = prompt;
                setPrompt("");
                sendStreamedPrompt(text, "chat");
              }
            }}
            placeholder="Auto Talk ON karke lagatar bolo, ya yahan instruction likh kar Enter dabao..."
            className="w-full min-w-0 flex-1 resize-none bg-transparent px-2 py-1 text-sm text-slate-100 placeholder-slate-500 focus:outline-none sm:order-2"
          />

          <div className="flex flex-wrap items-center justify-between gap-2 sm:contents">
            <div className="flex items-center gap-1.5 sm:order-1">
              <button
                type="button"
                disabled={streaming || busyAction}
                onClick={() => fileInputRef.current?.click()}
                title="Attach image, PDF, CSV, JSON, or code file"
                className="inline-flex items-center gap-1 rounded-xl border border-slate-700 bg-obsidian-900 px-2.5 py-2 text-xs font-medium text-slate-200 hover:border-electric-500/50 hover:text-electric-300 disabled:opacity-50"
              >
                <Paperclip className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={handleToggleVoiceCall}
                title={
                  voiceCallActive
                    ? "Continuous Talk ON hai — OFF karne ke liye dabao"
                    : "Continuous Talk ON karo — bina baar baar dabaye lagatar baat karo"
                }
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                  voiceCallActive
                    ? "border-rose-500/60 bg-rose-500/25 text-rose-200"
                    : "border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20"
                }`}
              >
                {voiceCallActive ? <PhoneOff className="h-4 w-4" /> : <PhoneCall className="h-4 w-4" />}
                {voiceCallActive ? "Talk ON" : "Auto Talk"}
              </button>

              <button
                type="button"
                disabled={streaming || busyAction}
                onClick={handleToggleMic}
                title={isListening ? "Stop listening & send" : "Ek baar bolne ke liye dabao"}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-semibold transition disabled:opacity-50 ${
                  isListening && !voiceCallActive
                    ? "border-rose-500/60 bg-rose-500/25 text-rose-200"
                    : "border-slate-700 bg-obsidian-900 text-slate-200 hover:border-pink-500/50 hover:text-pink-200"
                }`}
              >
                {isListening && !voiceCallActive ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                {isListening && !voiceCallActive ? "Send Mic" : "Speak"}
              </button>
            </div>

            <div className="sm:order-3">
              {streaming ? (
                <button
                  type="button"
                  onClick={handleStopGeneration}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/15 px-4 py-2 text-xs font-semibold text-rose-300 hover:bg-rose-500/25"
                >
                  <Square className="h-3.5 w-3.5 fill-current" />
                  Stop
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={busyAction || (!prompt.trim() && attachments.length === 0)}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-electric-500 px-4 py-2 text-xs font-semibold text-obsidian-950 hover:bg-electric-400 disabled:opacity-50"
                >
                  {busyAction ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Send className="h-3.5 w-3.5" />
                  )}
                  Send
                </button>
              )}
            </div>
          </div>
        </form>
      </div>

      <MemoryDrawer
        open={memoryDrawerOpen}
        projectId={activeProject?.id || null}
        projectName={activeProject?.name}
        prefillContent={memoryPrefill}
        sourceConversationId={activeConvId || undefined}
        sourceMessageId={memorySourceMsgId}
        onClose={() => setMemoryDrawerOpen(false)}
        onMemoriesChanged={refreshMemoryCount}
      />
    </div>
  );
};
