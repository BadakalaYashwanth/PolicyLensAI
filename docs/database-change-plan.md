# Database Change Plan — PolicyLens AI

> **Greenfield**: no database exists. This plan defines the **baseline schema** to be created via SQLAlchemy models + Alembic migrations in Step 3. (No migrations are created during Step 1.) Ownership = the authenticated user who uploaded the source document.

## Entities to establish

### 1. `documents`
- **Purpose**: uploaded policy PDFs and processing status.
- **Fields**: id (PK UUID), owner_id (FK users), filename, content_type, storage_key, size_bytes, page_count, status (enum: uploaded/validating/extracting/analyzing/analyzed/failed), error_message, created_at, updated_at.
- **Relationships**: 1 owner → many documents; 1 document → 1 policy, many findings, many reports.
- **Indexes**: owner_id, status, created_at. **Retention**: per owner policy; soft-delete.

### 2. `users` (auth)
- **Purpose**: authentication & ownership.
- **Fields**: id (PK UUID), email, hashed_password, created_at.
- **Indexes**: email (unique).

### 3. `policies` (extracted policy information)
- **Purpose**: structured fields from stage 4.
- **Fields**: id (PK), document_id (FK unique), insurer, product_name, sum_insured, premium, tenure_months, inception_date, extraction_confidence, created_at.
- **Relationships**: 1 document → 1 policy. **Indexes**: document_id.

### 4. `analysis_findings`
- **Purpose**: every evidence-backed finding (shared schema).
- **Fields**: id (PK UUID), document_id (FK), report_id (FK nullable), category, title, explanation, page_number, clause_reference, supporting_excerpt, ml_prediction (JSON), confidence_score, evidence_status (enum), human_review_requirement (bool), created_at.
- **Relationships**: many → document; many → report. **Indexes**: document_id, report_id, category, evidence_status. (Mirrors evidence-validation-plan.md.)

### 5. `analysis_reports`
- **Purpose**: report metadata (overview + links to findings).
- **Fields**: id (PK UUID), document_id (FK), owner_id, language, variant (detailed/short), storage_key, created_at.
- **Indexes**: document_id, owner_id.

### 6. `report_versions`
- **Purpose**: immutable version history of reports.
- **Fields**: id (PK), report_id (FK), version (int), storage_key, created_at.
- **Indexes**: report_id, version.

### 7. `delivery_records` (base)
- **Purpose**: common delivery tracking.
- **Fields**: id (PK UUID), report_id (FK), owner_id, channel (email/whatsapp), status (enum), created_at, updated_at.
- **Indexes**: report_id, owner_id, status.

### 8. `email_delivery_records`
- **Purpose**: email-specific delivery.
- **Fields**: id (PK), delivery_id (FK), recipient_email, subject, provider (resend/gmail/graph), provider_message_id, status, error, idempotency_key.
- **Indexes**: delivery_id, recipient_email.

### 9. `whatsapp_delivery_records`
- **Purpose**: WhatsApp-specific delivery.
- **Fields**: id (PK), delivery_id (FK), recipient_number (E.164), template_name, provider (meta/bsp), provider_message_id, consent_recorded (bool), consent_at, status, error, idempotency_key.
- **Indexes**: delivery_id, recipient_number.

### 10. `ml_execution_records`
- **Purpose**: audit/traceability of ML predictions.
- **Fields**: id (PK), document_id, finding_id (nullable), model_name, model_version, capability, input_hash, prediction (JSON), confidence, created_at.
- **Indexes**: document_id, finding_id, model_version.

### 11. `evaluation_records`
- **Purpose**: store evaluation results (ML/RAG/LLM/MCP metrics on test sets).
- **Fields**: id (PK), suite (enum), dataset, metric_name, metric_value, notes, created_at.
- **Indexes**: suite, dataset.

## Cross-cutting
- All tables use UUID PKs, `created_at` timestamps, and soft-delete where user-facing.
- Ownership enforced via `owner_id` joins in queries (critical for MCP authorization).
- No PII from documents should be duplicated into `ml_execution_records` beyond hashes.
- Migrations created in Step 3 via Alembic; this doc is the schema contract.
