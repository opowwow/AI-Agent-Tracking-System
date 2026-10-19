import React, { useState } from 'react';
import { Copy, Check, ChevronDown, ChevronRight } from 'lucide-react';

interface JsonViewerProps {
  data: unknown;
  title?: string;
  defaultExpanded?: boolean;
}

export const JsonViewer: React.FC<JsonViewerProps> = ({
  data,
  title = 'Raw JSON Payload',
  defaultExpanded = true,
}) => {
  const [copied, setCopied] = useState(false);
  const [expanded, setExpanded] = useState(defaultExpanded);

  const jsonString = JSON.stringify(data, null, 2);

  const handleCopy = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(jsonString);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy json', err);
    }
  };

  return (
    <div className="border border-cyber-700 bg-cyber-900/90 rounded-lg overflow-hidden text-xs font-mono shadow-inner">
      <div
        className="flex items-center justify-between px-3 py-2 bg-cyber-800/80 border-b border-cyber-700 cursor-pointer select-none"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-center space-x-2 text-slate-300">
          {expanded ? <ChevronDown className="w-3.5 h-3.5 text-slate-400" /> : <ChevronRight className="w-3.5 h-3.5 text-slate-400" />}
          <span className="font-semibold tracking-wide uppercase text-slate-300 text-[11px]">{title}</span>
        </div>

        <button
          type="button"
          onClick={handleCopy}
          className="flex items-center space-x-1 px-2 py-1 rounded bg-cyber-700/60 hover:bg-cyber-600/60 text-slate-300 hover:text-white transition-colors"
          title="Copy raw JSON"
        >
          {copied ? (
            <>
              <Check className="w-3 h-3 text-emerald-400" />
              <span className="text-[10px] text-emerald-400">Copied</span>
            </>
          ) : (
            <>
              <Copy className="w-3 h-3 text-slate-400" />
              <span className="text-[10px]">Copy JSON</span>
            </>
          )}
        </button>
      </div>

      {expanded && (
        <div className="p-3 overflow-x-auto max-h-96 text-slate-200 bg-cyber-950/70">
          <pre className="whitespace-pre font-mono leading-relaxed">{jsonString}</pre>
        </div>
      )}
    </div>
  );
};
