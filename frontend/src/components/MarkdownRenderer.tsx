import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import { Check, Copy } from "lucide-react";

const CodeBlockWithCopy: React.FC<{
  className?: string;
  children?: React.ReactNode;
}> = ({ className, children }) => {
  const [copied, setCopied] = useState(false);
  const rawText = String(children || "").replace(/\n$/, "");
  const isBlock = Boolean(className) || rawText.includes("\n");

  if (!isBlock) {
    return (
      <code className="rounded bg-obsidian-800 px-1.5 py-0.5 font-mono text-[11px] text-electric-300">
        {children}
      </code>
    );
  }

  const language = className?.replace(/.*language-/, "") || "code";

  const handleCopy = async () => {
    await navigator.clipboard.writeText(rawText);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-slate-800 bg-[#0b1018]">
      <div className="flex items-center justify-between border-b border-slate-800/80 bg-obsidian-900/90 px-3 py-1.5 font-mono text-[10px] text-slate-400">
        <span className="uppercase">{language}</span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-slate-300 hover:bg-slate-800"
        >
          {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="overflow-x-auto p-3 text-xs leading-relaxed">
        <code className={className}>{children}</code>
      </pre>
    </div>
  );
};

export const MarkdownRenderer: React.FC<{ content: string }> = ({ content }) => {
  return (
    <div className="markdown-body max-w-none">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex, rehypeHighlight]}
        components={{
          code: ({ className, children }) => (
            <CodeBlockWithCopy className={className}>{children}</CodeBlockWithCopy>
          ),
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
};
