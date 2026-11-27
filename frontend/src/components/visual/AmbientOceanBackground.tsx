import React, { useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { useApp } from '../../context/AppContext';

const AMBIENT_BUBBLES = [
  { id: 'ab1', left: '9%', size: 4, duration: 15, delay: 0.4 },
  { id: 'ab2', left: '21%', size: 6, duration: 19, delay: 2.2 },
  { id: 'ab3', left: '34%', size: 4, duration: 14, delay: 4.5 },
  { id: 'ab4', left: '47%', size: 5, duration: 18, delay: 1.1 },
  { id: 'ab5', left: '61%', size: 7, duration: 21, delay: 3.6 },
  { id: 'ab6', left: '72%', size: 4, duration: 16, delay: 0.8 },
  { id: 'ab7', left: '84%', size: 5, duration: 17, delay: 5.0 },
  { id: 'ab8', left: '93%', size: 6, duration: 20, delay: 2.9 },
];

const PLANKTON_NODES = [
  { id: 'pn1', top: '14%', left: '24%', dx: 24, dy: -14, duration: 13 },
  { id: 'pn2', top: '26%', left: '66%', dx: -20, dy: 12, duration: 16 },
  { id: 'pn3', top: '42%', left: '36%', dx: 18, dy: 16, duration: 15 },
  { id: 'pn4', top: '56%', left: '82%', dx: -24, dy: -10, duration: 17 },
  { id: 'pn5', top: '72%', left: '16%', dx: 20, dy: -14, duration: 14 },
  { id: 'pn6', top: '82%', left: '54%', dx: -18, dy: 10, duration: 18 },
];

/**
 * Full-bleed fixed underwater ocean scene covering the entire viewport across Home
 * and all sub-pages, layered with thin light ripples, shafts, and floating micro-bubbles.
 */
export const AmbientOceanBackground: React.FC = () => {
  const osReduced = useReducedMotion();
  const { settings } = useApp();
  const reduced = Boolean(osReduced || settings?.reduced_motion);
  const [bgFailed, setBgFailed] = useState(false);

  return (
    <div
      aria-hidden="true"
      className="fixed inset-0 z-0 pointer-events-none overflow-hidden select-none"
      style={{ backgroundColor: 'var(--bg-abyss)' }}
    >
      {/* Full-Page Underwater Photography Layer */}
      {!bgFailed && (
        <motion.img
          src="/assets/underwater-hero-scene.jpg"
          alt=""
          onError={() => setBgFailed(true)}
          animate={reduced ? undefined : { scale: [1.02, 1.055, 1.02] }}
          transition={{ duration: 24, repeat: Infinity, ease: 'easeInOut' }}
          className="absolute inset-0 w-full h-full object-cover object-center opacity-55 will-change-transform"
        />
      )}

      {/* Balanced Translucent Ocean Scrim so full background stays visible while text stays sharp */}
      <div
        className="absolute inset-0"
        style={{
          backgroundImage:
            'linear-gradient(180deg, rgba(4, 24, 42, 0.56) 0%, rgba(4, 20, 36, 0.64) 45%, rgba(3, 14, 26, 0.78) 100%), radial-gradient(ellipse 68% 34% at 60% 0%, rgba(0, 213, 255, 0.16), transparent 72%)',
        }}
      />

      {/* Fine Animated Ocean Surface Ripples along Top Horizon */}
      <div className="absolute top-0 left-0 right-0 h-28 opacity-40 overflow-hidden">
        <motion.svg
          viewBox="0 0 1440 120"
          preserveAspectRatio="none"
          className="w-[200%] h-full will-change-transform"
          animate={reduced ? undefined : { x: ['0%', '-50%'] }}
          transition={{ duration: 24, repeat: Infinity, ease: 'linear' }}
        >
          <path
            d="M0,26 Q180,44 360,26 T720,26 T1080,26 T1440,26 T1800,26 T2160,26 T2520,26 T2880,26"
            fill="none"
            stroke="rgba(56, 219, 255, 0.38)"
            strokeWidth="0.9"
          />
          <path
            d="M0,48 Q180,32 360,48 T720,48 T1080,48 T1440,48 T1800,48 T2160,48 T2520,48 T2880,48"
            fill="none"
            stroke="rgba(0, 224, 184, 0.22)"
            strokeWidth="0.7"
          />
        </motion.svg>
      </div>

      {/* Slender Sunburst Volumetric Light Rays */}
      <motion.div
        className="absolute -top-20 left-[22%] w-[24vw] h-[110vh] opacity-18 origin-top will-change-transform"
        style={{
          background:
            'linear-gradient(180deg, rgba(56, 219, 255, 0.22) 0%, rgba(0, 224, 184, 0.04) 55%, transparent 88%)',
          clipPath: 'polygon(40% 0%, 60% 0%, 88% 100%, 12% 100%)',
          filter: 'blur(22px)',
        }}
        animate={reduced ? undefined : { rotate: [-3.5, 4, -3.5], opacity: [0.14, 0.24, 0.14] }}
        transition={{ duration: 15, repeat: Infinity, ease: 'easeInOut' }}
      />

      {/* Micro-Bubbles & Bioluminescent Plankton */}
      {!reduced && (
        <>
          {AMBIENT_BUBBLES.map((b) => (
            <motion.span
              key={b.id}
              style={{ left: b.left, width: b.size, height: b.size, borderWidth: '0.75px' }}
              className="absolute -bottom-6 rounded-full border-[#00D5FF]/35 bg-[#00D5FF]/5 will-change-transform"
              animate={{ y: ['0vh', '-110vh'], opacity: [0, 0.5, 0.3, 0] }}
              transition={{ duration: b.duration, repeat: Infinity, delay: b.delay, ease: 'linear' }}
            />
          ))}

          {PLANKTON_NODES.map((p) => (
            <motion.span
              key={p.id}
              style={{ top: p.top, left: p.left }}
              className="absolute w-1 h-1 rounded-full bg-[#00E0B8]/40 shadow-[0_0_6px_rgba(0,224,184,0.38)] will-change-transform"
              animate={{ x: [0, p.dx, 0], y: [0, p.dy, 0], opacity: [0.16, 0.52, 0.16] }}
              transition={{ duration: p.duration, repeat: Infinity, ease: 'easeInOut' }}
            />
          ))}
        </>
      )}
    </div>
  );
};
