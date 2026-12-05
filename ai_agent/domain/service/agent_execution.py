from __future__ import annotations

import asyncio
import inspect
import json
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from agents import Agent, ModelSettings, Runner
from agents.exceptions import (
    InputGuardrailTripwireTriggered,
    MaxTurnsExceeded,
    OutputGuardrailTripwireTriggered,
    ToolInputGuardrailTripwireTriggered,
    ToolOutputGuardrailTripwireTriggered,
)
from openai.types.shared.reasoning import Reasoning

from ai_agent.domain.service.safety import SafetyPolicy
from ai_agent.domain.valueobject.agent_execution import (
    AgentRun,
    AgentRunStatus,
    Report,
    ToolCall,
    ToolResult,
)
from ai_agent.domain.valueobject.execution_usage import ExecutionUsage
from lib.llm.valueobject.config import ModelDefaults


class AgentExecutionService:
    """OpenAI Agents SDKによる単一依頼のAgent実行を管理するサービス。

    Runnerへの委譲、Tool Call/Resultの追跡、上限ターン数とタイムアウトの適用、
    失敗時の構造化された結果作成を担当します。実行履歴はDBへ保存せず、後続の
    履歴保存やUIへ渡せるAgentRunとして返します。
    """

    def __init__(
        self,
        name: str,
        instructions: str,
        tools: Iterable[Any] = (),
        input_guardrails: Iterable[Any] = (),
        output_guardrails: Iterable[Any] = (),
        model: str = ModelDefaults.AI_AGENT.model,
        runner: Any = Runner,
        safety_policy: SafetyPolicy | None = None,
        domain: str = "",
    ) -> None:
        self.safety_policy = safety_policy or SafetyPolicy()
        tool_list = list(tools)
        self.domain = domain
        if any(getattr(tool, "agent_domain", "") != domain for tool in tool_list):
            raise ValueError("Tool domain does not match Agent domain")
        self.registered_tools = tuple(tool.name for tool in tool_list)
        if len(set(self.registered_tools)) != len(self.registered_tools):
            raise ValueError("Tool names must be unique")
        self.tool_types = {
            tool.name: getattr(tool, "agent_tool_type", "function")
            for tool in tool_list
        }
        self._attach_tool_guardrails(tool_list)
        model_settings = ModelSettings()
        if model == ModelDefaults.AI_AGENT.model:
            model_settings = ModelSettings(
                reasoning=Reasoning(
                    effort=ModelDefaults.AI_AGENT.reasoning_effort,
                )
            )
        self.agent = Agent(
            name=name,
            instructions=instructions,
            model=model,
            model_settings=model_settings,
            tools=tool_list,
            input_guardrails=[
                self.safety_policy.input_guardrail(),
                *list(input_guardrails),
            ],
            output_guardrails=[
                self.safety_policy.output_guardrail(),
                *list(output_guardrails),
            ],
        )
        self.runner = runner

    async def run(
        self,
        input_text: str,
        *,
        max_turns: int = 10,
        timeout_seconds: float | None = 30.0,
    ) -> AgentRun:
        """1件の入力をAgentへ渡し、Tool Chainの実行結果を返します。

        Args:
            input_text: Agentが解釈するユーザー入力。
            max_turns: AgentがTool実行を継続できる最大ターン数。
            timeout_seconds: 実行全体の制限時間。Noneの場合は制限しません。

        Returns:
            成功・遮断・失敗・タイムアウトのいずれかを含むAgentRun。

        Raises:
            ValueError: 入力が空、または上限値が不正な場合。
        """
        self._validate_input(input_text, max_turns, timeout_seconds)
        input_check = self.safety_policy.check_input(input_text)
        if not input_check.allowed:
            return self._build_run(
                run_id=str(uuid4()),
                input_text=input_text,
                max_turns=max_turns,
                started_at=datetime.now(timezone.utc),
                status=AgentRunStatus.BLOCKED,
                error=input_check.reason,
            )
        started_at = datetime.now(timezone.utc)
        tool_calls: tuple[ToolCall, ...] = ()
        tool_results: tuple[ToolResult, ...] = ()
        usage = None

        try:
            result = self.runner.run(
                self.agent,
                input_text,
                max_turns=max_turns,
            )
            if inspect.isawaitable(result):
                if timeout_seconds is None:
                    result = await result
                else:
                    result = await asyncio.wait_for(result, timeout_seconds)

            tool_calls, tool_results = self._extract_tool_trace(result)
            error = self._trace_guardrail_error(tool_calls, tool_results)
            output = self._serialize_output(result.final_output)
            if error is None:
                output_check = self.safety_policy.check_output(output)
                error = output_check.reason if not output_check.allowed else None
            status = AgentRunStatus.BLOCKED if error else AgentRunStatus.COMPLETED
            if status is AgentRunStatus.BLOCKED:
                output = None
            turns = len(getattr(result, "raw_responses", ()))
            usage = self._extract_usage(result)
        except (
            InputGuardrailTripwireTriggered,
            OutputGuardrailTripwireTriggered,
            ToolInputGuardrailTripwireTriggered,
            ToolOutputGuardrailTripwireTriggered,
        ) as exception:
            status = AgentRunStatus.BLOCKED
            error = self._exception_message(exception)
            output = None
            turns = 0
        except MaxTurnsExceeded as exception:
            status = AgentRunStatus.MAX_TURNS_EXCEEDED
            error = self._exception_message(
                exception, "Agentの最大ターン数に達しました"
            )
            output = None
            turns = max_turns
        except TimeoutError as exception:
            status = AgentRunStatus.TIMED_OUT
            error = self._exception_message(
                exception, "Agent実行がタイムアウトしました"
            )
            output = None
            turns = 0
        except Exception as exception:
            status = AgentRunStatus.FAILED
            error = self._exception_message(exception)
            output = None
            turns = 0

        completed_at = datetime.now(timezone.utc)
        report = Report(
            domain=self.domain,
            registered_tools=self.registered_tools,
            output=output,
            status=status,
            tool_calls=tool_calls,
            tool_results=tool_results,
            turns=turns,
            error=error,
        )
        return AgentRun(
            domain=self.domain,
            registered_tools=self.registered_tools,
            run_id=str(uuid4()),
            input_text=input_text,
            max_turns=max_turns,
            status=status,
            started_at=started_at,
            completed_at=completed_at,
            tool_calls=tool_calls,
            tool_results=tool_results,
            report=report,
            usage=usage,
        )

    def run_sync(
        self,
        input_text: str,
        *,
        max_turns: int = 10,
        timeout_seconds: float | None = 30.0,
    ) -> AgentRun:
        """同期呼び出し用の薄いラッパーとしてAgent実行を返します。"""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(
                self.run(
                    input_text,
                    max_turns=max_turns,
                    timeout_seconds=timeout_seconds,
                )
            )
        raise RuntimeError("イベントループ実行中はrun()をawaitしてください")

    async def stream(
        self,
        input_text: str,
        *,
        max_turns: int = 10,
        timeout_seconds: float | None = 30.0,
    ):
        """Agentの意味イベントをTool単位で逐次返します。"""
        self._validate_input(input_text, max_turns, timeout_seconds)
        run_id = str(uuid4())
        started_at = datetime.now(timezone.utc)
        tool_calls: tuple[ToolCall, ...] = ()
        tool_results: tuple[ToolResult, ...] = ()
        usage = None
        yield {"type": "run.started", "run_id": run_id}

        input_check = self.safety_policy.check_input(input_text)
        if not input_check.allowed:
            run = self._build_run(
                run_id=run_id,
                input_text=input_text,
                max_turns=max_turns,
                started_at=started_at,
                status=AgentRunStatus.BLOCKED,
                error=input_check.reason,
            )
            yield {
                "type": "report.completed",
                "run_id": run_id,
                "status": run.status.value,
                "output": None,
                "error": run.report.error,
                "run": run,
            }
            return

        result = None
        try:
            result = self.runner.run_streamed(
                self.agent,
                input_text,
                max_turns=max_turns,
            )
            if inspect.isawaitable(result):
                result = await result
            names_by_call_id: dict[str, str] = {}
            sequence = 0

            async def consume_events():
                nonlocal sequence
                async for stream_event in result.stream_events():
                    event = self._stream_event(stream_event, names_by_call_id, sequence)
                    if event is not None:
                        if event["type"] == "tool.selected":
                            sequence = event["sequence"]
                        yield event

            if timeout_seconds is None:
                async for event in consume_events():
                    yield event
            else:
                async with asyncio.timeout(timeout_seconds):
                    async for event in consume_events():
                        yield event

            tool_calls, tool_results = self._extract_tool_trace(result)
            error = self._trace_guardrail_error(tool_calls, tool_results)
            output = self._serialize_output(result.final_output)
            if error is None:
                output_check = self.safety_policy.check_output(output)
                error = output_check.reason if not output_check.allowed else None
            status = AgentRunStatus.BLOCKED if error else AgentRunStatus.COMPLETED
            if status is AgentRunStatus.BLOCKED:
                output = None
            turns = len(getattr(result, "raw_responses", ()))
            usage = self._extract_usage(result)
        except (
            InputGuardrailTripwireTriggered,
            OutputGuardrailTripwireTriggered,
            ToolInputGuardrailTripwireTriggered,
            ToolOutputGuardrailTripwireTriggered,
        ) as exception:
            if result is not None:
                tool_calls, tool_results = self._extract_tool_trace(result)
            status = AgentRunStatus.BLOCKED
            error = self._exception_message(exception)
            output = None
            turns = 0
        except MaxTurnsExceeded as exception:
            if result is not None:
                tool_calls, tool_results = self._extract_tool_trace(result)
            status = AgentRunStatus.MAX_TURNS_EXCEEDED
            error = self._exception_message(
                exception, "Agentの最大ターン数に達しました"
            )
            output = None
            turns = max_turns
        except TimeoutError as exception:
            if result is not None:
                tool_calls, tool_results = self._extract_tool_trace(result)
            status = AgentRunStatus.TIMED_OUT
            error = self._exception_message(
                exception, "Agent実行がタイムアウトしました"
            )
            output = None
            turns = 0
        except Exception as exception:
            if result is not None:
                tool_calls, tool_results = self._extract_tool_trace(result)
            status = AgentRunStatus.FAILED
            error = self._exception_message(exception)
            output = None
            turns = 0

        completed_at = datetime.now(timezone.utc)
        report = Report(
            domain=self.domain,
            registered_tools=self.registered_tools,
            output=output,
            status=status,
            tool_calls=tool_calls,
            tool_results=tool_results,
            turns=turns,
            error=error,
        )
        run = AgentRun(
            domain=self.domain,
            registered_tools=self.registered_tools,
            run_id=run_id,
            input_text=input_text,
            max_turns=max_turns,
            status=status,
            started_at=started_at,
            completed_at=completed_at,
            tool_calls=tool_calls,
            tool_results=tool_results,
            report=report,
            usage=usage,
        )
        yield {
            "type": "report.completed",
            "run_id": run_id,
            "status": status.value,
            "output": output,
            "error": error,
            "run": run,
        }

    @classmethod
    def _stream_event(
        cls, stream_event: Any, names_by_call_id: dict[str, str], sequence: int
    ) -> dict[str, Any] | None:
        if getattr(stream_event, "type", "") != "run_item_stream_event":
            return None
        item = getattr(stream_event, "item", None)
        raw_item = getattr(item, "raw_item", None)
        if getattr(stream_event, "name", "") == "tool_called":
            call_id = cls._raw_value(raw_item, "call_id") or cls._raw_value(
                raw_item, "id", ""
            )
            name = cls._raw_value(raw_item, "name", "")
            names_by_call_id[call_id] = name
            arguments = cls._parse_arguments(
                cls._raw_value(raw_item, "arguments", "{}")
            )
            sequence += 1
            return {
                "type": "tool.selected",
                "call_id": call_id,
                "tool_name": name,
                "arguments": arguments,
                "sequence": sequence,
            }
        if getattr(stream_event, "name", "") != "tool_output":
            return None
        call_id = cls._raw_value(raw_item, "call_id") or cls._raw_value(
            raw_item, "id", ""
        )
        tool_error = cls._raw_value(raw_item, "error", None)
        output = getattr(item, "output", None)
        if output is None:
            output = cls._raw_value(raw_item, "output", None)
        succeeded = cls._tool_succeeded(output, tool_error)
        return {
            "type": "tool.completed" if succeeded else "tool.failed",
            "call_id": call_id,
            "tool_name": names_by_call_id.get(call_id, ""),
            "sequence": sequence,
            "output": cls._serialize_output(output),
            "error": str(tool_error) if tool_error is not None else None,
        }

    @staticmethod
    def _validate_input(
        input_text: str, max_turns: int, timeout_seconds: float | None
    ) -> None:
        if not isinstance(input_text, str) or not input_text.strip():
            raise ValueError("input_text must not be empty")
        if max_turns < 1:
            raise ValueError("max_turns must be greater than zero")
        if timeout_seconds is not None and timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")

    def _trace_guardrail_error(
        self,
        tool_calls: tuple[ToolCall, ...],
        tool_results: tuple[ToolResult, ...],
    ) -> str | None:
        """抽出済みのTool履歴を再確認し、最初の違反理由を返します。"""
        for call in tool_calls:
            result = self.safety_policy.check_tool_arguments(call.name, call.arguments)
            if not result.allowed:
                return result.reason
        for tool_result in tool_results:
            result = self.safety_policy.check_tool_result(
                tool_result.name, tool_result.output
            )
            if not result.allowed:
                return result.reason
            if tool_result.error:
                error_result = self.safety_policy.check_tool_result(
                    tool_result.name, {"error": tool_result.error}
                )
                if not error_result.allowed:
                    return error_result.reason
        return None

    def _attach_tool_guardrails(self, tools: list[Any]) -> None:
        """SDKのFunction Toolへ共通のTool入出力ガードレールを追加します。"""
        for tool in tools:
            if not hasattr(tool, "tool_input_guardrails"):
                continue
            input_guardrails = list(getattr(tool, "tool_input_guardrails", None) or [])
            input_names = {
                guardrail.get_name()
                for guardrail in input_guardrails
                if hasattr(guardrail, "get_name")
            }
            if "safety_tool_input" not in input_names:
                input_guardrails.append(self.safety_policy.tool_input_guardrail())
            tool.tool_input_guardrails = input_guardrails

            output_guardrails = list(
                getattr(tool, "tool_output_guardrails", None) or []
            )
            output_names = {
                guardrail.get_name()
                for guardrail in output_guardrails
                if hasattr(guardrail, "get_name")
            }
            if "safety_tool_output" not in output_names:
                output_guardrails.append(self.safety_policy.tool_output_guardrail())
            tool.tool_output_guardrails = output_guardrails

    def _build_run(
        self,
        *,
        run_id: str,
        input_text: str,
        max_turns: int,
        started_at: datetime,
        status: AgentRunStatus,
        error: str | None,
        output: Any = None,
        tool_calls: tuple[ToolCall, ...] = (),
        tool_results: tuple[ToolResult, ...] = (),
        turns: int = 0,
    ) -> AgentRun:
        """実行状態とレポートを同じ内容で組み立てます。"""
        completed_at = datetime.now(timezone.utc)
        report = Report(
            domain=self.domain,
            registered_tools=self.registered_tools,
            output=output,
            status=status,
            tool_calls=tool_calls,
            tool_results=tool_results,
            turns=turns,
            error=error,
        )
        return AgentRun(
            domain=self.domain,
            registered_tools=self.registered_tools,
            run_id=run_id,
            input_text=input_text,
            max_turns=max_turns,
            status=status,
            started_at=started_at,
            completed_at=completed_at,
            tool_calls=tool_calls,
            tool_results=tool_results,
            report=report,
        )

    @staticmethod
    def _raw_value(raw_item: Any, name: str, default: Any = None) -> Any:
        """SDKの辞書形式とオブジェクト形式のraw itemから値を読む。"""
        if isinstance(raw_item, dict):
            return raw_item.get(name, default)
        return getattr(raw_item, name, default)

    @classmethod
    def _extract_usage(cls, result: Any) -> dict[str, int] | None:
        """取得できた応答単位のトークン数を合算し、未取得とゼロを区別する。"""
        totals = ExecutionUsage()
        for response in getattr(result, "raw_responses", ()):
            usage = cls._raw_value(response, "usage")
            if usage is None:
                continue
            values = {
                name: cls._raw_value(usage, name)
                for name in (
                    "input_tokens",
                    "output_tokens",
                    "total_tokens",
                    "requests",
                )
            }
            totals = totals.add(ExecutionUsage.from_mapping(values))
        return totals.to_dict() or None

    def _extract_tool_trace(
        self, result: Any
    ) -> tuple[tuple[ToolCall, ...], tuple[ToolResult, ...]]:
        calls: list[ToolCall] = []
        results: list[ToolResult] = []
        names_by_call_id: dict[str, str] = {}

        for item in getattr(result, "new_items", ()):
            raw_item = getattr(item, "raw_item", None)
            item_type = getattr(item, "type", "")
            if item_type == "tool_call_item":
                call_id = self._raw_value(raw_item, "call_id") or self._raw_value(
                    raw_item, "id", ""
                )
                name = self._raw_value(raw_item, "name", "")
                names_by_call_id[call_id] = name
                calls.append(
                    ToolCall(
                        domain=self.domain,
                        tool_type=self.tool_types.get(name, "unknown"),
                        call_id=call_id,
                        name=name,
                        arguments=self._parse_arguments(
                            self._raw_value(raw_item, "arguments", "{}")
                        ),
                        sequence=len(calls) + 1,
                    )
                )
            elif item_type == "tool_call_output_item":
                call_id = self._raw_value(raw_item, "call_id") or self._raw_value(
                    raw_item, "id", ""
                )
                tool_error = self._raw_value(raw_item, "error", None)
                output = getattr(item, "output", None)
                if output is None:
                    output = self._raw_value(raw_item, "output", None)
                results.append(
                    ToolResult(
                        domain=self.domain,
                        tool_type=self.tool_types.get(
                            names_by_call_id.get(call_id, ""), "unknown"
                        ),
                        call_id=call_id,
                        name=names_by_call_id.get(call_id, ""),
                        output=self._serialize_output(output),
                        succeeded=self._tool_succeeded(output, tool_error),
                        sequence=len(results) + 1,
                        error=(str(tool_error) if tool_error is not None else None),
                    )
                )

        return tuple(calls), tuple(results)

    @staticmethod
    def _tool_succeeded(output: Any, error: Any) -> bool:
        """SDKエラーとTool自身が返した失敗フラグを区別せず失敗として扱う。"""
        if error is not None:
            return False
        if isinstance(output, str):
            try:
                output = json.loads(output)
            except (TypeError, ValueError):
                return True
        return not (isinstance(output, dict) and output.get("success") is False)

    @staticmethod
    def _parse_arguments(arguments: Any) -> dict[str, Any]:
        if isinstance(arguments, dict):
            return arguments
        if not isinstance(arguments, str):
            return {"_raw": arguments}
        try:
            parsed = json.loads(arguments)
        except json.JSONDecodeError:
            return {"_raw": arguments}
        return parsed if isinstance(parsed, dict) else {"_raw": parsed}

    @staticmethod
    def _serialize_output(output: Any) -> Any:
        if hasattr(output, "model_dump"):
            return output.model_dump(mode="json")
        return output

    @staticmethod
    def _exception_message(exception: Exception, fallback: str | None = None) -> str:
        return str(exception) or fallback or exception.__class__.__name__
