import React, { useState } from 'react';
import {
  Columns2,
  History,
  Home,
  Image as ImageIcon,
  Info,
  Layers,
  LogIn,
  LogOut,
  Map as MapIcon,
  MapPin,
  Menu,
  Search,
  Settings,
  ShieldAlert,
  Sparkles,
  Trash2,
  UserCheck,
  UserPlus,
  Video,
  Volume2,
  VolumeX,
  Waves,
  X,
} from 'lucide-react';
import { type NavPageId, useApp } from '../../context/AppContext';
import { AuthModal } from '../auth/AuthModal';
import { AmbientOceanBackground } from '../visual/AmbientOceanBackground';

export interface NavItem {
  id: NavPageId;
  label: string;
  icon: React.ReactNode;
  section: string;
}

export const NAV_ITEMS: NavItem[] = [
  { id: 'home', label: 'Home', icon: <Home className="w-4 h-4" />, section: 'Overview' },
  { id: 'image-detection', label: 'Image Detection', icon: <ImageIcon className="w-4 h-4" />, section: 'Detection' },
  { id: 'video-detection', label: 'Video Detection', icon: <Video className="w-4 h-4" />, section: 'Detection' },
  { id: 'batch-processing', label: 'Batch Processing', icon: <Layers className="w-4 h-4" />, section: 'Detection' },
  { id: 'image-enhancement', label: 'Image Enhancement', icon: <Sparkles className="w-4 h-4" />, section: 'Analysis' },
  { id: 'lost-object-finder', label: 'Lost Object Finder', icon: <Search className="w-4 h-4 text-[#00E0B8]" />, section: 'Analysis' },
  { id: 'spatial-analysis', label: 'Spatial Analysis', icon: <MapPin className="w-4 h-4" />, section: 'Analysis' },
  { id: 'pollution-monitoring', label: 'Pollution Monitoring', icon: <Trash2 className="w-4 h-4" />, section: 'Analysis' },
  { id: 'image-comparison', label: 'Image Comparison', icon: <Columns2 className="w-4 h-4" />, section: 'Analysis' },
  { id: 'history', label: 'Detection History', icon: <History className="w-4 h-4" />, section: 'Intelligence' },
  { id: 'aqua-awareness', label: 'AquaAwareness', icon: <ShieldAlert className="w-4 h-4 text-[#FF5C68]" />, section: 'Awareness' },
  { id: 'aquasafe-map', label: 'AquaSafe Map', icon: <MapIcon className="w-4 h-4 text-[#00E0B8]" />, section: 'Awareness' },
  { id: 'settings', label: 'Settings', icon: <Settings className="w-4 h-4" />, section: 'System' },
  { id: 'about', label: 'About', icon: <Info className="w-4 h-4" />, section: 'System' },
];

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const {
    activePage,
    setActivePage,
    modelStatus,
    autoReadAloud,
    setAutoReadAloud,
    isSpeaking,
    speechSupported,
    stopAnnouncement,
    currentUser,
    authLoading,
    openAuthModal,
    logoutUser,
  } = useApp();
  const [mobileOpen, setMobileOpen] = useState(false);

  const sections = ['Overview', 'Detection', 'Analysis', 'Intelligence', 'Awareness', 'System'];

  const renderNavContent = () => (
    <div className="flex flex-col h-full">
      <button
        type="button"
        onClick={() => {
          setActivePage('home');
          setMobileOpen(false);
        }}
        className="w-full px-4 py-4 border-b border-[#075985]/40 flex items-center gap-3 text-left hover:bg-[#082A40]/60 transition-colors cursor-pointer"
        aria-label="AquaVision AI Home"
      >
        <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-[#00D5FF] to-[#00E0B8] flex items-center justify-center text-[#061522] shadow-md shrink-0">
          <Waves className="w-5 h-5" />
        </div>
        <div>
          <div className="font-bold text-sm tracking-wide text-[#EAF6FF]">AQUAVISION AI</div>
          <div className="text-[11px] text-[#9DB7C9]">Underwater Neural Vision</div>
        </div>
      </button>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5" aria-label="Primary Navigation">
        {sections.map((section) => (
          <div key={section}>
            <div className="px-2.5 mb-1.5 text-[10px] font-semibold uppercase tracking-widest text-[#9DB7C9]/70">
              {section}
            </div>
            <div className="space-y-0.5">
              {NAV_ITEMS.filter((item) => item.section === section).map((item) => {
                const isActive = activePage === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      setActivePage(item.id);
                      setMobileOpen(false);
                    }}
                    className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm transition-colors cursor-pointer ${
                      isActive
                        ? 'bg-[#00D5FF]/15 text-[#00D5FF] border border-[#00D5FF]/35 font-medium'
                        : 'text-[#9DB7C9] hover:text-[#EAF6FF] hover:bg-[#082A40]/70 border border-transparent'
                    }`}
                  >
                    {item.icon}
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="relative p-3 border-t border-[#00D5FF]/15 text-xs overflow-hidden">
        {/* Fine glowing coral / kelp silhouettes matching oceanic HUD styling */}
        <svg
          aria-hidden="true"
          viewBox="0 0 220 90"
          className="pointer-events-none absolute -bottom-1 left-0 w-full h-24 opacity-35"
        >
          <path
            d="M14,90 C16,66 10,50 18,30 M16,60 C24,52 28,44 26,34 M34,90 C32,68 42,54 38,36 M54,90 C52,74 48,62 56,48 M54,68 C62,62 66,54 64,46"
            fill="none"
            stroke="#00D5FF"
            strokeWidth="1.1"
            strokeLinecap="round"
          />
          <path
            d="M172,90 C176,68 168,54 176,34 M174,62 C184,56 188,46 186,38 M194,90 C190,72 200,56 196,42"
            fill="none"
            stroke="#00E0B8"
            strokeWidth="1"
            strokeLinecap="round"
          />
        </svg>

        <div className="relative z-10 glass-subtle rounded-xl p-2.5 space-y-2">
          {currentUser ? (
            <>
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-full bg-gradient-to-br from-[#00D5FF] to-[#00E0B8] text-[#041220] font-bold text-xs flex items-center justify-center shrink-0">
                  {currentUser.full_name.slice(0, 2).toUpperCase()}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-semibold text-[#EAF6FF] truncate flex items-center gap-1">
                    <span className="truncate">{currentUser.full_name}</span>
                    <UserCheck className="w-3 h-3 text-[#35D07F] shrink-0" />
                  </div>
                  <div className="text-[11px] text-[#9DB7C9] truncate">{currentUser.role}</div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  void logoutUser();
                }}
                className="w-full py-1.5 px-2.5 rounded-lg border border-[#075985]/60 bg-[#041220]/70 hover:bg-[#082A40] text-[#9DB7C9] hover:text-[#EAF6FF] text-[11px] font-medium flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5" />
                Sign Out
              </button>
            </>
          ) : (
            <>
              <div className="flex items-center justify-between">
                <span className="text-[#9DB7C9] font-medium">Account</span>
                <span className="text-[11px] text-[#00D5FF] font-medium">
                  {authLoading ? 'Checking...' : 'Guest Mode'}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    openAuthModal('login');
                    setMobileOpen(false);
                  }}
                  className="flex-1 py-1.5 px-2.5 rounded-lg bg-[#00D5FF]/15 hover:bg-[#00D5FF]/25 border border-[#00D5FF]/40 text-[#00D5FF] text-[11px] font-semibold flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
                >
                  <LogIn className="w-3.5 h-3.5" />
                  Login
                </button>
                <button
                  type="button"
                  onClick={() => {
                    openAuthModal('register');
                    setMobileOpen(false);
                  }}
                  title="Create Account"
                  className="py-1.5 px-2 rounded-lg bg-[#082A40]/70 hover:bg-[#082A40] border border-[#075985]/60 text-[#9DB7C9] hover:text-[#EAF6FF] text-[11px] flex items-center justify-center transition-colors cursor-pointer"
                >
                  <UserPlus className="w-3.5 h-3.5" />
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <div className="relative min-h-screen flex bg-[var(--bg-abyss)] text-[#EAF6FF]">
      <AmbientOceanBackground />

      {/* Desktop Sidebar */}
      <aside className="relative z-20 hidden lg:block w-64 shrink-0 border-r border-[#00D5FF]/15 bg-[#031322]/55 backdrop-blur-md sticky top-0 h-screen">
        {renderNavContent()}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-68 bg-[#061522] border-r border-[#075985]/50 h-full relative z-10">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute top-3 right-3 p-1.5 rounded-lg text-[#9DB7C9] hover:text-[#EAF6FF]"
              aria-label="Close navigation"
            >
              <X className="w-5 h-5" />
            </button>
            {renderNavContent()}
          </div>
          <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content Area */}
      <div className="relative z-10 flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 h-14 border-b border-[#00D5FF]/15 bg-[#031322]/48 backdrop-blur-md px-4 sm:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-[#075985]/50 text-[#EAF6FF]"
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <button
              type="button"
              onClick={() => setActivePage('home')}
              className="lg:hidden inline-flex items-center gap-1.5 text-xs font-bold tracking-wide text-[#00D5FF] cursor-pointer"
            >
              <Waves className="w-4 h-4" />
              AQUAVISION
            </button>
            <div className="text-sm text-[#9DB7C9]">
              <span className="text-[#EAF6FF] font-medium">
                {NAV_ITEMS.find((i) => i.id === activePage)?.label ?? 'AquaVision AI'}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            {speechSupported && (
              <button
                type="button"
                onClick={() => {
                  if (isSpeaking) stopAnnouncement();
                  else setAutoReadAloud(!autoReadAloud);
                }}
                title={
                  isSpeaking
                    ? 'Stop speaking now'
                    : autoReadAloud
                      ? 'Auto read-aloud after detection is ON (click to mute)'
                      : 'Auto read-aloud is OFF (click to enable)'
                }
                className={`px-2.5 py-1 rounded-full text-xs border flex items-center gap-1.5 cursor-pointer transition-colors ${
                  isSpeaking
                    ? 'bg-[#00D5FF]/20 border-[#00D5FF]/60 text-[#00D5FF] animate-pulse'
                    : autoReadAloud
                      ? 'bg-[#00E0B8]/10 border-[#00E0B8]/35 text-[#00E0B8]'
                      : 'bg-[#082A40]/60 border-[#075985]/60 text-[#9DB7C9]'
                }`}
              >
                {autoReadAloud ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
                <span className="hidden sm:inline">
                  {isSpeaking ? 'Speaking · Stop' : autoReadAloud ? 'Voice On' : 'Voice Off'}
                </span>
              </button>
            )}

            <button
              onClick={() => setActivePage('settings')}
              className={`px-3 py-1 rounded-full text-xs border flex items-center gap-1.5 cursor-pointer transition-colors ${
                modelStatus?.loaded
                  ? 'bg-[#35D07F]/10 border-[#35D07F]/40 text-[#35D07F]'
                  : 'bg-[#FFB547]/10 border-[#FFB547]/40 text-[#FFB547]'
              }`}
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  modelStatus?.loaded ? 'bg-[#35D07F]' : 'bg-[#FFB547]'
                }`}
              />
              {modelStatus?.loaded
                ? `${modelStatus.supported_classes.length} Classes · ${modelStatus.device.toUpperCase()}`
                : 'Model Weights Needed'}
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">{children}</main>
      </div>
      <AuthModal />
    </div>
  );
};
