"use client";

import { Menu } from "lucide-react";
import { LANGUAGES, type LanguageCode } from "./AppLayout";
import { t } from "@/lib/i18n";

interface HeaderProps {
  onMenuClick: () => void;
  language: LanguageCode;
  onLanguageChange: (lang: LanguageCode) => void;
}

export function Header({ onMenuClick, language, onLanguageChange }: HeaderProps) {
  return (
    <header className="header">
      <button
        type="button"
        className="icon-btn menu-button"
        onClick={onMenuClick}
        aria-label="Open navigation menu"
      >
        <Menu size={20} />
      </button>
      <div>
        <h1>PolicyLens AI</h1>
        <p className="subtitle">{t(language, "subtitle")}</p>
      </div>
      <div className="header-spacer" />
      <label htmlFor="header-language" className="sr-only">
        Select language
      </label>
      <select
        id="header-language"
        className="language-select"
        value={language}
        onChange={(e) => onLanguageChange(e.target.value as LanguageCode)}
        aria-label="Select language"
      >
        {LANGUAGES.map((l) => (
          <option key={l.code} value={l.code}>
            {l.label}
          </option>
        ))}
      </select>
      <span className="avatar" aria-hidden="true" title="Guest — sign-in arrives with the backend (Step 3)">
        G
      </span>
    </header>
  );
}
