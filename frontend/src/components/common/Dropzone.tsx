import React, { useEffect, useRef, useState } from 'react';
import { Upload, X, RefreshCw, FileImage, FileVideo } from 'lucide-react';

interface DropzoneProps {
  accept: string;
  mediaKind: 'image' | 'video' | 'media';
  maxSizeMb: number;
  selectedFile: File | null;
  previewUrl: string | null;
  onFileSelected: (file: File) => void;
  onClear: () => void;
  onValidationError: (msg: string) => void;
}

const IMAGE_EXTS = new Set(['.jpg', '.jpeg', '.png', '.webp']);

function inferPreviewKind(mediaKind: 'image' | 'video' | 'media', file: File | null): 'image' | 'video' {
  if (mediaKind !== 'media') return mediaKind;
  if (!file) return 'video';
  const ext = '.' + (file.name.split('.').pop()?.toLowerCase() ?? '');
  return IMAGE_EXTS.has(ext) ? 'image' : 'video';
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const Dropzone: React.FC<DropzoneProps> = ({
  accept,
  mediaKind,
  maxSizeMb,
  selectedFile,
  previewUrl,
  onFileSelected,
  onClear,
  onValidationError,
}) => {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [dimensions, setDimensions] = useState<{ w: number; h: number } | null>(null);
  const [durationSec, setDurationSec] = useState<number | null>(null);
  const effectiveKind = inferPreviewKind(mediaKind, selectedFile);

  useEffect(() => {
    setDimensions(null);
    setDurationSec(null);
  }, [selectedFile, previewUrl]);

  const allowedExts = accept
    .split(',')
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);

  const validateAndAccept = (file: File) => {
    const ext = '.' + (file.name.split('.').pop()?.toLowerCase() ?? '');
    if (allowedExts.length > 0 && !allowedExts.includes(ext)) {
      onValidationError(`Unsupported ${mediaKind} format '${ext}'. Allowed: ${allowedExts.join(', ')}`);
      return;
    }
    if (file.size === 0) {
      onValidationError('Selected file is empty (0 bytes).');
      return;
    }
    if (file.size > maxSizeMb * 1024 * 1024) {
      onValidationError(`File exceeds ${maxSizeMb} MB upload limit.`);
      return;
    }
    onFileSelected(file);
  };

  return (
    <div className="space-y-3">
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) validateAndAccept(f);
          e.target.value = '';
        }}
      />

      {!selectedFile ? (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            const f = e.dataTransfer.files?.[0];
            if (f) validateAndAccept(f);
          }}
          onClick={() => inputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') inputRef.current?.click();
          }}
          className={`rounded-2xl border-2 border-dashed p-8 text-center cursor-pointer transition-colors ${dragging
            ? 'border-[#00D5FF] bg-[#00D5FF]/10'
            : 'border-[#075985]/70 hover:border-[#00D5FF]/60 bg-[#061522]/60'
            }`}
        >
          <div className="mx-auto w-12 h-12 rounded-xl bg-[#075985]/30 text-[#00D5FF] flex items-center justify-center mb-3">
            <Upload className="w-6 h-6" />
          </div>
          <p className="text-sm font-medium text-[#EAF6FF]">
            Drag &amp; drop underwater {mediaKind === 'media' ? 'image or video' : mediaKind} here, or{' '}
            <span className="text-[#00D5FF] underline">browse</span>
          </p>
          <p className="text-xs text-[#9DB7C9] mt-1.5">
            Supported: {allowedExts.join(', ').toUpperCase()} • Max size: {maxSizeMb} MB
          </p>
        </div>
      ) : (
        <div className="glass-subtle rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              {effectiveKind === 'image' ? (
                <FileImage className="w-5 h-5 text-[#00D5FF] shrink-0" />
              ) : (
                <FileVideo className="w-5 h-5 text-[#00E0B8] shrink-0" />
              )}
              <div className="min-w-0">
                <p className="text-sm font-medium text-[#EAF6FF] truncate">{selectedFile.name}</p>
                <p className="text-xs text-[#9DB7C9]">
                  {formatBytes(selectedFile.size)}
                  {dimensions ? ` • ${dimensions.w} × ${dimensions.h} px` : ''}
                  {durationSec !== null ? ` • ${durationSec.toFixed(1)} s` : ''}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => inputRef.current?.click()}
                className="px-2.5 py-1.5 rounded-lg bg-[#075985]/40 hover:bg-[#075985]/70 text-xs text-[#EAF6FF] flex items-center gap-1 cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Replace
              </button>
              <button
                type="button"
                onClick={onClear}
                className="px-2.5 py-1.5 rounded-lg bg-[#FF5C68]/15 hover:bg-[#FF5C68]/30 text-xs text-[#FF5C68] flex items-center gap-1 cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
                Remove
              </button>
            </div>
          </div>

          {previewUrl && effectiveKind === 'image' && (
            <img
              src={previewUrl}
              alt="Selected preview"
              onLoad={(e) => {
                const img = e.currentTarget;
                if (img.naturalWidth < 16 || img.naturalHeight < 16) {
                  onValidationError(
                    `Image resolution (${img.naturalWidth}×${img.naturalHeight}) is below minimum 16×16 px requirement.`,
                  );
                  onClear();
                  return;
                }
                setDimensions({ w: img.naturalWidth, h: img.naturalHeight });
              }}
              onError={() => {
                onValidationError('Selected file could not be decoded as a valid image.');
                onClear();
              }}
              className="w-full max-h-72 object-contain rounded-xl bg-[#061522] border border-[#075985]/40"
            />
          )}
          {previewUrl && effectiveKind === 'video' && (
            <video
              src={previewUrl}
              controls
              onLoadedMetadata={(e) => {
                const v = e.currentTarget;
                if (v.videoWidth > 0 && v.videoHeight > 0) {
                  setDimensions({ w: v.videoWidth, h: v.videoHeight });
                }
                if (Number.isFinite(v.duration) && v.duration > 0) {
                  setDurationSec(v.duration);
                }
              }}
              onError={() => {
                onValidationError('Selected video codec or file could not be decoded by the browser preview.');
              }}
              className="w-full max-h-72 rounded-xl bg-[#061522] border border-[#075985]/40"
            />
          )}
        </div>
      )}
    </div>
  );
};
