"""Composition root: builds the one, wired object graph for the whole app.

The only file in the project that "knows everything." Every interface (CLI, dashboard,
Telegram) starts by asking for `get_app()` or building a custom container in tests with
seeded provider scripts. Swapping `ollama` ↔ `fake` is a Settings flip.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from personal_agent.application.agent import Agent
from personal_agent.application.model_router import ModelRouter
from personal_agent.application.run_events import FanoutSink, RunEventBroker, RunStepRecorder
from personal_agent.application.security.approvals import ApprovalGatewayImpl
from personal_agent.application.security.owner_policy import OwnerPermissionPolicy
from personal_agent.application.services.agent_control_service import AgentControlService
from personal_agent.application.services.approval_service import ApprovalService
from personal_agent.application.services.auth_service import WorkspaceAuthService
from personal_agent.application.services.briefing_builder import BriefingBuilder
from personal_agent.application.services.calendar_sync_service import CalendarSyncService
from personal_agent.application.services.chat_service import ChatService
from personal_agent.application.services.day_service import DayService
from personal_agent.application.services.drive_sync_service import DriveSyncService
from personal_agent.application.services.file_service import FileService, ProfilePhotoService
from personal_agent.application.services.finance_service import FinanceService
from personal_agent.application.services.goal_service import GoalService
from personal_agent.application.services.habit_service import HabitService
from personal_agent.application.services.inbox_service import InboxService
from personal_agent.application.services.learn_service import LearnService
from personal_agent.application.services.life_common import LifeContext
from personal_agent.application.services.life_data_service import LifeDataService
from personal_agent.application.services.life_summary import LifeSummaryService
from personal_agent.application.services.memory_service import MemoryService
from personal_agent.application.services.money_overview_service import MoneyOverviewService
from personal_agent.application.services.note_service import NoteService
from personal_agent.application.services.notification_service import NotificationService
from personal_agent.application.services.onboarding_service import OnboardingService
from personal_agent.application.services.plan_executor import PlanExecutor
from personal_agent.application.services.plan_service import PlanService
from personal_agent.application.services.profile_service import ProfileService
from personal_agent.application.services.project_service import ProjectService
from personal_agent.application.services.reading_service import ReadingService
from personal_agent.application.services.review_service import ReviewService
from personal_agent.application.services.routine_runner import RoutineRunner
from personal_agent.application.services.run_service import RunService
from personal_agent.application.services.scheduler_service import SchedulerService
from personal_agent.application.services.score_service import ScoreService
from personal_agent.application.services.suggestion_service import (
    ActionOutcome,
    SuggestionService,
)
from personal_agent.application.services.task_service import TaskService
from personal_agent.application.services.telegram_activity import list_telegram_audit_activity
from personal_agent.application.services.telegram_service import TelegramService
from personal_agent.application.services.time_service import TimeService
from personal_agent.application.services.today_service import CalendarAgendaService, TodayService
from personal_agent.application.services.undo_service import UndoService
from personal_agent.application.services.workspace_data_service import WorkspaceDataService
from personal_agent.application.tools.builtins.goals import goal_tools
from personal_agent.application.tools.builtins.google import google_tools
from personal_agent.application.tools.builtins.life import life_tools
from personal_agent.application.tools.builtins.memory import memory_tools
from personal_agent.application.tools.builtins.personal import personal_tools
from personal_agent.application.tools.builtins.reminders import reminder_tools
from personal_agent.application.tools.builtins.suggestions import suggestion_tools
from personal_agent.application.tools.builtins.sync import calendar_sync_tools, drive_tools
from personal_agent.application.tools.builtins.tasks import task_tools
from personal_agent.application.tools.builtins.telegram import telegram_tools
from personal_agent.application.tools.builtins.utility import get_current_datetime
from personal_agent.application.tools.builtins.web import web_tools
from personal_agent.application.tools.registry import ToolRegistryImpl
from personal_agent.config.logging import configure_logging
from personal_agent.config.settings import Settings, load_settings
from personal_agent.domain.dates import get_zone
from personal_agent.domain.exceptions import AgentError, ApprovalPendingError
from personal_agent.domain.mcp import McpTransportPolicy
from personal_agent.domain.models import ToolCall, ToolContext
from personal_agent.domain.ports import (
    AgentRunRepository,
    ApprovalGateway,
    ConversationRepository,
    MemoryStore,
    TaskRepository,
    ToolRegistry,
)
from personal_agent.infrastructure.embeddings.local import LocalHashEmbeddingProvider
from personal_agent.infrastructure.integrations.google.clients import GoogleApiClient
from personal_agent.infrastructure.integrations.google.session import make_access_token_provider
from personal_agent.infrastructure.integrations.mcp.adapter import McpToolAdapter
from personal_agent.infrastructure.integrations.telegram.client import TelegramBotClient
from personal_agent.infrastructure.integrations.telegram.runner import (
    TelegramBotRunner,
    build_allowed_chats,
)
from personal_agent.infrastructure.integrations.telegram.worker import TelegramWorker
from personal_agent.infrastructure.model_providers.base import ProviderConfig
from personal_agent.infrastructure.model_providers.fake_provider import (
    CLOUD_OFFLINE_REPLY,
    FakeProvider,
)
from personal_agent.infrastructure.model_providers.hermes_agent import HermesAgent
from personal_agent.infrastructure.model_providers.ollama_provider import OllamaProvider
from personal_agent.infrastructure.model_providers.openai_compatible import (
    OpenAICompatibleProvider,
)
from personal_agent.infrastructure.model_providers.runtime_selection import (
    RuntimeChoice,
    select_inference_runtime,
)
from personal_agent.infrastructure.model_providers.setup_status import ModelSetupStatus
from personal_agent.infrastructure.observability.run_tracing import TracingEventSink
from personal_agent.infrastructure.observability.tracing import build_tracer
from personal_agent.infrastructure.persistence.account_repository import (
    WorkspaceAccountRepositoryImpl,
)
from personal_agent.infrastructure.persistence.database import (
    create_engine_from_url,
    init_db,
    make_session_factory,
)
from personal_agent.infrastructure.persistence.finance_store import FinanceRepositoryImpl
from personal_agent.infrastructure.persistence.goal_store import (
    GoalRepositoryImpl,
    PlanRepositoryImpl,
)
from personal_agent.infrastructure.persistence.google_connection_store import (
    GoogleConnectionStore,
)
from personal_agent.infrastructure.persistence.habit_store import HabitRepositoryImpl
from personal_agent.infrastructure.persistence.job_queue import SqlJobQueue
from personal_agent.infrastructure.persistence.life_store import (
    FileRepositoryImpl,
    LearnRepositoryImpl,
    NoteRepositoryImpl,
    ProfilePhotoRepositoryImpl,
    ReadingRepositoryImpl,
)
from personal_agent.infrastructure.persistence.mcp_store import McpServerStoreImpl
from personal_agent.infrastructure.persistence.memory_store import SqliteMemoryStore
from personal_agent.infrastructure.persistence.payslip_store import PayslipRepositoryImpl
from personal_agent.infrastructure.persistence.project_store import ProjectRepositoryImpl
from personal_agent.infrastructure.persistence.repositories import (
    AgentRunRepositoryImpl,
    ApprovalRepositoryImpl,
    AuditLogImpl,
    ConversationRepositoryImpl,
    OwnerProfileRepositoryImpl,
    TaskRepositoryImpl,
)
from personal_agent.infrastructure.persistence.scheduler_store import (
    AutomationStoreImpl,
    ReminderStoreImpl,
)
from personal_agent.infrastructure.persistence.session_store import SessionStoreImpl
from personal_agent.infrastructure.persistence.suggestion_store import SuggestionRepositoryImpl
from personal_agent.infrastructure.persistence.sync_store import (
    DriveLinkStoreImpl,
    SyncSettingsStoreImpl,
)
from personal_agent.infrastructure.persistence.time_store import TimeRepositoryImpl
from personal_agent.infrastructure.persistence.undo_store import UndoStoreImpl

logger = logging.getLogger(__name__)

OWNER_ID = "dashboard"  # the single workspace owner (matches the dashboard and scheduler)


@dataclass(slots=True)
class AppContainer:
    """Everything an interface needs, cleanly typed by repository/tool contracts."""

    settings: Settings
    model_setup: ModelSetupStatus
    runtime: RuntimeChoice
    auth: WorkspaceAuthService
    telegram: TelegramService
    telegram_worker: TelegramWorker | None
    agent: Agent | HermesAgent
    chat: ChatService
    runs: RunService
    runs_repository: AgentRunRepository
    tasks: TaskService
    profiles: ProfileService
    onboarding: OnboardingService
    conversations: ConversationRepository
    tasks_repository: TaskRepository
    memory: MemoryStore
    memories: MemoryService
    registry: ToolRegistry
    audit: AuditLogImpl
    approvals: ApprovalGateway
    approvals_repository: ApprovalRepositoryImpl
    approval_service: ApprovalService
    google: GoogleConnectionStore
    scheduler: SchedulerService
    reminders: ReminderStoreImpl
    automations: AutomationStoreImpl
    mcp_servers: McpServerStoreImpl
    mcp_adapter: McpToolAdapter
    agent_control: AgentControlService
    goals: GoalService
    plans: PlanService
    suggestions: SuggestionService
    inbox: InboxService
    agenda: CalendarAgendaService
    today: TodayService
    workspace_data: WorkspaceDataService
    undo: UndoService
    notes: NoteService
    files: FileService
    learn: LearnService
    reading: ReadingService
    photos: ProfilePhotoService
    notifications: NotificationService
    life_summary: LifeSummaryService
    days: DayService
    drive_sync: DriveSyncService
    calendar_sync: CalendarSyncService
    habits: HabitService
    review: ReviewService
    time: TimeService
    projects: ProjectService
    sessions: SessionStoreImpl
    finance: FinanceService
    money_overview: MoneyOverviewService
    score: ScoreService
    life_ctx: LifeContext


def build_app(
    *,
    settings: Settings | None = None,
    approval_notifier=None,
    provider=None,
    clock: Callable[[], datetime] | None = None,
) -> AppContainer:
    """Wire a complete app; tests pass `settings`, `provider`, `notifier`, `clock` overrides.

    Without an interactive `approval_notifier` approvals are durable: the run pauses and the
    owner decides later through `approval_service` (APR-02).
    """
    now = clock or (lambda: datetime.now(UTC))
    settings = settings or load_settings()
    ttl = timedelta(seconds=max(1.0, settings.approval_ttl_seconds))
    configure_logging(settings)
    runtime = select_inference_runtime(settings)
    from urllib.parse import urlsplit

    db = urlsplit(settings.database_url)
    db_label = (
        "sqlite"
        if db.scheme.startswith("sqlite")
        else f"{db.scheme.split('+')[0]}://{db.hostname or 'db'}"
    )
    logger.info(
        "Building app: provider=%s runtime=%s db=%s model=%s.",
        settings.provider,
        runtime.active_runtime,
        db_label,
        settings.ollama_model if settings.provider in ("ollama", "hermes") else "(fake)",
    )
    if runtime.reason:
        logger.info("Inference runtime reason: %s", runtime.reason)

    # -- storage ------------------------------------------------------------
    engine = create_engine_from_url(settings.database_url)
    init_db(engine)
    factory = make_session_factory(engine)

    conversations = ConversationRepositoryImpl(factory)
    task_repository = TaskRepositoryImpl(factory)
    runs_repository = AgentRunRepositoryImpl(factory)
    run_broker = RunEventBroker()
    tracer = build_tracer(settings.trace_exporter)
    run_events = FanoutSink(
        [RunStepRecorder(runs_repository), run_broker, TracingEventSink(tracer)]
    )
    embeddings = LocalHashEmbeddingProvider()
    memory_store = SqliteMemoryStore(factory, embeddings=embeddings)
    google_store = GoogleConnectionStore(
        factory, secret_key=settings.token_encryption_key or settings.dashboard_secret_key
    )

    # -- security & tools ---------------------------------------------------
    auditlog = AuditLogImpl(factory)
    profiles_early = ProfileService(OwnerProfileRepositoryImpl(factory))
    onboarding = OnboardingService(profiles_early, audit=auditlog)
    memories = MemoryService(
        memory_store,
        audit=auditlog,
        secret=settings.dashboard_secret_key,
        onboarding=onboarding,
    )
    approvals_repo = ApprovalRepositoryImpl(factory)
    approval_gateway = ApprovalGatewayImpl(
        repo=approvals_repo,
        audit=auditlog,
        notifier=approval_notifier,
        durable=approval_notifier is None,
        ttl=ttl,
        clock=now,
    )
    agent_control = AgentControlService(profiles_early, clock=now)
    policy = OwnerPermissionPolicy(
        modes_of=lambda: agent_control.tool_permissions(OWNER_ID),
        autonomy_preset_of=lambda: agent_control.get(OWNER_ID).autonomy_preset,
    )

    # Undo service is built after tasks/scheduler/google; hook is set below.
    undo_holder: dict[str, UndoService | None] = {"svc": None}

    def _on_auto_success(ctx: ToolContext, spec: object, result: object) -> None:
        svc = undo_holder["svc"]
        if svc is None:
            return
        from personal_agent.domain.models import ToolResult, ToolSpec

        if not isinstance(spec, ToolSpec) or not isinstance(result, ToolResult):
            return
        action = svc.record(
            ctx.user_id or OWNER_ID,
            tool_name=spec.name,
            summary=result.summary or spec.name,
            entity_id=result.id or "",
            payload=dict(result.fields or {}),
        )
        if action is not None:
            result.fields["undo_id"] = action.id
            result.fields["undo_expires_at"] = (
                action.expires_at.isoformat() if action.expires_at else None
            )

    registry = ToolRegistryImpl(
        policy=policy,
        approvals=approval_gateway,
        audit=auditlog,
        # Single-owner workspace: one pause switch covers every channel (dashboard, Telegram).
        is_paused=lambda _ctx: agent_control.is_paused(OWNER_ID),
        on_commit=lambda ctx, _spec: agent_control.record_commit(ctx.user_id or OWNER_ID),
        on_auto_success=_on_auto_success,
    )
    registry.register_all([get_current_datetime])

    # -- model provider / agent ---------------------------------------------
    limits = {
        "max_tool_rounds": settings.run_max_tool_rounds,
        "max_seconds": settings.run_max_seconds,
    }
    if provider is not None:
        model_provider = provider
        agent: Agent | HermesAgent = Agent(provider=model_provider, registry=registry, **limits)
        runtime = RuntimeChoice(
            active_runtime="fake" if settings.provider == "fake" else "ollama_agent",
            reason="Test provider override",
            use_hermes=False,
        )
    elif runtime.use_hermes:
        agent = HermesAgent(settings=settings, registry=registry)
    elif settings.provider == "fake":
        # Production cloud has no Ollama; explain instead of a bare "Okay."
        fake = (
            FakeProvider(default_content=CLOUD_OFFLINE_REPLY)
            if settings.environment == "production"
            else FakeProvider()
        )
        agent = Agent(provider=fake, registry=registry, **limits)
    elif settings.provider == "openai":
        agent = Agent(
            provider=OpenAICompatibleProvider(
                base_url=settings.openai_compat_base_url,
                api_key=settings.openai_compat_api_key,
                config=ProviderConfig(
                    model_name=settings.openai_compat_model,
                    timeout_seconds=settings.openai_compat_timeout_seconds,
                    max_turn_retries=2,
                    max_output_tokens=settings.openai_compat_max_output_tokens,
                ),
            ),
            registry=registry,
            **limits,
        )
    else:
        agent = Agent(
            provider=OllamaProvider(
                base_url=settings.ollama_base_url,
                config=ProviderConfig(
                    model_name=settings.ollama_model,
                    timeout_seconds=settings.ollama_timeout_seconds,
                    max_turn_retries=1,
                    context_tokens=settings.ollama_context_tokens,
                    max_output_tokens=settings.ollama_max_output_tokens,
                    keep_alive=settings.ollama_keep_alive,
                ),
            ),
            registry=registry,
            **limits,
        )
    profiles = profiles_early
    tasks = TaskService(task_repository, audit=auditlog, onboarding=onboarding, clock=now)
    chat = ChatService(
        agent=agent,
        conversations=conversations,
        memory=memory_store,
        audit=auditlog,
        history_limit=settings.history_limit,
        runs=runs_repository,
        events=run_events,
        profiles=profiles,
        onboarding=onboarding,
        model_label=_model_label(settings),
        clock=now,
    )
    run_service = RunService(
        chat=chat, runs=runs_repository, broker=run_broker, approvals=approvals_repo
    )
    approval_service = ApprovalService(
        store=approvals_repo,
        registry=registry,
        audit=auditlog,
        resumer=run_service,
        ttl=ttl,
        clock=now,
        onboarding=onboarding,
    )
    registry.register_all(memory_tools(memories))

    life_ctx = LifeContext(profiles, audit=auditlog, clock=now)
    note_repo = NoteRepositoryImpl(factory)
    file_repo = FileRepositoryImpl(factory)
    learn_repo = LearnRepositoryImpl(factory)
    reading_repo = ReadingRepositoryImpl(factory)
    photo_repo = ProfilePhotoRepositoryImpl(factory)
    notes = NoteService(note_repo, life_ctx)
    files = FileService(file_repo, life_ctx)
    learn = LearnService(learn_repo, life_ctx)
    reading = ReadingService(reading_repo, life_ctx)
    photos = ProfilePhotoService(photo_repo, life_ctx)
    life_summary = LifeSummaryService(notes, learn, reading)
    registry.register_all(life_tools(notes=notes, files=files, learn=learn, reading=reading))

    google_token_provider = make_access_token_provider(store=google_store, settings=settings)
    google_client = GoogleApiClient(
        access_token_provider=google_token_provider,
        read_only_provider=google_store.is_read_only,
    )
    registry.register_all(google_tools(client=google_client, tasks=tasks))
    registry.register_all(web_tools())

    mcp_servers = McpServerStoreImpl(factory)
    mcp_adapter = McpToolAdapter(
        policy=McpTransportPolicy(
            production=settings.environment == "production",
            allow_stdio=settings.mcp_allow_stdio,
        )
    )
    for server in mcp_servers.list():
        if server.enabled:
            registry.register_all(mcp_adapter.discover(server))

    telegram_allowed = build_allowed_chats(settings.telegram_allowed_chat_ids)
    telegram_client = (
        TelegramBotClient(settings.telegram_bot_token) if settings.telegram_bot_token else None
    )
    registry.register_all(
        telegram_tools(
            client=telegram_client,
            allowed_chat_ids=telegram_allowed,
            list_activity=lambda: list_telegram_audit_activity(auditlog, limit=50),
        )
    )
    miniapp_url = (settings.telegram_miniapp_url or settings.frontend_origin or "").strip()
    telegram_worker = (
        TelegramWorker(
            TelegramBotRunner(
                client=telegram_client,
                chat_service=chat,
                audit=auditlog,
                allowed_chat_ids=telegram_allowed,
                approval_service=approval_service,
                miniapp_url=miniapp_url,
            )
        )
        if telegram_client
        else None
    )

    def _telegram_send(text: str) -> None:
        if telegram_client is None or not telegram_allowed:
            return
        from personal_agent.infrastructure.integrations.telegram.client import open_app_keyboard

        chat_id = next(iter(telegram_allowed))
        markup = open_app_keyboard(miniapp_url, start_path="/")
        telegram_client.send_message(chat_id, text, reply_markup=markup)

    jobs = SqlJobQueue(factory)
    reminders = ReminderStoreImpl(factory)
    automations = AutomationStoreImpl(factory)
    notifications = NotificationService(profiles, automations, audit=auditlog)

    def _google_connected() -> bool:
        oauth_ok = bool(settings.google_client_id and settings.google_client_secret)
        return bool(google_store.status(oauth_configured=oauth_ok).get("connected"))

    def _google_status() -> dict:
        oauth_ok = bool(settings.google_client_id and settings.google_client_secret)
        return google_store.status(oauth_configured=oauth_ok)

    def _needs_approval(tool_name: str) -> Callable[[], bool]:
        def check() -> bool:
            spec = next((s for s in registry.specs() if s.name == tool_name), None)
            return True if spec is None else policy.approval_required(spec)

        return check

    def _fetch_day_events(time_min: str, time_max: str) -> list[dict]:
        listing = google_client.list_calendar_range(time_min=time_min, time_max=time_max)
        return list(listing.get("items") or [])

    days = DayService(
        tasks=tasks,
        profiles=profiles,
        notes=note_repo,
        reading=reading_repo,
        learn=learn_repo,
        events=_fetch_day_events,
        calendar_connected=_google_connected,
        audit=auditlog,
        clock=now,
    )
    sync_settings = SyncSettingsStoreImpl(factory)
    drive_sync = DriveSyncService(
        links=DriveLinkStoreImpl(factory),
        settings=sync_settings,
        notes=note_repo,
        files=file_repo,
        learn=learn_repo,
        reading=reading_repo,
        days=days,
        profiles=profiles,
        client=google_client,
        registry=registry,
        google_status=_google_status,
        approval_required=_needs_approval("drive_sync_push"),
        audit=auditlog,
        clock=now,
    )
    calendar_sync = CalendarSyncService(
        tasks=tasks,
        settings=sync_settings,
        profiles=profiles,
        client=google_client,
        registry=registry,
        google_status=_google_status,
        approval_required=_needs_approval("task_calendar_sync"),
        audit=auditlog,
        clock=now,
    )
    registry.register_all(drive_tools(drive_sync))
    registry.register_all(calendar_sync_tools(calendar_sync))

    briefing_builder = BriefingBuilder(
        agent=agent,
        registry=registry,
        tasks=tasks,
        profiles=profiles,
        approvals=approvals_repo,
        runs=runs_repository,
        events=run_events,
        google_connected=_google_connected,
        model_label=_model_label(settings),
    )

    def _access_kind_of(tool_name: str) -> str | None:
        return next((s.access_kind for s in registry.specs() if s.name == tool_name), None)

    def _run_suggestion_action(owner: str, tool_name: str, arguments: dict) -> ActionOutcome:
        """Accepted suggestions act only through the registry gate (never a direct call)."""
        ctx = ToolContext(user_id=owner, session_id="suggestions", origin="suggestion")
        call = ToolCall(id=uuid.uuid4().hex, name=tool_name, arguments=arguments)
        try:
            result = registry.execute(call, ctx)
        except ApprovalPendingError as exc:
            return ActionOutcome(
                "pending_approval",
                "Waiting for your approval before anything happens.",
                exc.approval_id,
            )
        except AgentError as exc:
            return ActionOutcome("failed", str(exc))
        if not result.ok:
            return ActionOutcome("failed", result.error or "The action did not complete.")
        return ActionOutcome("done", result.summary or result.output)

    suggestions = SuggestionService(
        SuggestionRepositoryImpl(factory),
        execute_action=_run_suggestion_action,
        access_kind_of=_access_kind_of,
        audit=auditlog,
        clock=now,
    )
    registry.register_all(suggestion_tools(suggestions))

    def _nudge_text(kind: str, owner: str) -> str | None:
        if kind == "habit_nudge":
            return habits.nudge_text(owner)
        if kind == "money_alerts":
            return finance.nudge_text(owner)
        return life_summary.nudge_text(kind, owner)

    routine_runner = RoutineRunner(
        agent=agent,
        registry=registry,
        suggestions=suggestions,
        tasks=tasks,
        profiles=profiles,
        runs=runs_repository,
        events=run_events,
        google_connected=_google_connected,
        model_label=_model_label(settings),
        clock=now,
        nudge_text=_nudge_text,
        days=days,
        drive_sync=drive_sync,
        calendar_sync=calendar_sync,
    )

    scheduler = SchedulerService(
        jobs=jobs,
        reminders=reminders,
        automations=automations,
        tasks=tasks,
        profiles=profiles,
        approvals=approvals_repo,
        runs=runs_repository,
        audit=auditlog,
        telegram_send=_telegram_send if telegram_client else None,
        clock=now,
        owner_id="dashboard",
        briefing_builder=briefing_builder,
        agent_control=agent_control,
        routine_runner=routine_runner,
        suggestions=suggestions,
        notification_policy=notifications.policy,
    )
    routine_runner.bind_proactive_gate(scheduler.proactive_allowed)

    def _fetch_agenda(limit: int) -> list[dict]:
        # P1-6: Today shows the whole local day, including events that already started.
        zone = get_zone(profiles.timezone_for("dashboard"))
        midnight = now().astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
        start = midnight.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        listing = google_client.list_calendar(page=1, page_size=limit, time_min=start)
        return list(listing.get("items") or [])

    agenda = CalendarAgendaService(connected=_google_connected, fetch=_fetch_agenda)
    goal_repository = GoalRepositoryImpl(factory)
    goals = GoalService(goal_repository, audit=auditlog, clock=now)

    plan_repository = PlanRepositoryImpl(factory)
    plan_executor = PlanExecutor(
        plan_repository,
        registry,
        approvals=approvals_repo.get,
        audit=auditlog,
        clock=now,
    )
    approval_service.add_listener(plan_executor.on_approval)

    plans = PlanService(
        plan_repository,
        goal_repository,
        access_kind_of=_access_kind_of,
        audit=auditlog,
        clock=now,
        after_approve=lambda plan_id, owner: plan_executor.run_authorized(plan_id, owner),
    )
    registry.register_all(goal_tools(goals, plans))
    inbox = InboxService(approvals=approval_service, suggestions=suggestions, clock=now)
    habits = HabitService(HabitRepositoryImpl(factory), life_ctx)
    finance = FinanceService(FinanceRepositoryImpl(factory), life_ctx)
    money_overview = MoneyOverviewService(finance, PayslipRepositoryImpl(factory), life_ctx)
    score = ScoreService(days, habits, learn, finance, life_ctx)
    time_tracking = TimeService(
        TimeRepositoryImpl(factory),
        life_ctx,
        task_project=lambda task_id: (
            task.project if (task := tasks.get(task_id)) is not None else None
        ),
    )
    review = ReviewService(days, habits, finance, time_tracking)
    registry.register_all(
        personal_tools(
            habits=habits,
            finance=finance,
            goals=goals,
            days=days,
            inbox=inbox,
            review=review,
            time=time_tracking,
        )
    )
    today = TodayService(
        goals=goals,
        inbox=inbox,
        profiles=profiles,
        approvals=approval_service,
        tasks=tasks,
        onboarding=onboarding,
        runs=run_service,
        agenda=agenda,
        briefing=scheduler.latest_briefing_document,
        life=life_summary.today,
        day=days.today_block,
        habits=lambda owner: habits.day_status(owner),
        money=finance.today_row,
        score=score.for_day,
        agent_actions=lambda owner: undo.list_open(owner),
        clock=now,
    )
    registry.register_all(task_tools(tasks, profiles, scheduler=scheduler, days=days))
    registry.register_all(reminder_tools(scheduler, profiles))

    workspace_data = WorkspaceDataService(
        secret=settings.dashboard_secret_key,
        profiles=profiles,
        tasks=tasks,
        memories=memories,
        goals=goals,
        plans=plans,
        suggestions=suggestions,
        life_data=LifeDataService(
            notes=note_repo,
            files=file_repo,
            learn=learn_repo,
            reading=reading_repo,
            photos=photo_repo,
        ),
        sync_data=drive_sync,
        audit=auditlog,
        google_clear=google_store.clear_tokens,
        clock=now,
    )

    def _delete_calendar(event_id: str) -> None:
        google_client.delete_calendar_event(event_id=event_id)

    def _delete_draft(draft_id: str) -> None:
        google_client.delete_gmail_draft(draft_id=draft_id)

    undo = UndoService(
        UndoStoreImpl(factory),
        tasks=tasks,
        cancel_reminder=scheduler.cancel_reminder,
        delete_calendar_event=_delete_calendar,
        delete_gmail_draft=_delete_draft,
        audit=auditlog,
        clock=now,
    )
    undo_holder["svc"] = undo

    connected = frozenset(
        {"core", "tasks", "reminders", "memory", "goals", "web", "life", "finance"}
    )
    if _google_connected():
        connected = connected | frozenset({"google"})
    if telegram_client is not None:
        connected = connected | frozenset({"telegram"})
    if any(server.enabled for server in mcp_servers.list()):
        connected = connected | frozenset({"mcp"})
    if isinstance(agent, Agent):
        # Connected integrations always apply. Fast-model tool-group compaction must
        # NOT share a scripted FakeProvider — it would consume the next scripted turn
        # (tests + local fake) and the agent would answer "Okay." with no tools.
        agent._connected = connected  # noqa: SLF001
        if settings.provider != "fake":
            underlying = agent._provider  # noqa: SLF001
            agent._router = ModelRouter(  # noqa: SLF001
                fast=underlying,
                smart=underlying,
                fast_label=settings.model_fast or _model_label(settings),
                smart_label=settings.model_smart or _model_label(settings),
                fallback=(underlying,),
            )

    return AppContainer(
        settings=settings,
        model_setup=ModelSetupStatus(),
        runtime=runtime,
        auth=WorkspaceAuthService(
            WorkspaceAccountRepositoryImpl(factory), settings.dashboard_password_hash
        ),
        telegram=TelegramService(telegram_client),
        telegram_worker=telegram_worker,
        agent=agent,
        chat=chat,
        runs=run_service,
        runs_repository=runs_repository,
        tasks=tasks,
        profiles=profiles,
        onboarding=onboarding,
        conversations=conversations,
        tasks_repository=task_repository,
        memory=memory_store,
        memories=memories,
        registry=registry,
        audit=auditlog,
        approvals=approval_gateway,
        approvals_repository=approvals_repo,
        approval_service=approval_service,
        google=google_store,
        scheduler=scheduler,
        reminders=reminders,
        automations=automations,
        mcp_servers=mcp_servers,
        mcp_adapter=mcp_adapter,
        agent_control=agent_control,
        goals=goals,
        plans=plans,
        suggestions=suggestions,
        inbox=inbox,
        agenda=agenda,
        today=today,
        workspace_data=workspace_data,
        undo=undo,
        notes=notes,
        files=files,
        learn=learn,
        reading=reading,
        photos=photos,
        notifications=notifications,
        life_summary=life_summary,
        days=days,
        drive_sync=drive_sync,
        calendar_sync=calendar_sync,
        habits=habits,
        review=review,
        time=time_tracking,
        projects=ProjectService(ProjectRepositoryImpl(factory), life_ctx, tasks),
        sessions=SessionStoreImpl(factory),
        finance=finance,
        money_overview=money_overview,
        score=score,
        life_ctx=life_ctx,
    )


def _model_label(settings: Settings) -> str:
    if settings.provider == "openai":
        return settings.openai_compat_model
    if settings.provider in ("ollama", "hermes"):
        return settings.ollama_model
    return "fake"


_app: AppContainer | None = None
_demo_app: AppContainer | None = None


def get_app(**build_kwargs) -> AppContainer:
    """Process-lifetime singleton app; tests pass build kwargs for fresh graphs."""
    global _app
    if _app is None or build_kwargs:
        _app = build_app(**build_kwargs)
    return _app


def reset_app() -> None:
    """Drop the cached container (mainly for test isolation)."""
    global _app, _demo_app
    _app = None
    _demo_app = None


def build_demo_settings(base: Settings | None = None) -> Settings:
    """Clone settings onto the isolated demo database with the fake provider."""
    from copy import copy

    settings = copy(base or load_settings())
    settings.provider = "fake"
    settings.database_url = settings.demo_database_url
    settings.telegram_bot_token = ""
    settings.google_client_id = ""
    settings.google_client_secret = ""
    return settings


def get_demo_app(*, settings: Settings | None = None, force_rebuild: bool = False) -> AppContainer:
    """Isolated demo workspace (UX-12). Never shares the owner DATABASE_URL."""
    global _demo_app
    from personal_agent.application.demo import ensure_demo_seeded, wrap_tools_as_simulated
    from personal_agent.domain.exceptions import ConfigurationError
    from personal_agent.infrastructure.model_providers.fake_provider import FakeProvider

    if _demo_app is not None and not force_rebuild and settings is None:
        return _demo_app

    owner = settings or load_settings()
    demo_settings = build_demo_settings(owner)
    if demo_settings.database_url == owner.database_url:
        raise ConfigurationError("Demo database must not equal the owner DATABASE_URL.")
    _demo_app = build_app(
        settings=demo_settings,
        provider=FakeProvider(
            default_content=(
                "This is the Compass demo. External actions are simulated and never leave "
                "this workspace. Try creating a task or asking for a draft email."
            )
        ),
    )
    wrap_tools_as_simulated(_demo_app.registry)
    ensure_demo_seeded(_demo_app)
    return _demo_app
