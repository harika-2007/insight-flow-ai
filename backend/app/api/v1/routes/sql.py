"""SQL intelligence endpoints: ask, history and the approved schema."""

from __future__ import annotations

from typing import Annotated, cast

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.provider import LLMProvider
from app.api.deps import (
    get_app_settings,
    get_db_session,
    get_llm_provider,
    get_sql_executor,
    get_sql_guard,
)
from app.core.config import Settings
from app.models.sql_history import SqlQueryHistory
from app.repositories.sql_history import SqlHistoryRepository
from app.schemas.sql import (
    AskQuestionRequest,
    AskResponse,
    ChartType,
    HistoryEntry,
    HistoryResponse,
    Intent,
    QueryStatus,
    SchemaCatalogResponse,
    SchemaColumn,
    SchemaLimits,
    SchemaRelationship,
    SchemaTable,
)
from app.services.sql_agent import SqlAgentDependencies, SqlAgentService
from app.sql_guard.catalog import RELATIONSHIPS, TABLES
from app.sql_guard.executor import ReadOnlyExecutor
from app.sql_guard.validator import SQLGuard

router = APIRouter()

SessionDep = Annotated[AsyncSession, Depends(get_db_session)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
ProviderDep = Annotated[LLMProvider, Depends(get_llm_provider)]
ExecutorDep = Annotated[ReadOnlyExecutor, Depends(get_sql_executor)]
GuardDep = Annotated[SQLGuard, Depends(get_sql_guard)]


@router.post(
    "/ask",
    response_model=AskResponse,
    summary="Ask a business question in natural language",
)
async def ask(
    payload: AskQuestionRequest,
    session: SessionDep,
    settings: SettingsDep,
    provider: ProviderDep,
    executor: ExecutorDep,
    guard: GuardDep,
) -> AskResponse:
    """Translate the question to SQL, validate it, run it and explain the result.

    Responds ``503 llm_not_configured`` when no provider credential exists, and
    ``200`` with ``status: rejected`` when the guard refused the generated
    statement.
    """
    service = SqlAgentService(
        SqlAgentDependencies(
            settings=settings,
            provider=provider,
            guard=guard,
            executor=executor,
            history=SqlHistoryRepository(session),
        )
    )
    return await service.ask(payload.question)


@router.get("/history", response_model=HistoryResponse, summary="Recent agent runs")
async def history(
    session: SessionDep,
    limit: Annotated[
        int, Query(ge=1, le=50, description="Number of recent runs to return.")
    ] = 10,
) -> HistoryResponse:
    repository = SqlHistoryRepository(session)
    entries = await repository.recent(limit)
    return HistoryResponse(
        items=[_history_entry(entry) for entry in entries],
        total=await repository.count(),
    )


@router.get("/schema", response_model=SchemaCatalogResponse, summary="Approved schema")
async def schema(settings: SettingsDep) -> SchemaCatalogResponse:
    """The tables, join paths and limits the agent is allowed to use."""
    return SchemaCatalogResponse(
        tables=[
            SchemaTable(
                name=table.name,
                description=table.description,
                primary_key=list(table.primary_key),
                columns=[
                    SchemaColumn(
                        name=column.name, type=column.type, description=column.description
                    )
                    for column in table.columns
                ],
            )
            for table in TABLES
        ],
        relationships=[
            SchemaRelationship(
                table=relationship.table,
                column=relationship.column,
                references_table=relationship.references_table,
                references_column=relationship.references_column,
                description=relationship.description,
            )
            for relationship in RELATIONSHIPS
        ],
        limits=SchemaLimits(
            default_row_limit=settings.sql_default_row_limit,
            max_rows=settings.sql_max_rows,
            statement_timeout_ms=settings.sql_statement_timeout_ms,
            read_only_role=settings.sql_readonly_role_configured,
        ),
    )


def _history_entry(entry: SqlQueryHistory) -> HistoryEntry:
    return HistoryEntry(
        id=entry.id,
        question=entry.question,
        status=_as_status(entry.status),
        intent=_as_intent(entry.intent),
        sql=entry.sql,
        row_count=entry.row_count,
        duration_ms=entry.duration_ms,
        explanation=entry.explanation,
        chart_type=_as_chart_type(entry.chart_type),
        error_code=entry.error_code,
        created_at=entry.created_at,
    )


def _as_status(value: str) -> QueryStatus:
    try:
        return QueryStatus(value)
    except ValueError:
        return QueryStatus.failed


def _as_intent(value: str | None) -> Intent | None:
    if not value:
        return None
    try:
        return Intent(value)
    except ValueError:
        return None


def _as_chart_type(value: str | None) -> ChartType | None:
    if value in {"bar", "line", "pie", "table"}:
        return cast(ChartType, value)
    return None
