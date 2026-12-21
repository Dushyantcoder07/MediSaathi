import { useId } from "react";

export function FormField({ label, error, hint, required, children, id }) {
  const generated = useId();
  const fieldId = id || generated;
  return (
    <div className="mb-4">
      <label htmlFor={fieldId} className="mb-1 block font-semibold">
        {label}
        {required ? <span aria-hidden="true"> *</span> : null}
      </label>
      {typeof children === "function" ? children(fieldId) : children}
      {hint ? <p className="mt-1 text-sm text-slate-700">{hint}</p> : null}
      {error ? (
        <p role="alert" className="mt-1 text-sm font-semibold text-red-800">
          {error}
        </p>
      ) : null}
    </div>
  );
}