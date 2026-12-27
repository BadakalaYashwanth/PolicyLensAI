"""Import all models so Alembic autogenerate sees the full schema."""

from app.database.models.agent_run import AgentCheckpoint, AgentCheckpointWrite, AgentRun
from app.database.models.analysis import Analysis
from app.database.models.assistant_conversation import AssistantConversation, AssistantMessage
from app.database.models.analysis_conflict import AnalysisConflict
from app.database.models.clause_prediction import ClausePrediction
from app.database.models.analysis_job import AnalysisJob
from app.database.models.document import Document
from app.database.models.document_categorization import (
    DocumentCategorization,
    DocumentCluster,
)
from app.database.models.email_delivery import (
    EmailConfirmation,
    EmailDelivery,
    EmailDeliveryEvent,
)
from app.database.models.extracted_clause import ExtractedClause
from app.database.models.extracted_field import ExtractedField
from app.database.models.extracted_page import ExtractedPage
from app.database.models.extracted_section import ExtractedSection
from app.database.models.extracted_table import ExtractedTable
from app.database.models.finding import AnalysisFinding
from app.database.models.finding_feedback import FindingFeedback
from app.database.models.insurance_finding import InsuranceFinding
from app.database.models.processing_log import ProcessingLog
from app.database.models.report import Report
from app.database.models.rule_execution import RuleExecution
from app.database.models.user import User
from app.database.models.whatsapp_delivery import (
    WhatsAppConfirmation,
    WhatsAppDelivery,
    WhatsAppDeliveryEvent,
)

__all__ = [
    "User",
    "Document",
    "DocumentCategorization",
    "DocumentCluster",
    "Analysis",
    "AnalysisJob",
    "AnalysisFinding",
    "Report",
    "ExtractedPage",
    "ExtractedSection",
    "ExtractedClause",
    "ExtractedField",
    "ExtractedTable",
    "ProcessingLog",
    "ClausePrediction",
    "InsuranceFinding",
    "RuleExecution",
    "AnalysisConflict",
    "FindingFeedback",
    "EmailDelivery",
    "EmailConfirmation",
    "EmailDeliveryEvent",
    "WhatsAppDelivery",
    "WhatsAppConfirmation",
    "WhatsAppDeliveryEvent",
    "AssistantConversation",
    "AssistantMessage",
    "AgentRun",
    "AgentCheckpoint",
    "AgentCheckpointWrite",
]
