import { useQuery } from "@tanstack/react-query";
import { getPrescription } from "../api/prescriptions.js";

const ACTIVE = new Set(["uploaded", "reading_text", "extracting"]);

export function usePrescriptionStatus(prescriptionId, enabled = true) {
  return useQuery({
    queryKey: ["prescription", prescriptionId],
    queryFn: () => getPrescription(prescriptionId),
    enabled: Boolean(prescriptionId) && enabled,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && ACTIVE.has(status) ? 2000 : false;
    },
  });
}