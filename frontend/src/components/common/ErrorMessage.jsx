import { useLanguage } from "../../context/LanguageContext.jsx";

export function errorMessage(error, t) {
  if (!error) return "";
  const key = `error.${error.code}`;
  return t(key) || error.message || t("common.serviceError");
}

export function ErrorMessage({ error }) {
  const { t } = useLanguage();
  if (!error) return null;
  return (
    <div role="alert" className="rounded border border-red-700 bg-red-50 p-3 text-red-900">
      <p>{errorMessage(error, t)}</p>
      {error.fields?.length ? (
        <ul className="mt-2 list-disc pl-6">
          {error.fields.map((field) => (
            <li key={`${field.field}-${field.message}`}>
              <span className="font-semibold">{field.field}:</span> {field.message}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}