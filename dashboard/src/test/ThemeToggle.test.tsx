import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ThemeToggle } from '../components/ThemeToggle';

function mockMatchMedia(prefersDark: boolean) {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: query === '(prefers-color-scheme: dark)' ? prefersDark : false,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
}

describe('ThemeToggle', () => {
  let meta: HTMLMetaElement;

  beforeEach(() => {
    window.localStorage.clear();
    document.head.innerHTML = '';
    meta = document.createElement('meta');
    meta.name = 'color-scheme';
    meta.content = 'light dark';
    document.head.appendChild(meta);
  });

  it('overrides dark system preference to light and reverts back to system default', () => {
    mockMatchMedia(true);
    render(<ThemeToggle />);

    const button = screen.getByTitle('Toggle dark and light mode');

    // First click: switch from dark (system) to light override
    fireEvent.click(button);
    expect(meta.content).toBe('light');
    expect(window.localStorage.getItem('color-scheme')).toBe('light');

    // Second click: switch back to dark (matches system), so remove override
    fireEvent.click(button);
    expect(meta.content).toBe('light dark');
    expect(window.localStorage.getItem('color-scheme')).toBeNull();
  });

  it('overrides light system preference to dark and reverts back to system default', () => {
    mockMatchMedia(false);
    render(<ThemeToggle />);

    const button = screen.getByTitle('Toggle dark and light mode');

    fireEvent.click(button);
    expect(meta.content).toBe('dark');
    expect(window.localStorage.getItem('color-scheme')).toBe('dark');

    fireEvent.click(button);
    expect(meta.content).toBe('light dark');
    expect(window.localStorage.getItem('color-scheme')).toBeNull();
  });

  it('syncs color scheme when storage changes in another tab', () => {
    mockMatchMedia(true);
    render(<ThemeToggle />);

    window.localStorage.setItem('color-scheme', 'light');
    window.dispatchEvent(new StorageEvent('storage', { key: 'color-scheme', newValue: 'light' }));
    expect(meta.content).toBe('light');

    window.localStorage.removeItem('color-scheme');
    window.dispatchEvent(new StorageEvent('storage', { key: 'color-scheme', newValue: null }));
    expect(meta.content).toBe('light dark');
  });
});
