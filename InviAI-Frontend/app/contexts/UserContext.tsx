// User Context - Manages user state and authentication
'use client';

import React, { createContext, useContext, useState, useEffect, useRef, ReactNode } from 'react';
import { User, Portfolio } from '@/app/lib/mockData';
import { getUser, getPortfolios, isDemoSession } from '@/app/lib/api';
import { usePolling } from '@/app/lib/usePolling';

// How often holdings are re-fetched while the app is open
const PORTFOLIO_REFRESH_MS = 60_000;

interface UserContextType {
  user: User | null;
  portfolios: Portfolio[];
  isLoading: boolean;
  /** True when showing sample data (logged out or demo login) */
  isDemo: boolean;
  error: string | null;
  refreshUser: () => Promise<void>;
  refreshPortfolios: () => Promise<void>;
}

const UserContext = createContext<UserContextType | undefined>(undefined);

interface UserProviderProps {
  children: ReactNode;
}

export const UserProvider: React.FC<UserProviderProps> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [portfolios, setPortfolios] = useState<Portfolio[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [isDemo, setIsDemo] = useState(true);
  // The login the data on screen belongs to
  const sessionToken = useRef<string | null>(null);

  const messageOf = (err: unknown, fallback: string) =>
    err instanceof Error && err.message ? err.message : fallback;

  // Fetch user data; returns the error message (or null) so callers can combine results
  const fetchUser = async (): Promise<string | null> => {
    try {
      setUser(await getUser());
      return null;
    } catch (err) {
      console.error('Error fetching user:', err);
      return messageOf(err, 'Failed to load your account');
    }
  };

  // Fetch portfolios. On failure keep whatever was already shown.
  const fetchPortfolios = async (): Promise<string | null> => {
    const token = localStorage.getItem('auth_token');
    try {
      const data = await getPortfolios();
      // Drop the answer if someone else signed in while it was loading
      if (localStorage.getItem('auth_token') === token) setPortfolios(data);
      return null;
    } catch (err) {
      console.error('Error fetching portfolios:', err);
      return messageOf(err, 'Failed to load your portfolios');
    }
  };

  // Initial data fetch and refetch when auth token changes
  useEffect(() => {
    const initializeData = async () => {
      setIsLoading(true);
      setIsDemo(isDemoSession());
      sessionToken.current = localStorage.getItem('auth_token');
      // The signed-in user changed: never carry over the previous user's
      // (or demo mode's) portfolios if the new fetch fails
      setPortfolios([]);
      const errors = await Promise.all([fetchUser(), fetchPortfolios()]);
      setError(errors.find(Boolean) ?? null);
      setIsLoading(false);
    };

    // Check if we're in the browser and have access to localStorage
    if (typeof window !== 'undefined') {
      initializeData();
      
      // Listen for auth changes to refetch user data
      const handleAuthChange = () => {
        initializeData();
      };
      
      window.addEventListener('auth-changed', handleAuthChange);
      return () => window.removeEventListener('auth-changed', handleAuthChange);
    }
  }, []);

  // Keep prices current while the app is open
  usePolling(async () => {
    const token = localStorage.getItem('auth_token');
    // Signed out or session expired: stop here, or getPortfolios() would return
    // demo holdings in place of the user's own
    if (isLoading || !token || token !== sessionToken.current) return;
    const errors = await Promise.all([user ? null : fetchUser(), fetchPortfolios()]);
    if (token === sessionToken.current) setError(errors.find(Boolean) ?? null);
  }, PORTFOLIO_REFRESH_MS);

  // Refresh functions
  const refreshUser = async () => {
    setIsLoading(true);
    setError(await fetchUser());
    setIsLoading(false);
  };

  // Refetch in the background so the page doesn't flash a full-screen spinner
  const refreshPortfolios = async () => {
    setError(await fetchPortfolios());
  };

  const value: UserContextType = {
    user,
    portfolios,
    isLoading,
    isDemo,
    error,
    refreshUser,
    refreshPortfolios
  };

  return <UserContext.Provider value={value}>{children}</UserContext.Provider>;
};

// Custom hook to use the UserContext
export const useUser = (): UserContextType => {
  const context = useContext(UserContext);
  if (context === undefined) {
    throw new Error('useUser must be used within a UserProvider');
  }
  return context;
};
