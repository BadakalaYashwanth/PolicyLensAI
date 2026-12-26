import { ThumbsUp } from "lucide-react";
import { useLanguage } from "@/components/layout/AppLayout";
import { t } from "@/lib/i18n";
import type { Finding } from "@/lib/types";
import { FindingCard } from "./FindingCard";

interface ProsSectionProps {
  pros: Finding[];
  documentId?: string;
}

export function ProsSection({ pros, documentId }: ProsSectionProps) {
  const language = useLanguage();
  return (
    <section aria-labelledby="pros-heading">
      <h2 id="pros-heading" className="section-title" style={{ marginTop: 28 }}>
        <ThumbsUp size={22} aria-hidden="true" style={{ verticalAlign: "text-bottom", marginRight: 8, color: "var(--success)" }} />
        {t(language, "pros_heading")}
      </h2>
      <p className="section-desc">Benefits found in your document, each with its source.</p>
      {pros.length === 0 ? (
        <p className="empty-state">No benefits were found in the uploaded document.</p>
      ) : (
        pros.map((finding) => <FindingCard key={finding.id} finding={finding} documentId={documentId} />)
      )}
    </section>
  );
}
