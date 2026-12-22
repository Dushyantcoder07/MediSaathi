import { forwardRef } from "react";

const VARIANTS = {
  primary: "bg-primary text-white hover:bg-blue-800",
  secondary: "bg-white text-ink border border-slate-400 hover:bg-slate-50",
  danger: "bg-red-800 text-white hover:bg-red-900",
  ghost: "bg-transparent text-primary hover:bg-blue-50",
};

export const Button = forwardRef(function Button(
  { variant = "primary", className = "", type = "button", children, ...props },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      className={`inline-flex min-h-control min-w-control items-center justify-center gap-2 rounded px-4 py-2 text-base font-semibold disabled:cursor-not-allowed disabled:opacity-60 ${VARIANTS[variant]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
});