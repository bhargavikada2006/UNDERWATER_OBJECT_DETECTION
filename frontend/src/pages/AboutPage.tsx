import React from 'react';
import { CheckCircle2, Cpu, ShieldCheck, XCircle } from 'lucide-react';
import { useApp } from '../context/AppContext';
import { PageHeader } from '../components/layout/PageHeader';

export const AboutPage: React.FC = () => {
  const { modelStatus } = useApp();

  return (
    <div className="space-y-6">
      <PageHeader
        title="About AquaVision AI"
        subtitle="System architecture, neural network provenance, license details, and measurement transparency."
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="glass-panel rounded-2xl p-6 space-y-3">
          <h2 className="text-base font-semibold text-[#EAF6FF] flex items-center gap-2">
            <Cpu className="w-5 h-5 text-[#00D5FF]" />
            Active Neural Model Details
          </h2>
          <div className="text-sm space-y-2 text-[#9DB7C9]">
            <p>
              <strong className="text-[#EAF6FF]">Model:</strong> {modelStatus?.model_name ?? 'Unavailable'}
            </p>
            <p>
              <strong className="text-[#EAF6FF]">Architecture:</strong> {modelStatus?.architecture ?? 'N/A'}
            </p>
            <p>
              <strong className="text-[#EAF6FF]">License:</strong> {modelStatus?.license ?? 'N/A'}
            </p>
            <p>
              <strong className="text-[#EAF6FF]">Compute Device:</strong> {modelStatus?.device ?? 'cpu'} (CUDA available:{' '}
              {modelStatus?.cuda_available ? 'Yes' : 'No'})
            </p>
            <p>
              <strong className="text-[#EAF6FF]">Weights File:</strong>{' '}
              <code className="text-xs text-[#00D5FF]">
                {modelStatus?.weights_path
                  ? modelStatus.weights_path.split(/[/\\]/).pop() || 'Not configured'
                  : 'Not configured'}
              </code>
            </p>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-6 space-y-3">
          <h2 className="text-base font-semibold text-[#EAF6FF] flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-[#00E0B8]" />
            Measurement & Integrity Guarantees
          </h2>
          <ul className="text-sm text-[#9DB7C9] space-y-2 list-disc list-inside">
            <li>Zero fabricated detections, confidence scores, or simulated analytics.</li>
            <li>Supported object classes are read dynamically from loaded `.pt` model weights.</li>
            <li>Object sizes and frame coverage are reported strictly in uncalibrated image pixels.</li>
            <li>Uploaded media passes extension, magic-byte signature, size-limit, and path-boundary validation.</li>
          </ul>
        </div>
      </div>

      <div className="glass-panel rounded-2xl p-6 space-y-4">
        <h2 className="text-base font-semibold text-[#EAF6FF]">Full Model Class Matrix</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {(modelStatus?.taxonomy_coverage ?? []).map((cat) => (
            <div key={cat.category} className="glass-subtle rounded-xl p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm text-[#EAF6FF]">{cat.category}</span>
                {cat.is_supported ? (
                  <span className="inline-flex items-center gap-1 text-xs text-[#35D07F]">
                    <CheckCircle2 className="w-4 h-4" /> Supported
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-xs text-[#FFB547]">
                    <XCircle className="w-4 h-4" /> Unsupported by current weights
                  </span>
                )}
              </div>
              <p className="text-xs text-[#00D5FF]">
                Supported: {cat.supported_classes.length > 0 ? cat.supported_classes.join(', ') : 'None'}
              </p>
              {cat.not_supported_examples.length > 0 && (
                <p className="text-xs text-[#9DB7C9]">Not in weights: {cat.not_supported_examples.join(', ')}</p>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
