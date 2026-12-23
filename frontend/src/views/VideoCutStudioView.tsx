import React from "react";
import { MessageSquareCode, Scissors, Sparkles } from "lucide-react";
import { VideoCutEditorPanel } from "../components/VideoCutEditorPanel";

interface VideoCutStudioViewProps {
  onOpenAiChat?: () => void;
}

export const VideoCutStudioView: React.FC<VideoCutStudioViewProps> = ({ onOpenAiChat }) => {
  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="panel-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-pink-500/40 bg-pink-500/15 text-pink-300">
            <Scissors className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-bold text-white">
              YouTube Multi-Video Cut & Paste Studio
            </h1>
            <p className="text-xs text-slate-400">
              AI voice/chat se automatic cut-paste karwayein ya yahin screen par manually IN/OUT trim, split, reorder aur preview karein.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {onOpenAiChat && (
            <button
              type="button"
              onClick={onOpenAiChat}
              className="inline-flex items-center gap-1.5 rounded-xl border border-electric-500/45 bg-electric-500/15 px-3 py-2 text-xs font-semibold text-electric-200 hover:bg-electric-500/25"
            >
              <MessageSquareCode className="h-3.5 w-3.5" />
              AI Voice / Chat Editor
            </button>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-800/90 bg-obsidian-900/70 px-4 py-2.5 text-xs text-slate-300 flex flex-wrap items-center gap-2">
        <Sparkles className="h-4 w-4 shrink-0 text-gold-400" />
        <span>
          <b>AI Voice / Chat Example:</b> &quot;Ye 3 YouTube video lo — Video 1 se 0:10 se 0:35 cut karo, Video 2 se 1:15 se 1:45 paste karo, aur Clip 1 ko split karo.&quot;
          AI ke har edit ka live result turant yahin sync hoga, aur aap neeche har button se manually bhi control kar sakte ho.
        </span>
      </div>

      <VideoCutEditorPanel />
    </div>
  );
};
