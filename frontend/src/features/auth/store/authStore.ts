/** @fileoverview Zustand auth slice — a UI-only cache of the resolved user. The bearer token in
 * localStorage (see @/shared/api/token) is the source of truth for the session; reset() clears both. */
import { create } from 'zustand';
import { clearToken } from '@/shared/api/token';
import type { User } from '../schemas/auth';

interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  setUser: (user: User | null) => void;
  reset: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  isAuthenticated: false,
  setUser: (user) => set({ user, isAuthenticated: user !== null }),
  reset: () => {
    clearToken();
    set({ user: null, isAuthenticated: false });
  },
}));
