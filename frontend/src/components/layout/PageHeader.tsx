import React from 'react';
import { useApp } from '../../context/AppContext';
import { FEATURE_BY_ID } from '../../data/features';

export const PageHeader: React.FC<{
  title: string;
  subtitle: string;
  badge?: string;
  actions?: React.ReactNode;
}> = ({ title, subtitle, badge, actions }) => {
  const { activePage } = useApp();
  const feature = FEATURE_BY_ID[activePage];

  return (
    <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-6">
      <div className="flex items-center gap-3.5 min-w-0">
        {feature && (
          <div className="hidden sm:block relative w-24 h-14 rounded-xl overflow-hidden border border-[#00D5FF]/25 bg-[#031422] shrink-0 shadow-sm">
            <img
              src={feature.image}
              alt={feature.title}
              onError={(e) => {
                (e.currentTarget as HTMLImageElement).src = '/assets/underwater-hero-scene.jpg';
              }}
              className="w-full h-full object-cover"
            />
            <div className="absolute inset-0 bg-gradient-to-t from-[#031422]/60 to-transparent" />
          </div>
        )}
        <div className="min-w-0">
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="text-2xl font-bold tracking-tight text-[#EAF6FF]">{title}</h1>
            {badge && (
              <span className="px-2.5 py-0.5 text-[11px] font-medium rounded-full bg-[#00D5FF]/15 text-[#00D5FF] border border-[#00D5FF]/30">
                {badge}
              </span>
            )}
          </div>
          <p className="text-sm text-[#9DB7C9] mt-0.5">{subtitle}</p>
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
};
