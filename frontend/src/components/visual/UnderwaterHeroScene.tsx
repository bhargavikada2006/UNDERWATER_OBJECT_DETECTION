import React, { useEffect, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  ImageOff,
  RefreshCw,
  Scan,
  Upload,
} from 'lucide-react';
import { api } from '../../services/api';
import type { HeroAssetStatus, ModelStatusResponse } from '../../types/api';

interface UnderwaterHeroSceneProps {
  modelStatus: ModelStatusResponse | null;
  onStartDetection: () => void;
}

interface IllustrativeOverlayBox {
  id: string;
  label: string;
  top: string;
  left: string;
  width: string;
  height: string;
  accent: string;
  delay: number;
}

const ILLUSTRATIVE_OVERLAYS: IllustrativeOverlayBox[] = [
  { id: 'fish', label: 'Fish', top: '36%', left: '16%', width: '22%', height: '24%', accent: '#FFB547', delay: 0.3 },
  { id: 'turtle', label: 'Turtle', top: '16%', left: '46%', width: '21%', height: '22%', accent: '#35D07F', delay: 0.8 },
  { id: 'jellyfish', label: 'Jellyfish', top: '30%', left: '74%', width: '13%', height: '26%', accent: '#A855F7', delay: 1.3 },
  { id: 'plastic', label: 'Debris', top: '65%', left: '54%', width: '15%', height: '16%', accent: '#FF5C68', delay: 1.8 },
];

export const UnderwaterHeroScene: React.FC<UnderwaterHeroSceneProps> = ({
  modelStatus,
  onStartDetection,
}) => {
  const prefersReduced = useReducedMotion();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [assetStatus, setAssetStatus] = useState<HeroAssetStatus | null>(null);
  const [checkingAsset, setCheckingAsset] = useState(true);
  const [localPreviewUrl, setLocalPreviewUrl] = useState<string | null>(null);
  const [imageLoadError, setImageLoadError] = useState(false);
  const [isMobile, setIsMobile] = useState(false);
  const [parallax, setParallax] = useState({ x: 0, y: 0 });
  const [showDemoOverlays, setShowDemoOverlays] = useState(true);

  const checkHeroAsset = async () => {
    setCheckingAsset(true);
    setImageLoadError(false);
    try {
      const status = await api.getHeroAssetStatus();
      setAssetStatus(status);
    } catch {
      setAssetStatus({
        found: false,
        url: null,
        filename: null,
        expected_path: 'frontend/public/assets/underwater-hero-scene.jpg',
      });
    } finally {
      setCheckingAsset(false);
    }
  };

  useEffect(() => {
    void checkHeroAsset();
  }, []);

  useEffect(() => {
    const updateViewport = () => setIsMobile(window.innerWidth < 768);
    updateViewport();
    window.addEventListener('resize', updateViewport);
    return () => window.removeEventListener('resize', updateViewport);
  }, []);

  useEffect(() => {
    return () => {
      if (localPreviewUrl) URL.revokeObjectURL(localPreviewUrl);
    };
  }, [localPreviewUrl]);

  const activeImageUrl = localPreviewUrl || (assetStatus?.found && !imageLoadError ? assetStatus.url : null);
  const animateScene = !prefersReduced && Boolean(activeImageUrl);

  const handleMouseMove = (e: React.MouseEvent<HTMLElement>) => {
    if (prefersReduced || isMobile || !activeImageUrl) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const nx = ((e.clientX - rect.left) / Math.max(rect.width, 1) - 0.5) * 10;
    const ny = ((e.clientY - rect.top) / Math.max(rect.height, 1) - 0.5) * 7;
    setParallax({ x: -nx, y: -ny });
  };

  const handleLocalPreview = (file: File) => {
    if (localPreviewUrl) URL.revokeObjectURL(localPreviewUrl);
    setImageLoadError(false);
    setLocalPreviewUrl(URL.createObjectURL(file));
  };

  return (
    <section
      onMouseMove={handleMouseMove}
      onMouseLeave={() => setParallax({ x: 0, y: 0 })}
      className="relative overflow-hidden rounded-3xl border border-[#00D5FF]/18 bg-[#031524]/35 min-h-[400px] lg:min-h-[450px] flex flex-col justify-between shadow-lg"
      aria-label="AquaVision AI Hero Showcase"
    >
      <input
        ref={fileInputRef}
        type="file"
        accept=".jpg,.jpeg,.png,.webp"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) handleLocalPreview(f);
          e.target.value = '';
        }}
      />

      {/* Full-Showcase Underwater Scene */}
      {activeImageUrl && (
        <div className="absolute inset-0 overflow-hidden pointer-events-none">
          <img
            src={activeImageUrl}
            alt="Underwater coral reef marine scene"
            loading="eager"
            decoding="async"
            onError={() => setImageLoadError(true)}
            style={{
              transform: animateScene
                ? `translate3d(${parallax.x}px, ${parallax.y}px, 0) scale(1.03)`
                : 'translate3d(0, 0, 0) scale(1)',
              transition: 'transform 0.35s cubic-bezier(0.22, 1, 0.36, 1)',
            }}
            className="w-full h-full object-cover object-center will-change-transform"
          />

          <div className="absolute inset-0 bg-gradient-to-r from-[#031422]/78 via-[#031422]/25 to-[#031422]/35" />
          <div className="absolute inset-0 bg-gradient-to-t from-[#031422]/85 via-transparent to-[#031422]/25" />

          {/* Slim Illustrative Detection Boxes */}
          {showDemoOverlays && (
            <div aria-hidden="true" className="absolute inset-0 pointer-events-none">
              {animateScene && (
                <motion.div
                  className="absolute left-0 right-0 h-px bg-gradient-to-r from-transparent via-[#00D5FF]/80 to-transparent opacity-60 will-change-transform"
                  animate={{ y: [20, 420, 20] }}
                  transition={{ duration: 8, repeat: Infinity, ease: 'easeInOut' }}
                />
              )}
              {!isMobile &&
                ILLUSTRATIVE_OVERLAYS.map((box) => (
                  <motion.div
                    key={box.id}
                    style={{
                      top: box.top,
                      left: box.left,
                      width: box.width,
                      height: box.height,
                      borderColor: box.accent,
                      borderWidth: '1px',
                    }}
                    initial={prefersReduced ? false : { opacity: 0, scale: 0.97 }}
                    animate={
                      prefersReduced
                        ? { opacity: 0.72 }
                        : { opacity: [0.35, 0.85, 0.45, 0.85], scale: 1 }
                    }
                    transition={{
                      duration: 4.5,
                      delay: box.delay,
                      repeat: prefersReduced ? 0 : Infinity,
                      repeatType: 'reverse',
                    }}
                    className="absolute rounded-md border"
                  >
                    <span
                      style={{ backgroundColor: '#031422cc', borderColor: `${box.accent}66`, color: box.accent }}
                      className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium border -translate-y-5 whitespace-nowrap"
                    >
                      {box.label} · Demo
                    </span>
                  </motion.div>
                ))}
            </div>
          )}
        </div>
      )}

      {/* Minimal Top Bar */}
      <div className="relative z-10 px-6 pt-5 flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#031422]/75 border border-[#00D5FF]/30 text-xs font-medium text-[#00D5FF]">
          <Scan className="w-3.5 h-3.5" />
          AquaVision AI
        </span>

        <div className="flex flex-wrap items-center gap-2">
          {activeImageUrl && (
            <button
              type="button"
              onClick={() => setShowDemoOverlays((v) => !v)}
              className="px-2.5 py-1 rounded-md bg-[#031422]/75 border border-[#00D5FF]/25 text-[11px] text-[#EAF6FF] hover:border-[#00D5FF] transition-colors cursor-pointer"
            >
              {showDemoOverlays ? 'Hide Demo Overlays' : 'Show Demo Overlays'}
            </button>
          )}
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-[#031422]/75 border text-[11px] ${
              modelStatus?.loaded
                ? 'border-[#35D07F]/35 text-[#35D07F]'
                : 'border-[#FFB547]/35 text-[#FFB547]'
            }`}
          >
            {modelStatus?.loaded ? <Activity className="w-3 h-3" /> : <AlertTriangle className="w-3 h-3" />}
            {modelStatus?.loaded
              ? `${modelStatus.supported_classes.length} Classes · ${modelStatus.device.toUpperCase()}`
              : 'Weights Needed'}
          </span>
        </div>
      </div>

      {/* Visual-First Bottom Overlay (Clean & Minimal Text) */}
      <div className="relative z-10 px-6 pb-7 pt-16 sm:px-8 flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div className="space-y-3 max-w-xl">
          <h1 className="text-3xl sm:text-5xl font-bold text-[#EAF6FF] tracking-tight leading-none">
            Underwater Intelligence
          </h1>
          <p className="text-sm text-[#CBE3F4]">
            Marine object detection, waste tracking, spatial heatmaps &amp; optical enhancement.
          </p>

          {!checkingAsset && !activeImageUrl && (
            <div className="rounded-xl border border-[#FFB547]/40 bg-[#031422]/85 p-3 flex flex-wrap items-center gap-2 text-xs text-[#9DB7C9]">
              <ImageOff className="w-4 h-4 text-[#FFB547]" />
              <span>Hero asset missing</span>
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="px-2.5 py-1 rounded-lg bg-[#00D5FF] text-[#061522] font-semibold inline-flex items-center gap-1 cursor-pointer"
              >
                <Upload className="w-3 h-3" /> Load Photo
              </button>
              <button
                type="button"
                onClick={() => void checkHeroAsset()}
                className="px-2.5 py-1 rounded-lg border border-[#075985] text-[#EAF6FF] inline-flex items-center gap-1 cursor-pointer"
              >
                <RefreshCw className="w-3 h-3" /> Retry
              </button>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={onStartDetection}
            className="px-5 py-2.5 rounded-xl bg-[#00D5FF] hover:bg-[#00E0B8] text-[#061522] font-semibold text-sm transition-colors inline-flex items-center gap-2 shadow-md cursor-pointer"
          >
            Start Detection
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    </section>
  );
};
