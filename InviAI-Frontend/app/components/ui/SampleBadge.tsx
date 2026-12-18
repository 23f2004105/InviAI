// Marks built-in sample prices, shown when live prices can't be fetched
import React from 'react';

export const SampleBadge: React.FC = () => (
  <span
    title="Live prices are unavailable right now, so these are built-in sample values"
    className="inline-block px-1.5 py-0.5 rounded text-xs font-medium whitespace-nowrap bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-200"
  >
    Sample data
  </span>
);
