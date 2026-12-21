// localStorage can be unavailable (private mode, SSR, test DOMs). Never let it crash the UI.
export function readStorage(key) {
  try {
    return globalThis.localStorage?.getItem(key) ?? null;
  } catch {
    return null;
  }
}

export function writeStorage(key, value) {
  try {
    globalThis.localStorage?.setItem(key, value);
  } catch {
    // ignore
  }
}

export function removeStorage(key) {
  try {
    globalThis.localStorage?.removeItem(key);
  } catch {
    // ignore
  }
}