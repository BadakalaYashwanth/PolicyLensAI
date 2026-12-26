"""Shared tool input/output shapes (Step 11 §3, §8).

Inputs are constrained with Annotated/Field so the SDK generates
validation + JSON schemas for clients. Outputs follow the envelope
in `errors.py`; per-tool `data` payloads are plain JSON dicts built
by the tool modules.
"""

from typing import Annotated

from pydantic import Field

# Ids: bounded length; UUID shape is additionally validated in core handlers.
IdArg = Annotated[str, Field(min_length=1, max_length=64, description="Resource id (UUID).")]
OptionalIdArg = Annotated[
    str | None, Field(default=None, max_length=64, description="Optional resource id (UUID).")
]
CategoryArg = Annotated[
    str | None,
    Field(
        default=None,
        max_length=40,
        description=(
            "Optional filter. Findings: a group (pros, cons, waiting_periods, "
            "exclusions, conditions, questions) or a category (e.g. exclusion, "
            "co_payment, waiting_period)."
        ),
    ),
]
ReportTypeArg = Annotated[
    str,
    Field(
        default="full",
        pattern="^(full|executive)$",
        description="Report type: 'full' or 'executive'.",
    ),
]
EmailArg = Annotated[
    str, Field(min_length=3, max_length=254, description="Recipient email address.")
]
PhoneArg = Annotated[
    str, Field(min_length=7, max_length=32, description="Recipient phone number in international format with country code, e.g. +919876543210.")
]
MessageArg = Annotated[
    str | None, Field(default=None, max_length=1000, description="Optional message text.")
]
SubjectArg = Annotated[
    str | None, Field(default=None, max_length=150, description="Optional email subject.")
]
