import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { t as translate } from "../i18n/index.js";
import { readStorage, writeStorage } from "../utils/storage.js";
import { useProfile } from "./ProfileContext.jsx";

const LanguageContext = createContext(null);
const storageKey = (profileId) => `medisaathi.language.${profileId ?? "default"}`;

function readStored(profileId) {
  try {
    const value = JSON.parse(readStorage(storageKey(profileId)) || "null");
    if (value && typeof value === "object") return value;
  } catch {
    // ignore malformed storage
  }
  return { interface: "en", instruction: "en" };
}

export function LanguageProvider({ children }) {
  const { profileId, profile } = useProfile();
  const [languages, setLanguages] = useState(() => readStored(profileId));

  useEffect(() => {
    const stored = readStored(profileId);
    if (profile?.instruction_language && !readStorage(storageKey(profileId))) {
      stored.instruction = profile.instruction_language;
    }
    if (profile?.interface_language && !readStorage(storageKey(profileId))) {
      stored.interface = profile.interface_language;
    }
    setLanguages(stored);
  }, [profileId, profile?.instruction_language, profile?.interface_language]);

  useEffect(() => {
    writeStorage(storageKey(profileId), JSON.stringify(languages));
    document.documentElement.lang = languages.interface === "hi" ? "hi" : "en";
  }, [languages, profileId]);

  const setInterface = useCallback((language) => {
    setLanguages((current) => ({ ...current, interface: language }));
  }, []);
  const setInstruction = useCallback((language) => {
    setLanguages((current) => ({ ...current, instruction: language }));
  }, []);

  const value = useMemo(
    () => ({
      language: languages.interface,
      instructionLanguage: languages.instruction,
      setInterface,
      setInstruction,
      t: (key, params) => translate(key, languages.interface, params),
      ti: (key, params) => translate(key, languages.instruction, params),
    }),
    [languages, setInterface, setInstruction],
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  if (context) return context;
  return {
    language: "en",
    instructionLanguage: "en",
    setInterface: () => {},
    setInstruction: () => {},
    t: (key, params) => translate(key, "en", params),
    ti: (key, params) => translate(key, "en", params),
  };
}

export { LanguageContext };