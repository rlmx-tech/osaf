import { useState } from "react";
import { NavLink } from "react-router-dom";
import { useAuth } from "../../api/useAuth";

const publicLinks = [
  { to: "/", label: "Map" },
  { to: "/database", label: "Database" },
  { to: "/news", label: "News" },
  { to: "/stats", label: "Statistics" },
  { to: "/about", label: "About" },
];

const YOUTUBE_URL = "https://www.youtube.com/@OpenSourceAttackFile";

const navLinkClass = ({ isActive }) =>
  `text-sm px-3 py-1.5 rounded-lg font-medium transition-all ${
    isActive
      ? "bg-ocean-elevated text-white border border-ocean-border shadow-sm"
      : "text-slate-400 border border-transparent hover:text-white hover:bg-ocean-panel/80"
  }`;

function OSAFEmblem() {
  return (
    <svg
      className="h-7 w-7 flex-shrink-0"
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
    >
      <rect
        width="32"
        height="32"
        rx="7"
        fill="#0f1b2e"
        stroke="#1e3352"
        strokeWidth="1.5"
      />
      <path
        d="M10 21.5 C12.5 16 16.5 10.5 22 7.5 C20.4 12.2 20 17 21.5 21.5 Z"
        fill="#e74c3c"
      />
      <rect x="6" y="21.5" width="20" height="2.4" rx="1.2" fill="#60a5fa" />
    </svg>
  );
}

export default function Header() {
  const { isAuthenticated, isAdmin, user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);

  const closeMenu = () => setMenuOpen(false);

  const links = (
    <>
      {publicLinks.map((link) => (
        <NavLink key={link.to} to={link.to} onClick={closeMenu} className={navLinkClass}>
          {link.label}
        </NavLink>
      ))}

      {isAuthenticated && (
        <NavLink to="/submit" onClick={closeMenu} className={navLinkClass}>
          Submit
        </NavLink>
      )}

      {isAdmin && (
        <NavLink
          to="/admin"
          onClick={closeMenu}
          className={({ isActive }) =>
            `${navLinkClass({ isActive })} ${isActive ? "" : "text-amber-400/90"}`
          }
        >
          Admin
        </NavLink>
      )}
    </>
  );

  return (
    <header className="relative z-[2000] flex-shrink-0 border-b border-ocean-border bg-ocean-abyss/95 backdrop-blur-md">
      <div className="h-[2px] w-full bg-gradient-to-r from-[#e74c3c] via-[#60a5fa] to-[#2dd4bf]" />
      <div className="flex h-14 items-center justify-between gap-3 px-4">
        <NavLink to="/" onClick={closeMenu} className="group flex min-w-0 items-center gap-2.5">
          <OSAFEmblem />
          <div className="flex min-w-0 items-baseline gap-2">
            <span className="text-lg font-extrabold tracking-tight text-white">OSAF</span>
            <span className="hidden truncate text-[11px] font-medium uppercase tracking-[0.14em] text-ocean-cyan/80 sm:inline">
              Open Shark Attack File
            </span>
          </div>
        </NavLink>

        <nav className="hidden items-center gap-1 md:flex" aria-label="Primary navigation">
          {links}
          <a
            href={YOUTUBE_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="ml-1 inline-flex items-center gap-1.5 rounded-lg border border-ocean-border/80 bg-ocean-panel/70 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition-colors hover:border-[#e74c3c]/70 hover:text-white"
            title="OSAF on YouTube"
          >
            <svg className="h-3.5 w-3.5 text-[#e74c3c]" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M23.5 6.2a3 3 0 0 0-2.1-2.1C19.5 3.6 12 3.6 12 3.6s-7.5 0-9.4.5A3 3 0 0 0 .5 6.2 31.4 31.4 0 0 0 0 12a31.4 31.4 0 0 0 .5 5.8 3 3 0 0 0 2.1 2.1c1.9.5 9.4.5 9.4.5s7.5 0 9.4-.5a3 3 0 0 0 2.1-2.1A31.4 31.4 0 0 0 24 12a31.4 31.4 0 0 0-.5-5.8zM9.6 15.6V8.4l6.3 3.6-6.3 3.6z" />
            </svg>
            <span>YouTube</span>
          </a>
          <span className="mx-1.5 h-5 w-px bg-ocean-border" />
          {isAuthenticated ? (
            <div className="flex items-center gap-2">
              <span className="max-w-36 truncate font-mono text-xs text-slate-400">{user.username}</span>
              <button
                onClick={logout}
                className="rounded-lg px-2.5 py-1.5 text-xs text-slate-400 transition-colors hover:bg-ocean-panel hover:text-white"
              >
                Sign out
              </button>
            </div>
          ) : (
            <NavLink to="/login" className={navLinkClass}>Sign in</NavLink>
          )}
        </nav>

        <button
          type="button"
          onClick={() => setMenuOpen((open) => !open)}
          className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-ocean-border bg-ocean-panel text-slate-300 hover:bg-ocean-elevated hover:text-white md:hidden"
          aria-expanded={menuOpen}
          aria-controls="mobile-navigation"
          aria-label={menuOpen ? "Close navigation" : "Open navigation"}
        >
          {menuOpen ? (
            <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true">
              <path strokeLinecap="round" strokeWidth="2" d="M6 6l12 12M18 6 6 18" />
            </svg>
          ) : (
            <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true">
              <path strokeLinecap="round" strokeWidth="2" d="M4 7h16M4 12h16M4 17h16" />
            </svg>
          )}
        </button>
      </div>

      {menuOpen && (
        <nav
          id="mobile-navigation"
          className="absolute inset-x-0 top-full grid grid-cols-2 gap-1.5 border-b border-ocean-border bg-ocean-abyss/98 p-3 shadow-2xl backdrop-blur-md md:hidden"
          aria-label="Mobile navigation"
        >
          {links}
          <a
            href={YOUTUBE_URL}
            target="_blank"
            rel="noopener noreferrer"
            onClick={closeMenu}
            className="inline-flex items-center gap-1.5 rounded-lg border border-ocean-border/80 bg-ocean-panel px-3 py-1.5 text-sm font-medium text-slate-300 hover:text-white"
          >
            <span className="h-2 w-2 rounded-full bg-[#e74c3c]" />
            YouTube
          </a>
          <div className="col-span-2 mt-1 border-t border-ocean-border pt-2">
            {isAuthenticated ? (
              <div className="flex items-center justify-between gap-3 px-2">
                <span className="truncate font-mono text-xs text-slate-400">Signed in as {user.username}</span>
                <button
                  onClick={() => {
                    closeMenu();
                    logout();
                  }}
                  className="rounded-lg px-3 py-2 text-sm text-slate-300 hover:bg-ocean-panel"
                >
                  Sign out
                </button>
              </div>
            ) : (
              <NavLink to="/login" onClick={closeMenu} className={navLinkClass}>Sign in</NavLink>
            )}
          </div>
        </nav>
      )}
    </header>
  );
}
