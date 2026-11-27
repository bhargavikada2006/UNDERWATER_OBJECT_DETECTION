import React, { useEffect, useState } from 'react';
import { Eye, EyeOff, KeyRound, Lock, LogIn, Mail, ShieldCheck, User, UserPlus, X } from 'lucide-react';
import { useApp } from '../../context/AppContext';

export const AuthModal: React.FC = () => {
  const { authModalOpen, authModalMode, closeAuthModal, loginUser, registerUser, resetUserPassword } = useApp();
  const [mode, setMode] = useState<'login' | 'register' | 'reset'>(authModalMode);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [role, setRole] = useState('Marine Researcher');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authModalOpen) {
      setMode(authModalMode);
      setError(null);
      setShowPassword(false);
    }
  }, [authModalOpen, authModalMode]);

  if (!authModalOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await loginUser(email, password);
      } else if (mode === 'register') {
        await registerUser(fullName, email, password, role);
      } else {
        await resetUserPassword(email, password);
      }
      setPassword('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#020B13]/80 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
    >
      <div className="relative w-full max-w-md rounded-2xl border border-[#00D5FF]/30 bg-[#061829] shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#00D5FF]/15 bg-[#041220]">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[#00D5FF]/15 border border-[#00D5FF]/35 flex items-center justify-center text-[#00D5FF]">
              <ShieldCheck className="w-4 h-4" />
            </div>
            <div>
              <h2 id="auth-modal-title" className="text-sm font-semibold text-[#EAF6FF]">
                {mode === 'login'
                  ? 'Sign In to AquaVision AI'
                  : mode === 'register'
                    ? 'Create Operator Account'
                    : 'Reset Account Password'}
              </h2>
              <p className="text-[11px] text-[#9DB7C9]">Marine Vision &amp; Recovery Workspace</p>
            </div>
          </div>
          <button
            type="button"
            onClick={closeAuthModal}
            aria-label="Close login modal"
            className="p-1.5 rounded-lg text-[#9DB7C9] hover:text-[#EAF6FF] hover:bg-[#082A40] transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="grid grid-cols-2 gap-1.5 p-1 rounded-xl bg-[#041220] border border-[#075985]/40">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setError(null);
              }}
              className={`py-2 rounded-lg text-xs font-medium flex items-center justify-center gap-1.5 transition-colors cursor-pointer ${
                mode === 'login'
                  ? 'bg-[#00D5FF]/20 text-[#00D5FF] border border-[#00D5FF]/40'
                  : 'text-[#9DB7C9] hover:text-[#EAF6FF]'
              }`}
            >
              <LogIn className="w-3.5 h-3.5" />
              Login
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setError(null);
              }}
              className={`py-2 rounded-lg text-xs font-medium flex items-center justify-center gap-1.5 transition-colors cursor-pointer ${
                mode === 'register'
                  ? 'bg-[#00D5FF]/20 text-[#00D5FF] border border-[#00D5FF]/40'
                  : 'text-[#9DB7C9] hover:text-[#EAF6FF]'
              }`}
            >
              <UserPlus className="w-3.5 h-3.5" />
              Register
            </button>
          </div>

          {error && (
            <div className="rounded-xl border border-[#FF5C68]/40 bg-[#FF5C68]/10 px-3 py-2 text-xs text-[#FF8A93] space-y-1.5">
              <div>{error}</div>
              {mode === 'login' && error.toLowerCase().includes('no account') && (
                <button
                  type="button"
                  onClick={() => {
                    setMode('register');
                    setError(null);
                  }}
                  className="text-[11px] font-semibold text-[#00D5FF] hover:underline cursor-pointer"
                >
                  Create account with this email →
                </button>
              )}
              {mode === 'login' && error.toLowerCase().includes('incorrect password') && (
                <button
                  type="button"
                  onClick={() => {
                    setMode('reset');
                    setPassword('');
                    setError(null);
                  }}
                  className="text-[11px] font-semibold text-[#00D5FF] hover:underline cursor-pointer"
                >
                  Forgot password? Reset it now →
                </button>
              )}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3">
            {mode === 'register' && (
              <>
                <div className="space-y-1">
                  <label className="text-xs text-[#9DB7C9] block">Full Name</label>
                  <div className="relative">
                    <User className="w-4 h-4 text-[#9DB7C9] absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      required
                      minLength={2}
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Dr. Ananya Rao"
                      className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#041220] border border-[#075985]/50 text-sm text-[#EAF6FF] placeholder-[#9DB7C9]/50 focus:outline-none focus:border-[#00D5FF]"
                    />
                  </div>
                </div>

                <div className="space-y-1">
                  <label className="text-xs text-[#9DB7C9] block">Role</label>
                  <select
                    value={role}
                    onChange={(e) => setRole(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-[#041220] border border-[#075985]/50 text-sm text-[#EAF6FF] focus:outline-none focus:border-[#00D5FF]"
                  >
                    <option value="Marine Researcher">Marine Researcher</option>
                    <option value="ROV Operator">ROV Operator</option>
                    <option value="Rescue & Recovery Diver">Rescue &amp; Recovery Diver</option>
                    <option value="Environmental Analyst">Environmental Analyst</option>
                  </select>
                </div>
              </>
            )}

            <div className="space-y-1">
              <label className="text-xs text-[#9DB7C9] block">Email</label>
              <div className="relative">
                <Mail className="w-4 h-4 text-[#9DB7C9] absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="operator@aquavision.ai"
                  className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#041220] border border-[#075985]/50 text-sm text-[#EAF6FF] placeholder-[#9DB7C9]/50 focus:outline-none focus:border-[#00D5FF]"
                />
              </div>
            </div>

            <div className="space-y-1">
              <div className="flex items-center justify-between">
                <label className="text-xs text-[#9DB7C9] block">
                  {mode === 'reset' ? 'New Password' : 'Password'}
                </label>
                {mode === 'login' && (
                  <button
                    type="button"
                    onClick={() => {
                      setMode('reset');
                      setPassword('');
                      setError(null);
                    }}
                    className="text-[11px] text-[#00D5FF] hover:underline cursor-pointer"
                  >
                    Forgot password?
                  </button>
                )}
              </div>
              <div className="relative">
                {mode === 'reset' ? (
                  <KeyRound className="w-4 h-4 text-[#9DB7C9] absolute left-3 top-1/2 -translate-y-1/2" />
                ) : (
                  <Lock className="w-4 h-4 text-[#9DB7C9] absolute left-3 top-1/2 -translate-y-1/2" />
                )}
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 6 characters"
                  className="w-full pl-9 pr-9 py-2 rounded-xl bg-[#041220] border border-[#075985]/50 text-sm text-[#EAF6FF] placeholder-[#9DB7C9]/50 focus:outline-none focus:border-[#00D5FF]"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-[#9DB7C9] hover:text-[#EAF6FF] cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-xl bg-gradient-to-r from-[#00D5FF] to-[#00E0B8] text-[#041220] text-sm font-semibold hover:opacity-95 disabled:opacity-60 transition-opacity cursor-pointer"
            >
              {submitting
                ? mode === 'login'
                  ? 'Signing In...'
                  : mode === 'register'
                    ? 'Creating Account...'
                    : 'Updating Password...'
                : mode === 'login'
                  ? 'Sign In'
                  : mode === 'register'
                    ? 'Create Account'
                    : 'Save New Password & Sign In'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
