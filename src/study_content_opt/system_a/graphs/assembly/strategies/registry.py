"""教学策略注册表模块。

作用：
    维护策略实例的注册顺序、名称索引和默认策略集合。

调用场景：
    编排器、执行器和渲染器都通过注册表读取策略元数据与执行对象。
"""

from __future__ import annotations

from study_content_opt.config import AppSettings
from study_content_opt.system_a.graphs.assembly.models import InputScope
from study_content_opt.system_a.graphs.assembly.strategies.base import TeachingStrategy
from study_content_opt.system_a.graphs.assembly.strategies.concept_motivation import (
    ConceptMotivationStrategy,
)
from study_content_opt.system_a.graphs.assembly.strategies.faq import FAQStrategy
from study_content_opt.system_a.graphs.assembly.strategies.intuitive_explanation import (
    IntuitiveExplanationStrategy,
)
from study_content_opt.system_a.graphs.assembly.strategies.multi_perspective import (
    MultiPerspectiveStrategy,
)
from study_content_opt.system_a.graphs.assembly.strategies.quiz import QuizStrategy
from study_content_opt.system_a.graphs.assembly.strategies.rhetorical_question import (
    RhetoricalQuestionStrategy,
)
from study_content_opt.system_a.graphs.assembly.strategies.statement import StatementStrategy
from study_content_opt.system_a.graphs.assembly.strategies.worked_example import (
    WorkedExampleStrategy,
)

MANDATORY_PERIOD_STRATEGY_NAMES: tuple[str, ...] = ("statement",)


class StrategyRegistry:
    """教学策略注册表。

    作用：
        为框架提供按名称查找、按注册顺序遍历和生成 prompt 策略目录等能力。

    调用场景：
        assembly 子图在编排、执行和机械排序 before/after 片段时都会使用。
    """

    def __init__(self, strategies: list[TeachingStrategy] | None = None) -> None:
        """使用给定策略列表初始化注册表。"""

        self._strategies: dict[str, TeachingStrategy] = {}
        for strategy in strategies or []:
            self.register(strategy)

    def register(self, strategy: TeachingStrategy) -> None:
        """注册一个策略实例。"""

        self._strategies[strategy.name] = strategy

    def get(self, name: str) -> TeachingStrategy:
        """按名称获取策略实例。"""

        try:
            return self._strategies[name]
        except KeyError:
            raise KeyError(
                f"Strategy '{name}' not found in registry. "
                f"Available: {list(self._strategies)}"
            ) from None

    def list_all(self) -> list[TeachingStrategy]:
        """按注册顺序返回全部策略。"""

        return list(self._strategies.values())

    def names(self) -> list[str]:
        """返回全部已注册策略名。"""

        return list(self._strategies)

    def build_catalog_for_prompt(
        self,
        *,
        input_scope: InputScope | None = None,
        automatic_assignment_enabled: bool | None = None,
    ) -> str:
        """渲染给 LLM-A 使用的策略目录。

        关键输入输出：
            可按策略作用域和默认自动分配资格过滤；输出为 prompt 中的策略目录文本。
        """

        return "\n".join(
            (
                f"- name: {item.name}\n"
                f"  input_scope: {item.input_scope}\n"
                f"  output_placement: {item.output_placement}\n"
                f"  description: {item.description}\n"
                f"  applicability_hint: {item.applicability_hint}"
            )
            for item in self.list_all()
            if (input_scope is None or item.input_scope == input_scope)
            and (
                automatic_assignment_enabled is None
                or getattr(item, "automatic_assignment_enabled", True)
                is automatic_assignment_enabled
            )
        )


def build_default_strategy_registry(settings: AppSettings) -> StrategyRegistry:
    """构建 MVP 默认策略注册表。"""

    return StrategyRegistry(
        [
            StatementStrategy(settings),
            ConceptMotivationStrategy(settings),
            IntuitiveExplanationStrategy(settings),
            WorkedExampleStrategy(settings),
            RhetoricalQuestionStrategy(settings),
            MultiPerspectiveStrategy(settings),
            FAQStrategy(settings),
            QuizStrategy(settings),
            # 暂时跳过 overview 策略，避免其进入后续编排与执行链路。
            # OverviewStrategy(settings),
        ]
    )
