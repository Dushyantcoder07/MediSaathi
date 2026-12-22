import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getProfile } from "../api/profiles.js";
import { readStorage, removeStorage, writeStorage } from "../utils/storage.js";

const ProfileContext = createContext(null);
const STORAGE_KEY = "medisaathi.profileId";

export function ProfileProvider({ children }) {
  const [profileId, setProfileIdState] = useState(() => {
    const stored = readStorage(STORAGE_KEY);
    return stored ? Number(stored) : null;
  });

  const setProfileId = (id) => {
    setProfileIdState(id);
    if (id === null || id === undefined) removeStorage(STORAGE_KEY);
    else writeStorage(STORAGE_KEY, String(id));
  };

  const query = useQuery({
    queryKey: ["profile", profileId],
    queryFn: () => getProfile(profileId),
    enabled: profileId !== null && profileId !== undefined,
    retry: false,
  });

  useEffect(() => {
    if (query.error?.status === 404) setProfileId(null);
  }, [query.error]);

  const value = useMemo(
    () => ({
      profileId,
      setProfileId,
      profile: query.data ?? null,
      isLoading: query.isLoading,
      error: query.error ?? null,
    }),
    [profileId, query.data, query.isLoading, query.error],
  );

  return <ProfileContext.Provider value={value}>{children}</ProfileContext.Provider>;
}

export function useProfile() {
  const context = useContext(ProfileContext);
  if (context) return context;
  return {
    profileId: null,
    setProfileId: () => {},
    profile: null,
    isLoading: false,
    error: null,
  };
}

export { ProfileContext };