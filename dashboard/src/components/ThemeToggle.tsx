import React, { useEffect } from 'react';
import { Moon, Sun } from 'lucide-react';

const STORAGE_KEY = 'color-scheme';

function getSchemeMeta(): HTMLMetaElement | null {
  if (typeof document === 'undefined') return null;
  return document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]');
}

function getStoredScheme(): 'light' | 'dark' | null {
  try {
    const val = window.localStorage.getItem(STORAGE_KEY);
    return val === 'light' || val === 'dark' ? val : null;
  } catch {
    return null;
  }
}

function getSystemScheme(): 'light' | 'dark' {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return 'dark';
  }
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function getRenderedScheme(): 'light' | 'dark' {
  const metaContent = getSchemeMeta()?.content;
  if (metaContent === 'light' || metaContent === 'dark') {
    return metaContent;
  }
  return getSystemScheme();
}

function applyScheme(value: 'light' | 'dark' | null): void {
  const meta = getSchemeMeta();
  if (meta) {
    meta.content = value ?? 'light dark';
  }
}

export const ThemeToggle: React.FC = () => {
  useEffect(() => {
    const handleStorage = (event: StorageEvent) => {
      if (event.key === STORAGE_KEY) {
        applyScheme(getStoredScheme());
      }
    };

    window.addEventListener('storage', handleStorage);
    return () => window.removeEventListener('storage', handleStorage);
  }, []);

  const handleToggle = () => {
    const systemScheme = getSystemScheme();
    const target = getRenderedScheme() === 'dark' ? 'light' : 'dark';

    if (target === systemScheme) {
      try {
        window.localStorage.removeItem(STORAGE_KEY);
      } catch {
        // Still apply the theme even if persistence is blocked
      }
      applyScheme(null);
    } else {
      try {
        window.localStorage.setItem(STORAGE_KEY, target);
      } catch {
        // Still apply the theme even if persistence is blocked
      }
      applyScheme(target);
    }
  };

  return (
    <button
      type="button"
      onClick={handleToggle}
      className="theme-toggle-btn inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-cyber-800 hover:bg-cyber-700 text-slate-200 hover:text-white border border-cyber-700 text-xs font-semibold transition-colors"
      title="Toggle dark and light mode"
    >
      <span className="theme-option-light items-center gap-1.5">
        <Sun className="w-4 h-4 text-amber-400" aria-hidden="true" />
        <span>Light</span>
        <span className="sr-only">Switch to light mode</span>
      </span>
      <span className="theme-option-dark items-center gap-1.5">
        <Moon className="w-4 h-4 text-cyan-600" aria-hidden="true" />
        <span>Dark</span>
        <span className="sr-only">Switch to dark mode</span>
      </span>
    </button>
  );
};
