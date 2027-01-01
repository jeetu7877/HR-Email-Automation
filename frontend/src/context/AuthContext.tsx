import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { authService } from '../services/auth.service';
import type { SessionPayload } from '../types';

interface AuthCtx {
  session: SessionPayload | null;
  loading: boolean;
  refresh: () => Promise<void>;
  setSessionData: (s: SessionPayload | null) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthCtx>({
  session: null,
  loading: true,
  refresh: async () => {},
  setSessionData: () => {},
  logout: async () => {},
});

export const useAuth = () => useContext(AuthContext);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [session, setSession] = useState<SessionPayload | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const data = await authService.me();
      setSession(data);
    } catch {
      setSession(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const logout = useCallback(async () => {
    try {
      await authService.logout();
    } finally {
      setSession(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ session, loading, refresh, setSessionData: setSession, logout }}>
      {children}
    </AuthContext.Provider>
  );
};
