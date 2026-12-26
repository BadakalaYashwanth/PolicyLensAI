import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Privacy Policy — PolicyLens AI",
  description:
    "How PolicyLens AI handles your account, uploaded policy documents, and analysis data.",
};

export default function PrivacyPage() {
  return (
    <div>
      <h1>Privacy Policy</h1>
      <p style={{ color: "var(--text-secondary)" }}>
        Last updated: December 2026. PolicyLens AI is an informational tool
        that helps you understand insurance policy documents you upload.
      </p>

      <section className="card">
        <h2>What we collect</h2>
        <ul>
          <li>
            <strong>Account data:</strong> your email address and a securely
            hashed password (passwords are never stored in plain text).
          </li>
          <li>
            <strong>Documents you upload:</strong> the PDF files you choose to
            analyse, plus the text extracted from them.
          </li>
          <li>
            <strong>Analysis results:</strong> findings (benefits, exclusions,
            waiting periods, questions), evidence excerpts, chat questions you
            ask the assistant, generated reports, and your preferred language.
          </li>
          <li>
            <strong>Delivery metadata:</strong> if you use email/WhatsApp
            report delivery, the recipient address/number and delivery status
            are recorded so the service can show you what happened.
          </li>
        </ul>
      </section>

      <section className="card">
        <h2>How your documents are stored</h2>
        <p>
          Uploaded PDFs and generated reports are stored in private,
          non-public storage. They are never given public URLs, and access is
          checked against your account on every request: you can only access
          documents, analyses, and reports belonging to your own account.
        </p>
        <p>
          Analysis is performed by automated software (document extraction,
          machine-learning classification, rule-based checks, and a grounded
          assistant that answers only from your document&apos;s text). The
          assistant does not invent facts: when your document does not contain
          an answer, it says so.
        </p>
      </section>

      <section className="card">
        <h2>Sharing</h2>
        <p>
          We do not sell your documents or personal data. Data leaves the
          service only when <em>you</em> ask for it — for example, when you
          confirm sending a report to a recipient by email or WhatsApp.
          Reports are never sent by the system without your explicit
          confirmation in the app.
        </p>
      </section>

      <section className="card">
        <h2>Browser storage</h2>
        <p>
          The web app stores your sign-in token and language preference in
          your browser&apos;s local storage so you stay signed in. Signing out
          clears the token. Do not use a shared computer if you are concerned
          about another person accessing your tab.
        </p>
      </section>

      <section className="card">
        <h2>Retention and deletion</h2>
        <p>
          Your documents and analyses are kept while your account exists, so
          you can reopen them. If you want your account, documents, and
          reports deleted, contact the operator (see the project README for
          the current contact) and the deletion will be processed. Backups, if
          any, are rotated on the operator&apos;s schedule and deleted data is
          removed from backups as they expire.
        </p>
      </section>

      <section className="card">
        <h2>Contact</h2>
        <p>
          Privacy questions or deletion requests: use the contact published in
          the project README. A dedicated privacy contact address will be
          published here before any commercial public launch.
        </p>
        <p style={{ color: "var(--text-secondary)" }}>
          This page describes the current portfolio build&apos;s data handling.
          It is not a claim of certification or regulatory compliance.
        </p>
      </section>
    </div>
  );
}
