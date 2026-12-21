import en from "./en.json";
import hi from "./hi.json";

const DICTIONARIES = { en, hi };
export const INTERFACE_LANGUAGES = ["en", "hi"];
export const INSTRUCTION_LANGUAGES = ["en", "hi", "mwr"];

function lookup(dictionary, key) {
  if (!dictionary) return undefined;
  if (Object.prototype.hasOwnProperty.call(dictionary, key)) return dictionary[key];
  return key.split(".").reduce(
    (value, part) => (value && typeof value === "object" ? value[part] : undefined),
    dictionary,
  );
}

export function interpolate(template, params = {}) {
  return String(template).replace(/\{([^}]+)\}/g, (match, name) =>
    params[name] === undefined || params[name] === null ? match : String(params[name]),
  );
}

/**
 * Translate a key. Hindi falls back to English; a key missing in both returns an
 * empty string, never the raw key (Requirement 18.4).
 *
 * Signatures: t(key, language, params) or t(key, params, language).
 */
export function t(key, language = "en", params = {}) {
  if (typeof language === "object" && language !== null) {
    [params, language] = [language, typeof params === "string" ? params : "en"];
  }
  const order = language === "mwr" ? ["mwr", "hi", "en"] : [language, "en"];
  for (const code of order) {
    const value = lookup(DICTIONARIES[code], key);
    if (typeof value === "string") return interpolate(value, params);
  }
  return "";
}

export function languageName(code, lang = "en") {
  return t(`language.${code}`, lang);
}

export { en, hi };