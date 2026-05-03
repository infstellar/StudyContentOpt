/**
 * 作用：
 *   验证 Slides 面板与 slide 预览弹层会使用一致的文本选择规则和渲染入口。
 *
 * 调用场景：
 *   前端调整 `App.vue` 中的 slide 展示逻辑后，通过 vitest 运行本文件做回归验证。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import App from "./App.vue";
import type { ViewerMaterial, ViewerMaterialSummary } from "./types";

const {
  fetchMaterialSummariesMock,
  fetchViewerMaterialMock,
  submitQuestionMock,
  typesetElementMock,
} = vi.hoisted(() => ({
  fetchMaterialSummariesMock: vi.fn<() => Promise<ViewerMaterialSummary[]>>(),
  fetchViewerMaterialMock: vi.fn<(materialKey: string) => Promise<ViewerMaterial>>(),
  submitQuestionMock: vi.fn(),
  typesetElementMock: vi.fn(async () => undefined),
}));

vi.mock("./api", () => ({
  fetchMaterialSummaries: fetchMaterialSummariesMock,
  fetchViewerMaterial: fetchViewerMaterialMock,
  submitQuestion: submitQuestionMock,
}));

vi.mock("./composables/useMathJax", () => ({
  typesetElement: typesetElementMock,
}));

function buildViewerMaterial(): ViewerMaterial {
  return {
    api_version: "test",
    material_key: "sample-course",
    material_id: "material_test",
    title: "Sample Material",
    capabilities: {
      question: true,
      feedback: false,
      annotation: false,
    },
    before_all_sections: [],
    periods: [
      {
        period_id: "period_001",
        title: "Period 1",
        teaching_goal: "验证 slide 回退渲染。",
        period_summary:
          "这一段先说明当前 period 的阅读目标，再概括本段如何通过正文和引用来源帮助用户建立整体理解。",
        topic_tags: ["test"],
        sections: [
          {
            section_id: "section_001",
            period_id: "period_001",
            placement: "within_period",
            order: 1,
            content: "正文",
            content_with_cite: "正文[cite:F0001]",
            renderer_type: "markdown_default",
            default_collapsed: false,
            source_tag: "statement",
            content_type: "正文讲解",
            citation_spans: [{ start: 0, end: 2, cite_ids: ["F0001"] }],
            citation_sources: [
              {
                cite_id: "F0001",
                strategy_name: "statement",
                source_tag: "statement",
                content_type: "正文讲解",
                preview_text: "引用预览",
                full_text: "引用全文",
                source_subtitle_ids: [],
                source_slide_ids: ["slide_001"],
                source_subtitles: [],
                source_slides: [
                  {
                    slide_id: "slide_001",
                    page_index: 1,
                    image_url: "/api/assets?path=.cache/slide_0001.png",
                    extracted_text: "\\(x^2 + y^2\\)",
                    vlm_summary: "",
                    visual_entities: [],
                    formula_notes: [],
                  },
                ],
              },
            ],
            source_fragment_ids: ["F0001"],
            source_strategies: ["statement"],
            source_tags: ["statement"],
            interaction_context: {
              material_id: "material_test",
              period_id: "period_001",
              section_id: "section_001",
              anchor_type: "section",
            },
          },
        ],
        interactive_blocks: [
          {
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
                  ],
                  correct_option_id: "A",
                  hint: "关注独立变量。",
                  explanation: "自由度描述系统状态所需的独立变量个数。",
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
          },
        ],
        slides: [
          {
            slide_instance_id: "period_001:slide_001:0",
            period_id: "period_001",
            slide_id: "slide_001",
            page_index: 1,
            image_url: "/api/assets?path=.cache/slide_0001.png",
            source_file_url: "/api/assets?path=courses/sample.pdf",
            slide_type: "summary",
            visual_content_type: "text_only",
            extracted_text: "\\(x^2 + y^2\\)",
            vlm_summary: "",
            visual_entities: [],
            formula_notes: [],
            renderer_type: "slide_card",
            interaction_context: {
              material_id: "material_test",
              period_id: "period_001",
              slide_instance_id: "period_001:slide_001:0",
              slide_id: "slide_001",
              anchor_type: "slide",
            },
          },
        ],
      },
    ],
    after_all_sections: [],
    source_coverage: {},
    generation_metadata: {},
  };
}

describe("App slide rendering", () => {
  beforeEach(() => {
    fetchMaterialSummariesMock.mockResolvedValue([
      {
        key: "sample-course",
        title: "Sample Material",
        path_label: "artifacts/sample-course",
        period_count: 1,
        section_count: 0,
      },
    ]);
    fetchViewerMaterialMock.mockResolvedValue(buildViewerMaterial());
    typesetElementMock.mockClear();
    submitQuestionMock.mockReset();
    document.body.innerHTML = "";
    submitQuestionMock.mockResolvedValue({
      question_id: "question_001",
      answer: {
        status: "answered",
        content: "这是本次问题的回答。",
      },
    });
    window.localStorage.clear();
  });

  it("在侧栏和预览弹层中都使用同一份 slide 回退文本", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const sidebarText = wrapper.find(".slide-card .slide-text-content");
    expect(sidebarText.exists()).toBe(true);
    expect(sidebarText.html()).toContain("x^2 + y^2");

    await wrapper.find(".slide-thumb").trigger("click");
    await flushPromises();

    const previewText = wrapper.find(".preview-shell .slide-text-content");
    expect(previewText.exists()).toBe(true);
    expect(previewText.html()).toContain("x^2 + y^2");
    expect(previewText.html()).toBe(sidebarText.html());
  });

  it("会在 cite 里的 PPT 图片点击后打开与右侧栏相同的预览弹层", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-cite-token='true']").trigger("click");
    await flushPromises();

    const citationImage = document.body.querySelector(
      ".inline-cite-evidence-image"
    ) as HTMLImageElement | null;
    expect(citationImage).not.toBeNull();

    citationImage?.click();
    await flushPromises();

    const previewImage = wrapper.find(".preview-shell .preview-image");
    const previewText = wrapper.find(".preview-shell .slide-text-content");
    expect(previewImage.exists()).toBe(true);
    expect(previewImage.attributes("src")).toBe("/api/assets?path=.cache/slide_0001.png");
    expect(previewText.html()).toContain("x^2 + y^2");
  });

  it("会在 period 阅读流中渲染 quiz 练习卡", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const quizCard = wrapper.find(".quiz-card");
    expect(quizCard.exists()).toBe(true);
    expect(quizCard.text()).toContain("检查自由度理解");
    expect(quizCard.text()).toContain("自由度主要描述什么？");
    expect(quizCard.text()).not.toContain("自由度描述系统状态所需的独立变量个数。");
  });

  it("会在右侧信息区展示当前 period 摘要", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const summaryBlock = wrapper.find(".period-summary-block");
    expect(summaryBlock.exists()).toBe(true);
    expect(summaryBlock.text()).toContain("当前 period 的阅读目标");
  });

  it("会让 slide 预览遮罩层级高于 cite 弹层", () => {
    const specDir = dirname(fileURLToPath(import.meta.url));
    const styleSource = readFileSync(resolve(specDir, "style.css"), "utf-8");
    const citeOverlayMatch = styleSource.match(
      /\.inline-cite-modal-overlay\s*\{[\s\S]*?z-index:\s*(\d+);/
    );
    const previewOverlayMatch = styleSource.match(
      /\.preview-overlay\s*\{[\s\S]*?z-index:\s*(\d+);/
    );

    expect(citeOverlayMatch).not.toBeNull();
    expect(previewOverlayMatch).not.toBeNull();
    expect(Number(previewOverlayMatch?.[1])).toBeGreaterThan(Number(citeOverlayMatch?.[1]));
  });

  it("从 section 提问入口提交 section payload", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-testid='section-question-button']").trigger("click");
    await wrapper.find("[data-testid='question-textarea']").setValue("这里为什么这样定义？");
    await wrapper.find("[data-testid='question-submit-button']").trigger("click");
    await flushPromises();

    expect(submitQuestionMock).toHaveBeenCalledWith({
      material_key: "sample-course",
      question_text: "这里为什么这样定义？",
      anchor: {
        anchor_type: "section",
        period_id: "period_001",
        section_id: "section_001",
      },
      selected_text: null,
      context_excerpt: "正文",
    });
    expect(wrapper.text()).toContain("这是本次问题的回答。");
  });

  it("从 cite 详情提问入口提交 fragment payload", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-cite-token='true']").trigger("click");
    await flushPromises();
    const citationButton = document.body.querySelector(
      "[data-testid='citation-question-button']"
    ) as HTMLButtonElement | null;
    expect(citationButton).not.toBeNull();
    citationButton?.click();
    await flushPromises();

    await wrapper.find("[data-testid='question-textarea']").setValue("这个来源是什么意思？");
    await wrapper.find("[data-testid='question-submit-button']").trigger("click");
    await flushPromises();

    expect(submitQuestionMock).toHaveBeenCalledWith({
      material_key: "sample-course",
      question_text: "这个来源是什么意思？",
      anchor: {
        anchor_type: "fragment",
        period_id: "period_001",
        section_id: "section_001",
        cite_id: "F0001",
        fragment_source_id: "F0001",
      },
      selected_text: null,
      context_excerpt: "引用全文",
    });
  });
});
