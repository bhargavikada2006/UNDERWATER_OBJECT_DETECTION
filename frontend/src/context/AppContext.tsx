import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';
import type { ModelStatusResponse, SettingsResponse, UserProfile } from '../types/api';
import { isSpeechSupported, speakText, stopSpeaking } from '../utils/speech';

export type NavPageId =
  | 'home'
  | 'aqua-awareness'
  | 'aquasafe-map'
  | 'image-detection'
  | 'video-detection'
  | 'image-enhancement'
  | 'lost-object-finder'
  | 'spatial-analysis'
  | 'pollution-monitoring'
  | 'image-comparison'
  | 'batch-processing'
  | 'history'
  | 'settings'
  | 'about';

interface AppContextValue {
  activePage: NavPageId;
  setActivePage: (page: NavPageId) => void;
  selectedRecordId: string | null;
  setSelectedRecordId: (id: string | null) => void;
  selectedBatchId: string | null;
  setSelectedBatchId: (id: string | null) => void;
  pendingDetectionFile: File | null;
  setPendingDetectionFile: (file: File | null) => void;
  modelStatus: ModelStatusResponse | null;
  settings: SettingsResponse | null;
  loadingStatus: boolean;
  downloadingWeights: boolean;
  autoReadAloud: boolean;
  setAutoReadAloud: (enabled: boolean) => void;
  speechRate: number;
  setSpeechRate: (rate: number) => void;
  isSpeaking: boolean;
  speechSupported: boolean;
  speakAnnouncement: (text: string) => void;
  stopAnnouncement: () => void;
  refreshModelAndSettings: () => Promise<void>;
  triggerWeightDownload: (modelKey?: string) => Promise<void>;
  currentUser: UserProfile | null;
  authLoading: boolean;
  authModalOpen: boolean;
  authModalMode: 'login' | 'register';
  openAuthModal: (mode?: 'login' | 'register') => void;
  closeAuthModal: () => void;
  loginUser: (email: string, password: string) => Promise<void>;
  registerUser: (fullName: string, email: string, password: string, role?: string) => Promise<void>;
  resetUserPassword: (email: string, newPassword: string) => Promise<void>;
  logoutUser: () => Promise<void>;
}

const AppContext = createContext<AppContextValue | null>(null);

const READ_ALOUD_KEY = 'aquavision.autoReadAloud';
const SPEECH_RATE_KEY = 'aquavision.speechRate';
const AUTH_TOKEN_KEY = 'aquavision.authToken';

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [activePage, setActivePage] = useState<NavPageId>('home');
  const [selectedRecordId, setSelectedRecordId] = useState<string | null>(null);
  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);
  const [pendingDetectionFile, setPendingDetectionFile] = useState<File | null>(null);
  const [modelStatus, setModelStatus] = useState<ModelStatusResponse | null>(null);
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [loadingStatus, setLoadingStatus] = useState<boolean>(true);
  const [downloadingWeights, setDownloadingWeights] = useState<boolean>(false);
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [authLoading, setAuthLoading] = useState<boolean>(true);
  const [authModalOpen, setAuthModalOpen] = useState<boolean>(false);
  const [authModalMode, setAuthModalMode] = useState<'login' | 'register'>('login');

  const [autoReadAloud, setAutoReadAloudState] = useState<boolean>(() => {
    try {
      const saved = window.localStorage.getItem(READ_ALOUD_KEY);
      return saved === null ? true : saved === 'true';
    } catch {
      return true;
    }
  });
  const [speechRate, setSpeechRateState] = useState<number>(() => {
    try {
      const saved = Number(window.localStorage.getItem(SPEECH_RATE_KEY));
      return Number.isFinite(saved) && saved >= 0.7 && saved <= 1.5 ? saved : 1.0;
    } catch {
      return 1.0;
    }
  });
  const [isSpeaking, setIsSpeaking] = useState<boolean>(false);
  const speechSupported = isSpeechSupported();

  const stopAnnouncement = useCallback(() => {
    stopSpeaking();
    setIsSpeaking(false);
  }, []);

  const setAutoReadAloud = useCallback((enabled: boolean) => {
    setAutoReadAloudState(enabled);
    try {
      window.localStorage.setItem(READ_ALOUD_KEY, String(enabled));
    } catch {
      // ignore storage restrictions
    }
    if (!enabled) {
      stopSpeaking();
      setIsSpeaking(false);
    }
  }, []);

  const setSpeechRate = useCallback((rate: number) => {
    const clamped = Math.min(1.5, Math.max(0.7, rate));
    setSpeechRateState(clamped);
    try {
      window.localStorage.setItem(SPEECH_RATE_KEY, String(clamped));
    } catch {
      // ignore storage restrictions
    }
  }, []);

  const speakAnnouncement = useCallback(
    (text: string) => {
      speakText(text, {
        rate: speechRate,
        onStart: () => setIsSpeaking(true),
        onEnd: () => setIsSpeaking(false),
      });
    },
    [speechRate],
  );

  useEffect(() => {
    return () => stopSpeaking();
  }, []);

  const refreshModelAndSettings = useCallback(async () => {
    setLoadingStatus(true);
    try {
      const [m, s] = await Promise.all([api.getModelStatus(), api.getSettings()]);
      setModelStatus(m);
      setSettings(s);
    } catch {
      // handled gracefully by page banners
    } finally {
      setLoadingStatus(false);
    }
  }, []);

  const triggerWeightDownload = useCallback(async (modelKey?: string) => {
    setDownloadingWeights(true);
    try {
      const updated = await api.downloadModelWeights(modelKey);
      setModelStatus(updated);
      const s = await api.getSettings();
      setSettings(s);
    } finally {
      setDownloadingWeights(false);
    }
  }, []);

  useEffect(() => {
    void refreshModelAndSettings();
  }, [refreshModelAndSettings]);

  useEffect(() => {
    let active = true;
    const restoreSession = async () => {
      try {
        const token = window.localStorage.getItem(AUTH_TOKEN_KEY);
        if (!token) return;
        const profile = await api.getMe(token);
        if (active) setCurrentUser(profile);
      } catch {
        try {
          window.localStorage.removeItem(AUTH_TOKEN_KEY);
        } catch {
          // ignore storage error
        }
      } finally {
        if (active) setAuthLoading(false);
      }
    };
    void restoreSession();
    return () => {
      active = false;
    };
  }, []);

  const openAuthModal = useCallback((mode: 'login' | 'register' = 'login') => {
    setAuthModalMode(mode);
    setAuthModalOpen(true);
  }, []);

  const closeAuthModal = useCallback(() => {
    setAuthModalOpen(false);
  }, []);

  const loginUser = useCallback(async (email: string, password: string) => {
    const res = await api.login({ email, password });
    try {
      window.localStorage.setItem(AUTH_TOKEN_KEY, res.access_token);
    } catch {
      // ignore storage error
    }
    setCurrentUser(res.user);
    setAuthModalOpen(false);
  }, []);

  const registerUser = useCallback(async (fullName: string, email: string, password: string, role?: string) => {
    const res = await api.register({ full_name: fullName, email, password, role });
    try {
      window.localStorage.setItem(AUTH_TOKEN_KEY, res.access_token);
    } catch {
      // ignore storage error
    }
    setCurrentUser(res.user);
    setAuthModalOpen(false);
  }, []);

  const resetUserPassword = useCallback(async (email: string, newPassword: string) => {
    const res = await api.resetPassword({ email, new_password: newPassword });
    try {
      window.localStorage.setItem(AUTH_TOKEN_KEY, res.access_token);
    } catch {
      // ignore storage error
    }
    setCurrentUser(res.user);
    setAuthModalOpen(false);
  }, []);

  const logoutUser = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // ignore offline logout failure
    }
    try {
      window.localStorage.removeItem(AUTH_TOKEN_KEY);
    } catch {
      // ignore storage error
    }
    setCurrentUser(null);
  }, []);

  useEffect(() => {
    if (!settings) return;
    document.documentElement.dataset.theme = settings.ui_theme || 'abyss';
    document.documentElement.dataset.reducedMotion =
      settings.reduced_motion || !settings.animations_enabled ? 'true' : 'false';
  }, [settings]);

  return (
    <AppContext.Provider
      value={{
        activePage,
        setActivePage,
        selectedRecordId,
        setSelectedRecordId,
        selectedBatchId,
        setSelectedBatchId,
        pendingDetectionFile,
        setPendingDetectionFile,
        modelStatus,
        settings,
        loadingStatus,
        downloadingWeights,
        autoReadAloud,
        setAutoReadAloud,
        speechRate,
        setSpeechRate,
        isSpeaking,
        speechSupported,
        speakAnnouncement,
        stopAnnouncement,
        refreshModelAndSettings,
        triggerWeightDownload,
        currentUser,
        authLoading,
        authModalOpen,
        authModalMode,
        openAuthModal,
        closeAuthModal,
        loginUser,
        registerUser,
        resetUserPassword,
        logoutUser,
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}
