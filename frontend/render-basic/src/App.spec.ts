/**
 * 作用：
 *   验证 Slides 面板与 slide 预览弹层会使用一致的文本选择规则和渲染入口。
 *
 * 调用场景：
 *   前端调整 `App.vue` 中的 slide 展示逻辑后，通过 vitest 运行本文件做回归验证。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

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
        sections: [],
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
});
