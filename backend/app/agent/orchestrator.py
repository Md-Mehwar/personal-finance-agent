import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from time import monotonic, sleep

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import update

from app.agent import memory
from app.agent.mock import MockPlanner
from app.agent.planner import END_TOOL, GeminiPlanner, Step
from app.agent.privacy import redact
from app.agent.schemas import Finish, ResultBlock, ToolEvent
from app.agent.tools import TOOLS, ToolContext
from app.ai.contracts import AIUnavailable, InvalidAIResponse
from app.core.security import utc_now
from app.models.agent import Approval, Conversation, Message

_FINANCIAL_CLAIM = re.compile(r"(?:₹|\bINR\s*|\bRs\.?\s*)\d|\d[\d,.]*\s*(?:paise|rupees|%)", re.I)
_PERIOD = re.compile(r"^\d{4}-\d{2}(?:-\d{2})?$")


class RepeatedTool(Exception):
    pass


@dataclass
class Run:
    events: list[ToolEvent] = field(default_factory=list)
    blocks: list[ResultBlock] = field(default_factory=list)
    periods: list[str] = field(default_factory=list)

    def details(self, status: str) -> dict:
        return {
            "status": status, "events": [event.model_dump() for event in self.events],
            "blocks": [block.model_dump() for block in self.blocks],
            "periods": list(dict.fromkeys(self.periods))[-6:],
        }


def create_planner(ctx: ToolContext, text: str, history: dict):
    context = {**history, "today": ctx.today.isoformat(), "planning_priority": ctx.priority}
    if ctx.settings.ai_provider == "mock":
        return MockPlanner(ctx.settings, text, context)
    if ctx.settings.ai_provider == "gemini":
        return GeminiPlanner(ctx.settings, text, context)
    raise AIUnavailable("Set the Gemini or mock provider to use the financial assistant.")


def think(ctx: ToolContext, planner, deadline: float, check: Callable) -> Step:
    for attempt in range(ctx.settings.agent_max_retries + 1):
        check()
        timeout = deadline - monotonic()
        if timeout < 0.1:
            raise AIUnavailable("The assistant reached its time limit. Try a more focused question.")
        memory.reserve(ctx.db, ctx.user_id, ctx.settings)
        try:
            step = planner.next(timeout)
        except AIUnavailable as error:
            delay = 0.25 * 2 ** attempt
            if not error.retryable or attempt == ctx.settings.agent_max_retries or deadline - monotonic() <= delay:
                raise
            sleep(delay)
        else:
            memory.record_usage(ctx.db, ctx.user_id, step.input_tokens, step.output_tokens)
            return step
    raise InvalidAIResponse


def find_periods(data: dict) -> list[str]:
    found = []
    for key, value in data.items():
        if key in {"month", "start", "end"} and isinstance(value, str) and _PERIOD.fullmatch(value):
            found.append(value[:7])
        if key in {"first", "second"} and isinstance(value, dict):
            found.extend(find_periods(value))
    return found


def run_tools(ctx: ToolContext, planner, state: Run, *, check: Callable, publish: Callable) -> Finish:
    deadline = monotonic() + ctx.settings.agent_timeout_seconds
    seen: set[str] = set()
    count = 0
    for _ in range(ctx.settings.agent_max_iterations):
        step = think(ctx, planner, deadline, check)
        check()
        if monotonic() >= deadline:
            raise AIUnavailable("The assistant reached its time limit. Try a more focused question.")
        if len(step.calls) == 1 and step.calls[0].name == END_TOOL:
            try:
                return Finish.model_validate(step.calls[0].args)
            except ValidationError:
                raise InvalidAIResponse from None
        if not step.calls or count + len(step.calls) > ctx.settings.agent_max_calls:
            break
        if any(call.name == END_TOOL for call in step.calls):
            raise InvalidAIResponse
        observations = []
        for call in step.calls:
            check()
            if monotonic() >= deadline:
                raise AIUnavailable("The assistant reached its time limit. Try a more focused question.")
            count += 1
            tool = TOOLS.get(call.name)
            signature = json.dumps([call.name, call.args], sort_keys=True)
            event_name = call.name if tool else "invalid_tool"
            label = tool.label if tool else "Rejected an unavailable tool"
            output = {"error": "That tool is unavailable"}
            status = "failed"
            if tool:
                try:
                    args = tool.schema.model_validate(call.args)
                    signature = json.dumps([call.name, args.model_dump(mode="json")], sort_keys=True)
                    if signature in seen:
                        raise RepeatedTool
                    value = tool.execute(ctx, args)
                except RepeatedTool:
                    output = {"error": "That tool request already ran. Use the prior result or finish."}
                except ValidationError:
                    output = {"error": "Tool arguments did not match the required fields and types."}
                except (ValueError, HTTPException):
                    output = {"error": "The request could not be used. Narrow matching records or clarify missing information."}
                else:
                    output = value.model
                    status = "proposed" if call.name == "prepare_changes" else "completed"
                    if value.block:
                        state.blocks.append(value.block)
                        state.periods.extend(find_periods(value.block.data))
            seen.add(signature)
            observations.append((call, output))
            state.events.append(ToolEvent(tool=event_name, label=label, status=status))
            publish(state.events)
        planner.observe(observations)
    raise AIUnavailable("The assistant reached its execution limit. Try dividing the request into smaller steps.")


def respond(ctx: ToolContext, conversation_id: str, run_id: str, question: str) -> tuple[Message, Approval | None]:
    db, owner = ctx.db, ctx.user_id
    question = redact(question, ctx.settings)
    state = Run()

    def check() -> None:
        if not memory.running(db, owner, conversation_id, run_id):
            raise HTTPException(status_code=409, detail={"code": "agent_cancelled", "message": "The request was cancelled."})
        db.commit()

    def publish(events: list[ToolEvent]) -> None:
        db.execute(update(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == owner,
                   Conversation.run_id == run_id).values(run_activity=[event.model_dump() for event in events]))
        db.commit()

    try:
        history = memory.recent_context(db, conversation_id, ctx.settings)
        planner = create_planner(ctx, question, history)
        finish = run_tools(ctx, planner, state, check=check, publish=publish)
        if not memory.release(db, owner, conversation_id, run_id):
            db.rollback()
            check()
    except (AIUnavailable, InvalidAIResponse, HTTPException) as error:
        db.rollback()
        if memory.release(db, owner, conversation_id, run_id):
            message = error.message if isinstance(error, AIUnavailable) else "The assistant could not complete this request."
            db.add(Message(conversation_id=conversation_id, role="event", text=message,
                           details=state.details("failed") | {"blocks": []}))
            db.commit()
        if isinstance(error, HTTPException):
            raise
        message = error.message if isinstance(error, AIUnavailable) else "The provider returned an invalid response. Try again."
        status = error.status_code if isinstance(error, AIUnavailable) else 503
        raise HTTPException(status, detail={"code": "agent_unavailable", "message": message}) from None
    except Exception:
        db.rollback()
        if memory.release(db, owner, conversation_id, run_id):
            db.commit()
        raise

    approval = None
    if ctx.proposal and not finish.clarification:
        db.execute(update(Approval).where(Approval.conversation_id == conversation_id,
                   Approval.user_id == owner, Approval.status == "pending").values(status="cancelled"))
        draft = ctx.proposal
        approval = Approval(user_id=owner, conversation_id=conversation_id, actions=draft["actions"],
                            preview=draft["preview"], snapshots=draft["snapshots"],
                            expires_at=utc_now() + timedelta(minutes=ctx.settings.agent_approval_minutes),
                            result={"check_budget": draft["check_budget"]})
        db.add(approval)
        db.flush()

    answer = redact(finish.message, ctx.settings)
    failed = any(event.status == "failed" for event in state.events)
    if approval:
        answer = "Review the proposed changes below and choose whether to approve them."
    elif failed and not state.blocks and not finish.clarification:
        answer = "I couldn't verify a result. Try narrowing the request or identifying the record more precisely."
    elif _FINANCIAL_CLAIM.search(answer):
        answer = "Review the verified figures below." if state.blocks else "What financial period or record should I check?"
    status = "proposed" if approval else "clarification" if finish.clarification else "completed"
    db.add(Message(conversation_id=conversation_id, role="user", text=question))
    reply = Message(conversation_id=conversation_id, role="assistant", text=answer,
                    details=state.details(status) | ({"approval_id": approval.id} if approval else {}))
    db.add(reply)
    db.commit()
    return reply, approval
