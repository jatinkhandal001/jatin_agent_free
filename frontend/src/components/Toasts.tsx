import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { useOmni } from "../state/OmniContext";

export function Toasts() {
  const { toasts, dismissToast } = useOmni();
  return (
    <div className="toasts" role="status" aria-live="polite">
      {toasts.map((t) => (
        <div className={`toast ${t.level}`} key={t.id}>
          {t.level === "error" ? <AlertCircle size={16} /> : t.level === "success" ? <CheckCircle2 size={16} /> : <Info size={16} />}
          <span>{t.text}</span>
          <button className="icon-button small" onClick={() => dismissToast(t.id)} aria-label="Dismiss"><X size={14} /></button>
        </div>
      ))}
    </div>
  );
}
