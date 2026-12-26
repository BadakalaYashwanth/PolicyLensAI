import { AlertTriangle } from "lucide-react";
import { useLanguage } from "@/components/layout/AppLayout";
import { t } from "@/lib/i18n";
import type { Finding } from "@/lib/types";
import { FindingCard } from "./FindingCard";

interface ConsSectionProps {
  cons: Finding[];
  documentId?: string;
}

export function ConsSection({ cons, documentId }: ConsSectionProps) {
  const language = useLanguage();
  return (
    <section aria-labelledby="cons-heading">
      <h2 id="cons-heading" className="section-title" style={{ marginTop: 28 }}>
        <AlertTriangle size={22} aria-hidden="true" style={{ verticalAlign: "text-bottom", marginRight: 8, color: "var(--warning)" }} />
        {t(language, "cons_heading")}
      </h2>
      <p className="section-desc">Restrictions and limitations found in your document, each with its source.</p>
      {cons.length === 0 ? (
        <p className="empty-state">No limitations were found in the uploaded document.</p>
      ) : (
        cons.map((finding) => <FindingCard key={finding.id} finding={finding} documentId={documentId} />)
      )}
    </section>
  );
}
