/**
 * 作用：
 *   验证 period 内 Quiz 练习卡支持单选作答、提示和独立反馈。
 *
 * 调用场景：
 *   前端接入 interactive blocks 后，通过 vitest 运行本文件做交互回归验证。
 */

import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import QuizInteractiveBlock from "./QuizInteractiveBlock.vue";
import type { ViewerQuizInteractiveBlock } from "../types";

function buildQuizBlock(): ViewerQuizInteractiveBlock {
  return {
    kind: "quiz",
    block_id: "interactive_period_001_001",
    period_id: "period_001",
    cite_id: "F0002",
    title: "检查自由度理解",
    structured_payload: {
      kind: "quiz",
      title: "检查自由度理解",
      purpose: "确认学生能区分自由度和样本数量。",
      questions: [
        {
          question_id: "q1",
          question_type: "single_choice",
          prompt: "自由度主要描述什么？",
          options: [
            { option_id: "A", text: "独立变量个数" },
            { option_id: "B", text: "样本总数" },
            { option_id: "C", text: "章节页数" },
          ],
          correct_option_id: "A",
          hint: "关注“独立”这个关键词。",
          explanation: "自由度描述系统状态所需的独立变量个数。",
        },
        {
          question_id: "q2",
          question_type: "single_choice",
          prompt: "自由度和样本数量一定相同吗？",
          options: [
            { option_id: "A", text: "一定相同" },
            { option_id: "B", text: "不一定相同" },
          ],
          correct_option_id: "B",
          hint: null,
          explanation: "估计参数后，自由度可能小于样本数量。",
        },
      ],
    },
    citation_source: {
      cite_id: "F0002",
      strategy_name: "quiz",
      source_tag: "quiz",
      content_type: "快速理解检查",
      category_label: "练习",
      preview_text: "检查自由度理解",
      full_text: "兼容文本",
      source_subtitle_ids: [],
      source_slide_ids: [],
      source_subtitles: [],
      source_slides: [],
    },
  };
}

describe("QuizInteractiveBlock", () => {
  it("默认隐藏解析，并在作答后展示单题反馈", async () => {
    const wrapper = mount(QuizInteractiveBlock, {
      props: {
        block: buildQuizBlock(),
      },
    });

    expect(wrapper.text()).toContain("检查自由度理解");
    expect(wrapper.text()).toContain("自由度主要描述什么？");
    expect(wrapper.text()).not.toContain("自由度描述系统状态所需的独立变量个数。");

    await wrapper.get("input[value='B']").setValue();

    expect(wrapper.text()).toContain("未答对");
    expect(wrapper.text()).toContain("自由度描述系统状态所需的独立变量个数。");
    expect(wrapper.text()).not.toContain("估计参数后，自由度可能小于样本数量。");
  });

  it("提示需要用户显式展开，且多小问作答状态相互独立", async () => {
    const wrapper = mount(QuizInteractiveBlock, {
      props: {
        block: buildQuizBlock(),
      },
    });

    expect(wrapper.text()).not.toContain("关注“独立”这个关键词。");

    await wrapper.get(".quiz-hint-toggle").trigger("click");
    expect(wrapper.text()).toContain("关注“独立”这个关键词。");

    const secondQuestionCorrect = wrapper.find("input[name='q2'][value='B']");
    await secondQuestionCorrect.setValue();

    expect(wrapper.text()).toContain("答对了");
    expect(wrapper.text()).toContain("估计参数后，自由度可能小于样本数量。");
    expect(wrapper.text()).not.toContain("自由度描述系统状态所需的独立变量个数。");
  });

  it("稳定打乱选项展示顺序，且不改写原始 quiz payload", () => {
    const quizBlock = buildQuizBlock();
    const originalOptionIds = quizBlock.structured_payload.questions[0].options.map(
      (option) => option.option_id,
    );
    const originalPayload = JSON.stringify(quizBlock.structured_payload);

    const firstWrapper = mount(QuizInteractiveBlock, {
      props: {
        block: quizBlock,
      },
    });
    const secondWrapper = mount(QuizInteractiveBlock, {
      props: {
        block: quizBlock,
      },
    });

    const getFirstQuestionOptionIds = (wrapper: typeof firstWrapper): string[] =>
      wrapper
        .findAll(".quiz-question")[0]
        .findAll(".quiz-option-id")
        .map((optionId) => optionId.text());

    const firstOrder = getFirstQuestionOptionIds(firstWrapper);
    const secondOrder = getFirstQuestionOptionIds(secondWrapper);

    expect(firstOrder).not.toEqual(originalOptionIds);
    expect(firstOrder).toEqual(secondOrder);
    expect(JSON.stringify(quizBlock.structured_payload)).toBe(originalPayload);
  });

  it("选项打乱后仍按原始 option_id 判题", async () => {
    const wrapper = mount(QuizInteractiveBlock, {
      props: {
        block: buildQuizBlock(),
      },
    });

    await wrapper.get("input[name='q1'][value='A']").setValue();

    expect(wrapper.text()).toContain("答对了");
    expect(wrapper.text()).toContain("自由度描述系统状态所需的独立变量个数。");
  });
});
