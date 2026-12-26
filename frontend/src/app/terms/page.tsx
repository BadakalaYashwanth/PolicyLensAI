import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Terms of Use — PolicyLens AI",
  description:
    "Terms for using PolicyLens AI: informational analysis only, accuracy limits, and acceptable use.",
};

export default function TermsPage() {
  return (
    <div>
      <h1>Terms of Use</h1>
      <p style={{ color: "var(--text-secondary)" }}>
        Last updated: December 2026.
      </p>

      <section className="card">
        <h2>Informational use only</h2>
        <p>
          PolicyLens AI summarises and explains the policy document{" "}
          <strong>you upload</strong>. Its output is general information to
          help you read your policy — it is <strong>not legal, medical, or
          financial advice</strong>, and it is not a substitute for the policy
          wording itself or for professional advice. Always verify important
          details against your original policy document and, where needed,
          your insurer or an adviser.
        </p>
      </section>

      <section className="card">
        <h2>AI and analysis limitations</h2>
        <ul>
          <li>
            Extraction, classification, and rule checks are automated and can
            miss, misread, or misclassify clauses — especially in scanned,
            complex, or unusual documents.
          </li>
          <li>
            Every finding is shown with evidence from your document where
            possible. If evidence is missing, the result is marked
            unsupported rather than presented as fact — but you should still
            check the cited pages yourself.
          </li>
          <li>
            The assistant answers only from your document. If it cannot find
            an answer, it should say so; treat any answer as a pointer to the
            cited clause, not as a guarantee.
          </li>
          <li>
            Translations are produced with deterministic templates and may be
            imperfect. The English (source) text remains available for
            comparison. No certified-translation claim is made.
          </li>
        </ul>
      </section>

      <section className="card">
        <h2>Acceptable use</h2>
        <ul>
          <li>Upload only documents you are entitled to use.</li>
          <li>Do not attempt to access other users&apos; documents or data.</li>
          <li>
            Report delivery (email/WhatsApp) happens only after your explicit
            confirmation, to the recipient you specify.
          </li>
        </ul>
      </section>

      <section className="card">
        <h2>Availability and liability</h2>
        <p>
          The service is provided &ldquo;as is&rdquo; without warranties of
          any kind. The operator is not liable for decisions made based on
          automated analysis. Features may change or be removed, and accounts
          or data may be deleted after notice where reasonably possible.
        </p>
      </section>

      <section className="card">
        <h2>Changes</h2>
        <p>
          These terms may be updated; continued use after an update means you
          accept the revised terms. Material changes will be reflected by the
          &ldquo;last updated&rdquo; date above.
        </p>
      </section>
    </div>
  );
}
