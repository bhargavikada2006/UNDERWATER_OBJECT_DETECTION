import React from 'react';
import { AlertTriangle, CheckCircle2, Download, Loader2, RefreshCw, ShieldAlert } from 'lucide-react';
import { useApp } from '../../context/AppContext';

export const LoadingSkeleton: React.FC<{ lines?: number; heightClass?: string }> = ({
  lines = 3,
  heightClass = 'h-6',
}) => (
  <div className="space-y-3 animate-pulse">
    {Array.from({ length: lines }).map((_, idx) => (
      <div key={idx} className={`rounded-lg bg-[#075985]/25 ${heightClass}`} />
    ))}
  </div>
);

export const EmptyState: React.FC<{
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="glass-panel rounded-2xl p-8 text-center flex flex-col items-center justify-center gap-3">
    {icon && <div className="p-3 rounded-xl bg-[#075985]/25 text-[#00D5FF]">{icon}</div>}
    <h3 className="text-lg font-semibold text-[#EAF6FF]">{title}</h3>
    <p className="text-sm text-[#9DB7C9] max-w-md">{description}</p>
    {action && <div className="mt-2">{action}</div>}
  </div>
);

export const ErrorBanner: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="rounded-xl border border-[#FF5C68]/40 bg-[#FF5C68]/10 px-4 py-3 flex items-start justify-between gap-3">
    <div className="flex items-start gap-2.5 text-sm text-[#EAF6FF]">
      <ShieldAlert className="w-5 h-5 text-[#FF5C68] shrink-0 mt-0.5" />
      <span>{message}</span>
    </div>
    {onRetry && (
      <button
        onClick={onRetry}
        className="text-xs px-2.5 py-1 rounded-md bg-[#FF5C68]/20 hover:bg-[#FF5C68]/30 text-[#EAF6FF] flex items-center gap-1 shrink-0 cursor-pointer"
      >
        <RefreshCw className="w-3.5 h-3.5" />
        Retry
      </button>
    )}
  </div>
);

export const SuccessBanner: React.FC<{ message: string }> = ({ message }) => (
  <div className="rounded-xl border border-[#35D07F]/40 bg-[#35D07F]/10 px-4 py-3 flex items-center gap-2.5 text-sm text-[#EAF6FF]">
    <CheckCircle2 className="w-5 h-5 text-[#35D07F] shrink-0" />
    <span>{message}</span>
  </div>
);

export const ModelUnavailableBanner: React.FC = () => {
  const { modelStatus, downloadingWeights, triggerWeightDownload, setActivePage } = useApp();
  if (!modelStatus || modelStatus.loaded) return null;

  return (
    <div className="rounded-2xl border border-[#FFB547]/45 bg-[#FFB547]/10 p-5 space-y-3">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          <AlertTriangle className="w-6 h-6 text-[#FFB547] shrink-0 mt-0.5" />
          <div>
            <h3 className="font-semibold text-[#EAF6FF]">Neural Network Weights Not Loaded</h3>
            <p className="text-sm text-[#9DB7C9] mt-0.5">
              {modelStatus.unavailable_reason ||
                'AquaVision AI never fabricates detections. Download or configure real underwater YOLO weights to enable inference.'}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            onClick={() => void triggerWeightDownload()}
            disabled={downloadingWeights}
            className="px-4 py-2 rounded-xl bg-[#00D5FF] text-[#061522] font-semibold text-sm hover:bg-[#00E0B8] transition-colors flex items-center gap-2 disabled:opacity-60 cursor-pointer"
          >
            {downloadingWeights ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
            {downloadingWeights ? 'Downloading Weights...' : 'Download MBARI Weights'}
          </button>
          <button
            onClick={() => setActivePage('settings')}
            className="px-3 py-2 rounded-xl border border-[#075985] text-sm text-[#EAF6FF] hover:bg-[#075985]/40 transition-colors cursor-pointer"
          >
            Settings
          </button>
        </div>
      </div>
      {modelStatus.setup_instructions.length > 0 && (
        <ul className="text-xs text-[#9DB7C9] list-disc list-inside space-y-1 pl-1">
          {modelStatus.setup_instructions.map((step, i) => (
            <li key={i}>{step}</li>
          ))}
        </ul>
      )}
    </div>
  );
};
