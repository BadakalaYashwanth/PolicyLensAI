import type { PolicyOverviewInfo } from "@/lib/types";

const NOT_FOUND = "Not found in the uploaded document.";

interface PolicyOverviewProps {
  overview: PolicyOverviewInfo;
}

export function PolicyOverview({ overview }: PolicyOverviewProps) {
  const rows: Array<{ label: string; value: string | null }> = [
    { label: "Insurance provider", value: overview.insurer },
    { label: "Policy name", value: overview.policyName },
    { label: "Policy type", value: overview.policyType },
    { label: "Sum insured", value: overview.sumInsured },
    { label: "Premium", value: overview.premium },
    { label: "Policy period", value: overview.policyPeriod },
    { label: "Waiting periods", value: overview.waitingPeriods },
    { label: "Co-payment", value: overview.copayment },
    { label: "Important conditions", value: overview.importantConditions },
  ];

  return (
    <section className="card" aria-labelledby="overview-heading">
      <h2 id="overview-heading" className="section-title">Policy Overview</h2>
      <p className="section-desc">
        Key details extracted from your document. Anything missing is shown honestly
        instead of being guessed.
      </p>
      <dl className="overview-grid" style={{ margin: 0 }}>
        {rows.map((row) => (
          <div className="overview-item" key={row.label}>
            <dt>{row.label}</dt>
            <dd>{row.value ?? NOT_FOUND}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
