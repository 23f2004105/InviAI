// Investor profile saved in the browser (risk tolerance, horizon, budget).
// Used by Settings, the AI advisor and the optimizer.

export const INVESTOR_PROFILE_KEY = 'enviai_investor_profile';
const LEGACY_KEY = 'inviai_investor_profile'; // before the Envi AI rename

/** Raw saved profile JSON; moves a profile saved under the old key to the new one. */
export function readInvestorProfileRaw(): string | null {
  if (typeof window === 'undefined') return null;
  const current = localStorage.getItem(INVESTOR_PROFILE_KEY);
  if (current) return current;
  const legacy = localStorage.getItem(LEGACY_KEY);
  if (legacy) {
    localStorage.setItem(INVESTOR_PROFILE_KEY, legacy);
    localStorage.removeItem(LEGACY_KEY);
  }
  return legacy;
}
