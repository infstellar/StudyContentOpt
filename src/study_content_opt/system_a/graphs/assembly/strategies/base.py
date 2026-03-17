"""教学策略协议与基类模块。

作用：
    定义策略元数据协议，并提供基于 LLM 的共享执行骨架。

调用场景：
    具体策略继承这里的基类，registry 也依赖这里的协议做统一调度。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Protocol, runtime_checkable

from study_content_opt.config import AppSettings
from study_content_opt.providers.llm import build_text_model
from study_content_opt.system_a.graphs.assembly.models import (
    AllPeriodsStrategyContext,
    InputScope,
    Placement,
    SinglePeriodStrategyContext,
    StrategyContext,
    StrategyFragment,
)
from study_content_opt.system_a.graphs.assembly.prompts import build_strategy_execution_prompt
from study_content_opt.system_a.graphs.assembly.schemas import LLMStrategyFragmentResponse


@runtime_checkable
class TeachingStrategy(Protocol):
    """教学策略协议。

    作用：
        统一约束教学策略的注册元数据和运行入口，便于框架做机械编排与执行。

    调用场景：
        registry 和执行器只依赖该协议，不感知具体策略实现细节。
    """

    name: str
    input_scope: InputScope
    output_placement: Placement
    source_tag: str
    description: str
    applicability_hint: str
    integration_hint: str
    requires_raw_transcript: bool

    def run(self, context: StrategyContext) -> list[StrategyFragment]:
        """执行策略并返回一个或多个策略片段。"""


class BaseLLMTeachingStrategy(ABC):
    """基于 LLM 的教学策略基类。

    作用：
        复用模型调用、结构化解析和片段对象构建逻辑，让具体策略只关心教学意图和 prompt 任务描述。

    调用场景：
        MVP 内的陈述策略、反问策略和梗概策略都继承该基类。
    """

    name: str
    input_scope: InputScope
    output_placement: Placement
    source_tag: str
    description: str
    applicability_hint: str
    integration_hint: str
    requires_raw_transcript: bool = False

    def __init__(self, settings: AppSettings) -> None:
        """保存全局配置，供运行时创建模型实例。"""

        self.settings = settings

    @abstractmethod
    def build_task_instruction(self) -> str:
        """返回当前策略的专属任务说明。"""

    def run(self, context: StrategyContext) -> list[StrategyFragment]:
        """执行基于 LLM 的教学策略。"""

        if self.input_scope == "single_period" and not isinstance(
            context, SinglePeriodStrategyContext
        ):
            raise TypeError(f"{self.name} requires SinglePeriodStrategyContext.")
        if self.input_scope == "all_periods" and not isinstance(context, AllPeriodsStrategyContext):
            raise TypeError(f"{self.name} requires AllPeriodsStrategyContext.")

        model = build_text_model(self.settings).with_structured_output(LLMStrategyFragmentResponse)
        prompt = build_strategy_execution_prompt(
            strategy_name=self.name,
            description=self.description,
            applicability_hint=self.applicability_hint,
            source_tag=self.source_tag,
            task_instruction=self.build_task_instruction(),
            context=context,
        )
        result = model.invoke(prompt)
        period_id = (
            context.period.period_id
            if isinstance(context, SinglePeriodStrategyContext)
            else None
        )
        fragments: list[StrategyFragment] = []
        for item in result.fragments:
            content = item.content.strip()
            if not content:
                continue
            fragments.append(
                StrategyFragment(
                    strategy_name=self.name,
                    period_id=period_id,
                    content_type=item.content_type.strip() or self.name,
                    source_tag=self.source_tag,
                    content=content,
                )
            )
        return fragments
