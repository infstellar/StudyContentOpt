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
  typesetElementMock,
} = vi.hoisted(() => ({
  fetchMaterialSummariesMock: vi.fn<() => Promise<ViewerMaterialSummary[]>>(),
  fetchViewerMaterialMock: vi.fn<(materialKey: string) => Promise<ViewerMaterial>>(),
  typesetElementMock: vi.fn(async () => undefined),
}));

vi.mock("./api", () => ({
  fetchMaterialSummaries: fetchMaterialSummariesMock,
  fetchViewerMaterial: fetchViewerMaterialMock,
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
      question: false,
      feedback: false,
      annotation: false,
    },
    before_all_sections: [],
    periods: [
      {
        period_id: "period_001",
        title: "Period 1",
        teaching_goal: "验证 slide 回退渲染。",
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
});
