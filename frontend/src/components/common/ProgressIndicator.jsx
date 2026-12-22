export function ProgressIndicator({ label = "Loading…" }) {
  return (
    <p role="status" aria-live="polite" className="inline-flex items-center gap-2">
      <span
        aria-hidden="true"
        className="h-5 w-5 animate-spin rounded-full border-2 border-primary border-t-transparent"
      />
      {label}
    </p>
  );
}