import { useState } from 'react';
import { ProtocolType } from '@/lib/types';
import { Check, Copy, Send } from 'lucide-react';

interface ConfigOutputProps {
  config: string;
  protocol: ProtocolType;
}

export default function ConfigOutput({ config, protocol }: ConfigOutputProps) {
  const [copied, setCopied] = useState(false);
  const [copiedLine, setCopiedLine] = useState<number | null>(null);

  const handleCopy = () => {
    navigator.clipboard.writeText(config);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleCopyLine = (line: string, idx: number) => {
    navigator.clipboard.writeText(line.trim());
    setCopiedLine(idx);
    setTimeout(() => setCopiedLine(null), 1500);
  };

  const handleTelegram = () => {
    const encoded = encodeURIComponent(config);
    window.open(`https://t.me/share/url?text=${encoded}`, '_blank');
  };

  const lines = config.split('\n');

  return (
    <div className="glass-card p-6">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold text-foreground">
          Configuration Generated — <span className="text-primary uppercase">{protocol}</span>
        </h3>
        <div className="flex items-center gap-2">
          <button onClick={handleCopy} className="btn-ghost flex items-center gap-2 text-sm">
            {copied ? <Check className="w-4 h-4 text-success" /> : <Copy className="w-4 h-4" />}
            {copied ? 'Copied all!' : 'Copy all'}
          </button>
          <button onClick={handleTelegram} className="btn-ghost flex items-center gap-2 text-sm">
            <Send className="w-4 h-4" />
            Telegram
          </button>
        </div>
      </div>
      <div className="config-block overflow-x-auto">
        {lines.map((line, idx) => {
          const trimmed = line.trim();
          const isCopyable = trimmed.length > 0;
          return (
            <div key={idx} className="group flex items-center gap-2 whitespace-pre hover:bg-secondary/40 rounded px-1 -mx-1">
              <span className="flex-1">{line || ' '}</span>
              {isCopyable && (
                <button
                  onClick={() => handleCopyLine(line, idx)}
                  className="opacity-0 group-hover:opacity-100 transition-opacity shrink-0 p-1 rounded hover:bg-secondary text-muted-foreground hover:text-foreground"
                  title="Copy this line"
                >
                  {copiedLine === idx ? <Check className="w-3.5 h-3.5 text-success" /> : <Copy className="w-3.5 h-3.5" />}
                </button>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
