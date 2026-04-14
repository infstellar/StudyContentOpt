/**
 * 作用：
 *   验证 slide 轻量文本组件会对公式 Markdown 做紧凑渲染，并在更新后触发 MathJax 排版。
 *
 * 调用场景：
 *   前端调整 Slides 面板和预览弹层的文本渲染逻辑后，通过 vitest 运行本文件做回归验证。
 */

import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";

import SlideTextContent from "./SlideTextContent.vue";

const { typesetElementMock } = vi.hoisted(() => ({
  typesetElementMock: vi.fn(async () => undefined),
}));

vi.mock("../composables/useMathJax", () => ({
  typesetElement: typesetElementMock,
}));

describe("SlideTextContent", () => {
  it("会把纯公式 fenced block 渲染为可供 MathJax 处理的展示公式", async () => {
    const wrapper = mount(SlideTextContent, {
      props: {
        content: "```markdown\n\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n```",
      },
    });

    await vi.dynamicImportSettled();

    expect(wrapper.html()).toContain("\\[");
    expect(wrapper.html()).not.toContain("```markdown");
    expect(typesetElementMock).toHaveBeenCalled();
  });

  it("会保留非公式代码块的原始语义", async () => {
    const wrapper = mount(SlideTextContent, {
      props: {
        content: "```python\nprint('slide code')\n```",
      },
    });

    await vi.dynamicImportSettled();

    expect(wrapper.html()).toContain("<code");
    expect(wrapper.html()).toContain("print('slide code')");
  });
});
