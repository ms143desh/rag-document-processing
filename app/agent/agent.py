import logging
import time

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage

from app.agent.tools import build_tools, truncate
from app.errors import AppError
from app.llm.factory import message_text
from app.llm.prompts import AGENT_SYSTEM
from app.schemas.api import AgentResponse, AgentStep

logger = logging.getLogger(__name__)


class DocumentAgent:
    """Minimal tool-calling loop on top of `bind_tools` (provider-agnostic, bounded iterations)."""

    def __init__(self, services, max_iterations: int = 5):
        self.services = services
        self.max_iterations = max_iterations

    def run(self, instruction: str, document_ids: list[str] | None = None) -> AgentResponse:
        started = time.perf_counter()
        llm = self.services.llm
        tools = build_tools(self.services, document_ids)
        by_name = {t.name: t for t in tools}
        model = llm.chat_model.bind_tools(tools)

        human = instruction
        if document_ids:
            human += f"\n\n(Only use these documents: {', '.join(document_ids)})"
        messages: list[BaseMessage] = [
            SystemMessage(AGENT_SYSTEM.format(max_iterations=self.max_iterations)),
            HumanMessage(human),
        ]
        steps: list[AgentStep] = []

        def done(output: str) -> AgentResponse:
            return AgentResponse(
                output=output,
                steps=steps,
                model=llm.label,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )

        for _ in range(self.max_iterations + 1):
            ai = llm.invoke(model, messages)
            messages.append(ai)
            if not ai.tool_calls:
                return done(message_text(ai).strip())
            if len(steps) >= self.max_iterations:
                break
            for call in ai.tool_calls:
                tool = by_name.get(call["name"])
                try:
                    output = str(tool.invoke(call["args"])) if tool else f"Unknown tool '{call['name']}'"
                except AppError as e:
                    output = f"Tool error: {e.detail or e.error}"
                except Exception as e:
                    output = f"Tool error: {e}"
                output = truncate(output)
                logger.info("Agent tool call: %s", call["name"])
                messages.append(ToolMessage(content=output, tool_call_id=call["id"]))
                steps.append(AgentStep(tool=call["name"], tool_input=call["args"], output_preview=output[:500]))
        return done(f"Stopped after reaching the maximum of {self.max_iterations} tool calls without a final answer.")
