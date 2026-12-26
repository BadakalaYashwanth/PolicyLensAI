"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { getStoredToken } from "@/lib/api";
import {
  ShieldCheck,
  PlusCircle,
  LayoutDashboard,
  FolderOpen,
  History,
  Globe,
  Settings,
  LifeBuoy,
  FileText,
  X,
} from "lucide-react";
import { LANGUAGES, type LanguageCode } from "./AppLayout";
import { t } from "@/lib/i18n";

interface SidebarProps {
  open: boolean;
  onClose: () => void;
  language: LanguageCode;
  onLanguageChange: (lang: LanguageCode) => void;
}

const NAV_ITEMS: Array<{ href: string; key: "dashboard" | "my_policies" | "analysis_history"; icon: typeof LayoutDashboard; exact: boolean }> = [
  { href: "/", key: "dashboard", icon: LayoutDashboard, exact: true },
  { href: "/policies", key: "my_policies", icon: FolderOpen, exact: false },
  { href: "/history", key: "analysis_history", icon: History, exact: false },
];

export function Sidebar({ open, onClose, language, onLanguageChange }: SidebarProps) {
  const pathname = usePathname();
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    setSignedIn(Boolean(getStoredToken()));
  }, [pathname]);

  const isActive = (href: string, exact: boolean) =>
    exact ? pathname === href : pathname.startsWith(href);

  return (
    <>
      {open && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Close navigation menu"
          onClick={onClose}
        />
      )}
      <div className={`sidebar${open ? " open" : ""}`}>
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <ShieldCheck size={22} />
          </span>
          <span>
            <span className="brand-name">PolicyLens AI</span>
            <br />
            <span className="brand-tag">Insurance, explained simply</span>
          </span>
          <button
            type="button"
            className="icon-btn"
            style={{ marginLeft: "auto", display: open ? "flex" : "none" }}
            onClick={onClose}
            aria-label="Close navigation menu"
          >
            <X size={18} />
          </button>
        </div>

        <Link href="/" className="btn btn-primary new-analysis-btn" onClick={onClose}>
          <PlusCircle size={18} aria-hidden="true" />
          {t(language, "new_analysis")}
        </Link>

        <nav className="nav" aria-label="Main navigation">
          {NAV_ITEMS.map(({ href, key, icon: Icon, exact }) => (
            <Link
              key={href}
              href={href}
              className={`nav-link${isActive(href, exact) ? " active" : ""}`}
              aria-current={isActive(href, exact) ? "page" : undefined}
              onClick={onClose}
            >
              <Icon size={19} aria-hidden="true" />
              {t(language, key)}
            </Link>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div>
            <label htmlFor="sidebar-language" className="field-label">
              <Globe size={14} aria-hidden="true" /> {t(language, "report_language")}
            </label>
            <select
              id="sidebar-language"
              className="select"
              value={language}
              onChange={(e) => onLanguageChange(e.target.value as LanguageCode)}
            >
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
            <p style={{ fontSize: "0.75rem", color: "var(--text-secondary)", margin: "6px 0 0" }}>
              {t(language, "language_note")}
            </p>
          </div>

          <nav className="nav" aria-label="Support navigation">
            <span className="nav-link" aria-disabled="true" title="Available after deployment setup">
              <Settings size={18} aria-hidden="true" /> {t(language, "settings")}
            </span>
            <span className="nav-link" aria-disabled="true" title="Available after deployment setup">
              <LifeBuoy size={18} aria-hidden="true" /> {t(language, "help_support")}
            </span>
            <Link href="/privacy" className="nav-link" onClick={onClose}>
              <ShieldCheck size={18} aria-hidden="true" /> Privacy Policy
            </Link>
            <Link href="/terms" className="nav-link" onClick={onClose}>
              <FileText size={18} aria-hidden="true" /> Terms of Use
            </Link>
          </nav>

          <div className="profile-row">
            <span className="avatar" aria-hidden="true">{signedIn ? "✓" : "G"}</span>
            <span>
              {signedIn ? (
                <>
                  <span style={{ display: "block", fontWeight: 600, fontSize: "0.92rem" }}>{t(language, "signed_in")}</span>
                  <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                    {t(language, "private_note")}
                  </span>
                </>
              ) : (
                <Link href="/login" onClick={onClose} style={{ fontWeight: 600, fontSize: "0.92rem" }}>
                  Sign in / Create account
                  <span style={{ display: "block", fontWeight: 400, fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                    Required to upload your own documents
                  </span>
                </Link>
              )}
            </span>
          </div>
        </div>
      </div>
    </>
  );
}
