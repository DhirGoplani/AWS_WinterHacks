import {
  BarChart3,
  Compass,
  Info,
  MapPin,
  Menu,
  Moon,
  Sun,
  Wind,
  X,
} from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { useTheme } from '../context/ThemeContext';

const NAV_ITEMS = [
  { to: '/', label: 'Discover', icon: Compass, end: true },
  { to: '/explore', label: 'Explore Grounds', icon: MapPin, end: false },
  { to: '/air-quality', label: 'Air Quality', icon: Wind, end: false },
  { to: '/analytics', label: 'Analytics', icon: BarChart3, end: false },
  { to: '/about', label: 'About', icon: Info, end: false },
];

export function Layout({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const { theme, toggleTheme } = useTheme();

  const isGroundDetail = location.pathname.startsWith('/grounds/');

  return (
    <div className="min-h-screen flex flex-col text-[var(--text-main)] relative overflow-x-hidden">
      {/* Subtle paper-grain & fine editorial grid */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 cp-paper-texture -z-20"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-x-0 top-0 h-[440px] cp-editorial-grid opacity-75 -z-10"
        style={{
          maskImage: 'linear-gradient(to bottom, rgba(0,0,0,0.55), transparent)',
          WebkitMaskImage: 'linear-gradient(to bottom, rgba(0,0,0,0.55), transparent)',
        }}
      />

      {/* Delicate topographic contour lines in background */}
      <svg
        aria-hidden="true"
        viewBox="0 0 640 360"
        fill="none"
        className="pointer-events-none fixed right-0 top-14 w-[540px] h-[300px] opacity-[0.09] text-[var(--accent-sage)] -z-10"
      >
        <path d="M120 -10C210 60 285 45 390 110C485 170 555 135 650 185" stroke="currentColor" strokeWidth="1" />
        <path d="M175 -10C260 45 330 35 430 92C515 140 575 118 650 155" stroke="currentColor" strokeWidth="0.9" />
        <path d="M240 -10C315 32 375 28 470 76C545 115 595 98 650 125" stroke="currentColor" strokeWidth="0.8" />
        <path d="M60 -10C155 82 235 68 350 135C455 196 530 162 650 220" stroke="currentColor" strokeWidth="0.8" />
      </svg>

      {/* Theme-Adaptive Editorial Header */}
      <header className="sticky top-0 z-40 border-b border-[var(--border-subtle)] bg-[var(--header-bg)]/95 backdrop-blur-md transition-colors duration-200">
        <div className="mx-auto flex h-17 max-w-[1440px] items-center justify-between px-5 sm:px-8 lg:px-12">
          <div className="flex items-center gap-8">
            <Link
              to="/"
              className="group flex items-center gap-3 focus:outline-none"
              onClick={() => setMobileOpen(false)}
            >
              {/* Delicate Editorial Botanical & Clean-Air Line Emblem */}
              <svg
                viewBox="0 0 32 32"
                fill="none"
                className="h-8 w-8 shrink-0 text-[var(--text-heading)] transition-transform duration-200 group-hover:scale-[1.04]"
                aria-hidden="true"
              >
                <path
                  d="M16 27V14"
                  stroke="currentColor"
                  strokeWidth="1.4"
                  strokeLinecap="round"
                />
                <path
                  d="M16 18C11.2 18 7.5 14.3 7.5 9.5C12.3 9.5 16 13.2 16 18Z"
                  stroke="currentColor"
                  strokeWidth="1.4"
                  strokeLinejoin="round"
                />
                <path
                  d="M16 14.5C16 9.5 19.8 5.5 24.8 5.5C24.8 10.5 21 14.5 16 14.5Z"
                  stroke="currentColor"
                  strokeWidth="1.4"
                  strokeLinejoin="round"
                />
                <path
                  d="M7 23.5C10.5 22.2 13.2 22.2 16 23.5C18.8 24.8 21.5 24.8 25 23.5"
                  stroke="var(--accent-terracotta)"
                  strokeWidth="1.35"
                  strokeLinecap="round"
                />
              </svg>

              <div className="flex flex-col leading-none">
                <span className="font-editorial text-[26px] sm:text-[28px] tracking-[-0.02em] text-[var(--text-heading)]">
                  ClearPlay
                </span>
                <span className="mt-0.5 text-[10px] font-medium uppercase tracking-[0.18em] text-[var(--text-secondary)]">
                  Clear Air Window
                </span>
              </div>
            </Link>

            <nav
              className="hidden md:flex items-center gap-1.5 border-l border-[var(--border-subtle)] pl-6"
              aria-label="Primary"
            >
              {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  className={({ isActive }) =>
                    `inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-[14.5px] font-medium tracking-[0.005em] transition-colors duration-150 ${
                      isActive || (to === '/explore' && isGroundDetail)
                        ? 'bg-[var(--bg-sage)] text-[var(--text-heading)] shadow-2xs ring-1 ring-[var(--border-subtle)]'
                        : 'text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]/70 hover:text-[var(--text-main)]'
                    }`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0 opacity-85" aria-hidden="true" />
                  <span>{label}</span>
                </NavLink>
              ))}
              {isGroundDetail && (
                <span className="ml-1 inline-flex items-center rounded-md border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2 py-0.5 text-xs font-medium text-[var(--text-main)]">
                  Ground Details
                </span>
              )}
            </nav>
          </div>

          <div className="flex items-center gap-3">
            {/* Editorial Theme Switcher */}
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === 'light' ? 'Dark' : 'Light'} theme`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-1.5 text-[13px] font-medium text-[var(--text-main)] hover:border-[var(--border-strong)] transition-colors cursor-pointer"
            >
              {theme === 'light' ? (
                <>
                  <Sun className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" aria-hidden="true" />
                  <span>Light</span>
                </>
              ) : (
                <>
                  <Moon className="h-3.5 w-3.5 text-[var(--accent-terracotta)]" aria-hidden="true" />
                  <span>Dark</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => setMobileOpen((v) => !v)}
              aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={mobileOpen}
              className="inline-flex md:hidden items-center justify-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] p-2 text-[var(--text-main)] cursor-pointer"
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>

        {mobileOpen && (
          <nav
            className="md:hidden border-t border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-4 py-3 space-y-1"
            aria-label="Mobile navigation"
          >
            {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-[var(--bg-card)] text-[var(--text-heading)] border border-[var(--border-subtle)]'
                      : 'text-[var(--text-secondary)] hover:text-[var(--text-main)]'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{label}</span>
              </NavLink>
            ))}
            <div className="mt-2 pt-2 border-t border-[var(--border-subtle)] flex items-center justify-end px-3 text-xs text-[var(--text-secondary)]">
              <button
                type="button"
                onClick={toggleTheme}
                className="inline-flex items-center gap-1.5 font-medium text-[var(--text-main)] cursor-pointer"
              >
                {theme === 'light' ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
                {theme === 'light' ? 'Light' : 'Dark'}
              </button>
            </div>
          </nav>
        )}
      </header>

      <main className="flex-1 mx-auto w-full max-w-[1440px] px-5 py-8 sm:px-8 lg:px-12 cp-fade-in">
        {children}
      </main>

      <footer className="border-t border-[var(--border-subtle)] bg-[var(--bg-secondary)] py-6 text-[var(--text-secondary)] transition-colors duration-200">
        <div className="mx-auto flex max-w-[1440px] flex-col sm:flex-row items-start sm:items-center justify-between gap-2 px-5 sm:px-8 lg:px-12 text-xs">
          <span>
            <span className="font-editorial text-sm font-medium text-[var(--text-heading)]">
              ClearPlay
            </span>
            <span className="ml-2">
              — Transparent environmental evidence for cricket practice planning.
            </span>
          </span>
          <span>
            Current observations do not guarantee conditions throughout a session.
          </span>
        </div>
      </footer>
    </div>
  );
}
