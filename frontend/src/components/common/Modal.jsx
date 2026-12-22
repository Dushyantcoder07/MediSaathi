import { useEffect, useRef } from "react";
import { Button } from "./Button.jsx";

export function Modal({ open, title, onClose, children, closeLabel = "Close", actions }) {
  const dialogRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (event) => {
      if (event.key === "Escape") onClose?.();
    };
    document.addEventListener("keydown", onKeyDown);
    const previous = document.activeElement;
    const focusable = dialogRef.current?.querySelector(
      "button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])",
    );
    focusable?.focus();
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      previous?.focus?.();
    };
  }, [open, onClose]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="max-h-full w-full max-w-lg overflow-auto rounded bg-white p-6 shadow-xl"
      >
        <h2 className="mb-3 text-xl font-bold">{title}</h2>
        <div className="mb-4">{children}</div>
        <div className="flex flex-wrap justify-end gap-2">
          {actions}
          <Button variant="secondary" onClick={onClose}>
            {closeLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}