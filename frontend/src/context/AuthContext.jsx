import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { authService } from '../services/auth.service';
const AuthContext = createContext({
    session: null,
    loading: true,
    refresh: async () => { },
    setSessionData: () => { },
    logout: async () => { },
});
export const useAuth = () => useContext(AuthContext);
export const AuthProvider = ({ children }) => {
    const [session, setSession] = useState(null);
    const [loading, setLoading] = useState(true);
    const refresh = useCallback(async () => {
        try {
            const data = await authService.me();
            setSession(data);
        }
        catch {
            setSession(null);
        }
        finally {
            setLoading(false);
        }
    }, []);
    useEffect(() => {
        void refresh();
    }, [refresh]);
    const logout = useCallback(async () => {
        try {
            await authService.logout();
        }
        finally {
            setSession(null);
        }
    }, []);
    return (<AuthContext.Provider value={{ session, loading, refresh, setSessionData: setSession, logout }}>
      {children}
    </AuthContext.Provider>);
};
