export function Card({ title, children, className = "" }) {
  return (
    <section className={`rounded border border-slate-300 bg-white p-4 shadow-sm ${className}`}>
      {title ? <h2 className="mb-3 text-xl font-bold">{title}</h2> : null}
      {children}
    </section>
  );
}

export function StatCard({ label, value }) {
  return (
    <div className="rounded border border-slate-300 bg-white p-4 text-center shadow-sm">
      <p className="text-3xl font-bold text-primary">{value}</p>
      <p className="mt-1 font-semibold">{label}</p>
    </div>
  );
}