"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { Sidebar } from "./Sidebar";
import { Header } from "./Header";
import { api, getStoredToken } from "@/lib/api";

export type LanguageCode =
  | "en" | "te" | "hi" | "ta" | "kn" | "ml" | "bn" | "mr" | "gu" | "pa";

export const LANGUAGE_CODES: LanguageCode[] = [
  "en", "te", "hi", "ta", "kn", "ml", "bn", "mr", "gu", "pa",
];

export const LANGUAGES: Array<{ code: LanguageCode; label: string }> = [
  { code: "en", label: "English" },
  { code: "te", label: "తెలుగు (Telugu)" },
  { code: "hi", label: "हिन्दी (Hindi)" },
  { code: "ta", label: "தமிழ் (Tamil)" },
  { code: "kn", label: "ಕನ್ನಡ (Kannada)" },
  { code: "ml", label: "മലയാളം (Malayalam)" },
  { code: "bn", label: "বাংলা (Bengali)" },
  { code: "mr", label: "मराठी (Marathi)" },
  { code: "gu", label: "ગુજરાતી (Gujarati)" },
  { code: "pa", label: "ਪੰਜਾਬੀ (Punjabi)" },
];

const STORAGE_KEY = "policylens-language";

/** Step 14: current UI/results language, shared with all pages. */
export const LanguageContext = createContext<LanguageCode>("en");

export function useLanguage(): LanguageCode {
  return useContext(LanguageContext);
}

function isLanguageCode(value: string | null): value is LanguageCode {
  return value !== null && (LANGUAGE_CODES as string[]).includes(value);
}

export function AppLayout({ children }: { children: ReactNode }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [language, setLanguage] = useState<LanguageCode>("en");

  // Initial preference: saved backend value wins for signed-in users;
  // otherwise the locally stored choice. Never throws.
  useEffect(() => {
    let cancelled = false;
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      if (isLanguageCode(stored)) setLanguage(stored);
    } catch {
      /* storage unavailable */
    }
    if (getStoredToken() && api.getMe) {
      api
        .getMe()
        .then((me) => {
          if (!cancelled && me && isLanguageCode(me.preferredLanguage)) {
            setLanguage(me.preferredLanguage);
          }
        })
        .catch(() => undefined);
    }
    return () => {
      cancelled = true;
    };
  }, []);

  const handleLanguageChange = useCallback((code: LanguageCode) => {
    setLanguage(code);
    try {
      window.localStorage.setItem(STORAGE_KEY, code);
    } catch {
      /* storage unavailable */
    }
    // Persist to the account when signed in (backend-validated there).
    if (getStoredToken() && api.updateLanguage) {
      api.updateLanguage(code).catch(() => undefined);
    }
  }, []);

  return (
    <LanguageContext.Provider value={language}>
      <div className="app-layout">
        <Sidebar
          open={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
          language={language}
          onLanguageChange={handleLanguageChange}
        />
        <div className="main-area">
          <Header
            onMenuClick={() => setSidebarOpen(true)}
            language={language}
            onLanguageChange={handleLanguageChange}
          />
          <main className="content">{children}</main>
        </div>
      </div>
    </LanguageContext.Provider>
  );
}
