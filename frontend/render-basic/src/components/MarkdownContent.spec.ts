/**
 * 作用：
 *   验证 cite 详情会在 FAQ 结构化载荷存在时切换到交互式问答视图，
 *   并在无结构化载荷时保持原有 Markdown 来源详情回退。
 *
 * 调用场景：
 *   前端调整 `MarkdownContent.vue` 的 cite companion 渲染分支后，通过 vitest 运行本文件做回归验证。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";

import MarkdownContent from "./MarkdownContent.vue";

const { typesetElementMock } = vi.hoisted(() => ({
  typesetElementMock: vi.fn(async () => undefined),
}));

vi.mock("../composables/useMathJax", () => ({
  typesetElement: typesetElementMock,
}));

describe("MarkdownContent cite companion", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    typesetElementMock.mockClear();
  });

  it("会在 FAQ cite 详情中显示问题，并允许展开答案", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F0001]",
        citationSources: [
          {
            cite_id: "F0001",
            strategy_name: "faq",
            source_tag: "faq",
            content_type: "概念辨析问答",
            preview_text: "什么是自由度？",
            full_text: "### 问题\n\n什么是自由度？",
            structured_payload: {
              kind: "faq",
              question: "什么是自由度？",
              answer: "自由度表示描述系统状态所需的独立变量个数。",
            },
          },
        ],
      },
    });

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    expect(document.body.textContent).toContain("什么是自由度？");
    expect(document.body.textContent).not.toContain("自由度表示描述系统状态所需的独立变量个数。");

    const toggleButton = document.body.querySelector(
      ".citation-faq-toggle"
    ) as HTMLButtonElement | null;
    expect(toggleButton?.textContent).toContain("显示答案");

    toggleButton?.click();
    await flushPromises();

    expect(document.body.textContent).toContain("自由度表示描述系统状态所需的独立变量个数。");
  });

  it("会在非 FAQ cite 详情中回退到原有 Markdown 来源详情", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F0002]",
        citationSources: [
          {
            cite_id: "F0002",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "普通来源预览",
            full_text: "### 普通来源\n\n普通来源正文。",
          },
        ],
      },
    });

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    expect(document.body.textContent).toContain("普通来源正文。");
    expect(document.body.querySelector(".citation-faq-content")).toBeNull();
  });

  it("只会展示当前被点击 cite 对应 fragment 的 provenance", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F0001][cite:F0002]",
        citationSources: [
          {
            cite_id: "F0001",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "第一个来源预览",
            full_text: "第一个来源正文。",
            source_subtitle_ids: ["sub_0001"],
            source_slide_ids: ["slide_0001"],
            source_subtitles: [
              {
                subtitle_id: "sub_0001",
                start_ts: 0,
                end_ts: 12,
                text: "第一条字幕",
                explanation: "第一条字幕的解释。",
                omission_reason: null,
              },
            ],
            source_slides: [
              {
                slide_id: "slide_0001",
                page_index: 1,
                vlm_summary: "第一页摘要",
                extracted_text: "第一页文字",
                visual_entities: [],
                formula_notes: [],
              },
            ],
          },
          {
            cite_id: "F0002",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "第二个来源预览",
            full_text: "第二个来源正文。",
            source_subtitle_ids: ["sub_0002"],
            source_slide_ids: ["slide_0002"],
            source_subtitles: [
              {
                subtitle_id: "sub_0002",
                start_ts: 12,
                end_ts: 24,
                text: "第二条字幕",
                explanation: "第二条字幕的解释。",
                omission_reason: null,
              },
            ],
            source_slides: [
              {
                slide_id: "slide_0002",
                page_index: 2,
                vlm_summary: "第二页摘要",
                extracted_text: "第二页文字",
                visual_entities: [],
                formula_notes: [],
              },
            ],
          },
        ],
      },
    });

    await flushPromises();
    const citeTokens = wrapper.findAll("[data-cite-token='true']");
    await citeTokens[0].trigger("click");
    await flushPromises();

    expect(document.body.textContent).toContain("第一条字幕");
    expect(document.body.textContent).toContain("第一条字幕的解释。");
    expect(document.body.textContent).toContain("slide_0001");
    expect(document.body.textContent).not.toContain("第二条字幕");
    expect(document.body.textContent).not.toContain("slide_0002");
  });
});
