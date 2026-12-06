"""HTTP contracts for the SQL intelligence endpoints.

The ask response exposes everything the UI needs to be honest about what
happened: the question, the generated statement, the guard's verdict, the rows,
timings, the explanation, the chart hint and the per-node processing trace.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

JsonValue = int | float | str | bool | None

ChartType = Literal["bar", "line", "pie", "table"]


class Intent(StrEnum):
    """What the model decided the question was."""

    data_question = "data_question"
    schema_question = "schema_question"
    out_of_scope = "out_of_scope"


class QueryStatus(StrEnum):
    """How one agent run ended."""

    succeeded = "succeeded"
    rejected = "rejected"
    out_of_scope = "out_of_scope"
    failed = "failed"


class ValidationStatus(StrEnum):
    """Verdict of the read-only SQL guard."""

    valid = "valid"
    rejected = "rejected"
    not_run = "not_run"


class AskQuestionRequest(BaseModel):
    """A business question in natural language."""

    question: str = Field(
        min_length=3,
        max_length=500,
        description="Question about NovaMart business data, in natural language.",
    )


class ValidationIssue(BaseModel):
    """One reason the generated statement was refused."""

    code: str = Field(description="Stable machine code, e.g. unauthorized_table.")
    message: str = Field(description="Human readable explanation.")


class SQLValidation(BaseModel):
    """What the AST guard concluded about the generated statement."""

    status: ValidationStatus
    statement_type: str | None = Field(
        default=None, description="SELECT or UNION when valid."
    )
    tables: list[str] = Field(default_factory=list, description="Approved tables referenced.")
    issues: list[ValidationIssue] = Field(default_factory=list)


class QueryResult(BaseModel):
    """Rows returned by the guarded statement."""

    columns: list[str]
    rows: list[list[JsonValue]]
    row_count: int = Field(ge=0)
    truncated: bool = Field(description="True when the row limit cut the result short.")


class ChartHint(BaseModel):
    """Suggested visualization for the result set."""

    type: ChartType
    x_axis: str | None = None
    y_axis: list[str] = Field(default_factory=list)


class AgentStepPayload(BaseModel):
    """One node of the workflow, with the time it actually took."""

    node: str
    status: Literal["completed", "failed"]
    duration_ms: float = Field(ge=0)
    detail: str | None = None


class AskResponse(BaseModel):
    """Complete answer for one natural-language question."""

    question: str
    intent: Intent
    status: QueryStatus
    sql: str | None = Field(default=None, description="The statement that was generated.")
    validation: SQLValidation
    result: QueryResult | None = None
    execution_duration_ms: float = Field(
        ge=0, description="Time PostgreSQL spent executing the statement."
    )
    explanation: str = Field(description="Business-language summary of the result.")
    chart: ChartHint
    trace: list[AgentStepPayload] = Field(
        default_factory=list, description="Ordered workflow trace."
    )
    created_at: datetime


class HistoryEntry(BaseModel):
    """One stored run."""

    id: int
    question: str
    status: QueryStatus
    intent: Intent | None = None
    sql: str | None = None
    row_count: int = 0
    duration_ms: float | None = None
    explanation: str | None = None
    chart_type: ChartType | None = None
    error_code: str | None = None
    created_at: datetime


class HistoryResponse(BaseModel):
    """Most recent runs, newest first."""

    items: list[HistoryEntry]
    total: int = Field(ge=0, description="Rows stored in the history table.")


class SchemaColumn(BaseModel):
    """One approved column."""

    name: str
    type: str
    description: str


class SchemaTable(BaseModel):
    """One approved table."""

    name: str
    description: str
    primary_key: list[str]
    columns: list[SchemaColumn]


class SchemaRelationship(BaseModel):
    """One approved join path."""

    table: str
    column: str
    references_table: str
    references_column: str
    description: str


class SchemaLimits(BaseModel):
    """The guard's active configuration, so the UI can state the real rules."""

    dialect: Literal["postgres"] = "postgres"
    default_row_limit: int
    max_rows: int
    statement_timeout_ms: int
    read_only_role: bool = Field(
        description="True when SQL runs on a dedicated SELECT-only connection."
    )


class SchemaCatalogResponse(BaseModel):
    """Approved schema, join paths and active limits."""

    tables: list[SchemaTable]
    relationships: list[SchemaRelationship]
    limits: SchemaLimits
