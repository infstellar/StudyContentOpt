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

  it("会把 PPT Markdown 图片渲染为正文流图片", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content:
          "第一行正文。\n\n![PPT 第 1 页：共轭整理](https://viewer.example.com/api/assets?path=slides/slide_0001.png)\n\n*图示说明。*",
        citationSources: [],
      },
    });

    await flushPromises();

    const image = wrapper.get(".markdown-content img");
    expect(image.attributes("src")).toBe(
      "https://viewer.example.com/api/assets?path=slides/slide_0001.png"
    );
    expect(image.attributes("alt")).toBe("PPT 第 1 页：共轭整理");
    expect(wrapper.text()).toContain("图示说明。");
  });

  it("点击正文 PPT 图片时会上抛 inline 预览事件", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content:
          "第一行正文。\n\n![PPT 第 2 页：频谱图](/api/assets?path=.cache/slide_0002.png)\n\n*频谱图说明。*",
        citationSources: [],
      },
    });

    await flushPromises();
    await wrapper.get(".markdown-content img").trigger("click");

    const events = wrapper.emitted("open-inline-ppt-preview");
    expect(events).toHaveLength(1);
    expect(events?.[0]?.[0]).toMatchObject({
      imageUrl: "/api/assets?path=.cache/slide_0002.png",
      altText: "PPT 第 2 页：频谱图",
      captionText: "频谱图说明。",
    });
  });

  it("支持用键盘打开正文 PPT 图片且不会误触 cite token", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite:
          "正文[cite:F0001]\n\n![PPT 第 3 页：系统框图](/api/assets?path=.cache/slide_0003.png)",
        citationSources: [
          {
            cite_id: "F0001",
            category_label: "陈述",
            strategy_name: "statement",
            source_tag: "statement",
            content_type: "基础陈述",
            preview_text: "引用预览",
            full_text: "引用全文。",
          },
        ],
      },
    });

    await flushPromises();

    const image = wrapper.get(".markdown-content img");
    expect(image.attributes("tabindex")).toBe("0");
    await image.trigger("keydown", { key: "Enter" });
    await wrapper.get("[data-cite-token='true']").trigger("keydown", { key: "Enter" });

    expect(wrapper.emitted("open-inline-ppt-preview")).toHaveLength(1);
    expect(document.body.textContent).not.toContain("引用全文。");
  });

  it("会在单个 cite token 中同时展示短类别和 cite id", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F0001]",
        citationSources: [
          {
            cite_id: "F0001",
            category_label: "问答",
            strategy_name: "faq",
            source_tag: "faq",
            content_type: "概念辨析问答",
            preview_text: "什么是自由度？",
            full_text: "### 问题\n\n什么是自由度？",
          },
        ],
      },
    });

    await flushPromises();

    expect(wrapper.get("[data-cite-token='true']").text()).toBe("问答 F0001");
    expect(wrapper.get("[data-cite-token='true']").attributes("data-cite-id")).toBe("F0001");
  });

  it("会在多 cite 组内分别展示类别并保持独立点击", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F0001,F0002]",
        citationSources: [
          {
            cite_id: "F0001",
            category_label: "陈述",
            strategy_name: "statement",
            source_tag: "statement",
            content_type: "基础陈述",
            preview_text: "第一个来源预览",
            full_text: "第一个来源正文。",
          },
          {
            cite_id: "F0002",
            category_label: "问答",
            strategy_name: "faq",
            source_tag: "faq",
            content_type: "概念辨析问答",
            preview_text: "第二个来源预览",
            full_text: "第二个来源正文。",
          },
        ],
      },
    });

    await flushPromises();
    const citeTokens = wrapper.findAll("[data-cite-token='true']");

    expect(citeTokens[0].text()).toBe("陈述 F0001");
    expect(citeTokens[1].text()).toBe("问答 F0002");

    await citeTokens[1].trigger("click");
    await flushPromises();

    expect(document.body.textContent).toContain("第二个来源正文。");
    expect(document.body.textContent).not.toContain("第一个来源正文。");
  });

  it("会在短类别缺失时回退显示裸 cite id", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F0001,F9999]",
        citationSources: [
          {
            cite_id: "F0001",
            strategy_name: "custom_strategy",
            source_tag: "custom_strategy",
            content_type: "自定义策略内容",
            preview_text: "未知类别来源预览",
            full_text: "未知类别来源正文。",
          },
        ],
      },
    });

    await flushPromises();
    const citeTokens = wrapper.findAll("[data-cite-token='true']");

    expect(citeTokens[0].text()).toBe("F0001");
    expect(citeTokens[1].text()).toBe("F9999");
    expect(citeTokens[0].attributes("data-cite-id")).toBe("F0001");
    expect(citeTokens[1].attributes("data-cite-id")).toBe("F9999");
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

  it("会把 pinned cite 详情渲染为带图片与原始/解释分组的证据卡", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F1001]",
        citationSources: [
          {
            cite_id: "F1001",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "证据预览",
            full_text: "### 来源正文\n\n这里是 cite 对应的来源正文。",
            source_subtitle_ids: ["sub_0101"],
            source_slide_ids: ["slide_0101"],
            source_subtitles: [
              {
                subtitle_id: "sub_0101",
                start_ts: 5,
                end_ts: 18,
                text: "这是字幕原文。",
                explanation: "这是字幕解释。",
                omission_reason: null,
              },
            ],
            source_slides: [
              {
                slide_id: "slide_0101",
                page_index: 3,
                image_url: "/api/assets?path=.cache/slide_0101.png",
                vlm_summary:
                  "```markdown\n\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n```",
                extracted_text: "PPT 原始文字",
                visual_entities: ["坐标系"],
                formula_notes: [
                  "```markdown\n\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta\n```",
                ],
              },
            ],
          },
        ],
      },
    });

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    expect(document.body.querySelectorAll(".inline-cite-evidence-card")).toHaveLength(2);
    expect(document.body.textContent).toContain("来源正文");
    expect(document.body.textContent).toContain("原始");
    expect(document.body.textContent).toContain("解释");
    const slideImage = document.body.querySelector(
      ".inline-cite-evidence-card img"
    ) as HTMLImageElement | null;
    expect(slideImage?.getAttribute("src")).toBe("/api/assets?path=.cache/slide_0101.png");
    expect(document.body.textContent).not.toContain("```markdown");
    expect(document.body.textContent).toContain("\\dot{\\mathbf{u}}_r = \\dot\\theta\\,\\mathbf{u}_\\theta");
  });

  it("会为 cite 来源正文与解释正文标记独立的阅读字号语义 class", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F2001]",
        citationSources: [
          {
            cite_id: "F2001",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "证据预览",
            full_text: "这里是来源正文。",
            source_subtitle_ids: ["sub_0201"],
            source_slide_ids: ["slide_0201"],
            source_subtitles: [
              {
                subtitle_id: "sub_0201",
                start_ts: 0,
                end_ts: 6,
                text: "字幕原文",
                explanation: "字幕解释",
                omission_reason: null,
              },
            ],
            source_slides: [
              {
                slide_id: "slide_0201",
                page_index: 1,
                image_url: null,
                vlm_summary: "slide 解释",
                extracted_text: "slide 原文",
                visual_entities: [],
                formula_notes: ["公式解释"],
              },
            ],
          },
        ],
      },
    });

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    expect(document.body.querySelector(".inline-cite-modal-markdown")).not.toBeNull();
    expect(
      document.body
        .querySelector(".inline-cite-modal-markdown")
        ?.classList.contains("reader-body-content")
    ).toBe(true);

    const explanationBlocks = document.body.querySelectorAll(
      ".inline-cite-evidence-markdown.reader-explanation-content"
    );
    expect(explanationBlocks.length).toBeGreaterThanOrEqual(3);
    expect(
      document.body.querySelector(".inline-cite-panel-close")?.classList.contains(
        "reader-body-content"
      )
    ).toBe(false);
  });

  it("会让 cite 来源正文和解释正文不被固定字号样式覆盖", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F2002]",
        citationSources: [
          {
            cite_id: "F2002",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "证据预览",
            full_text: "这里是来源正文。",
            source_subtitle_ids: ["sub_0202"],
            source_slide_ids: ["slide_0202"],
            source_subtitles: [
              {
                subtitle_id: "sub_0202",
                start_ts: 0,
                end_ts: 6,
                text: "字幕原文",
                explanation: "字幕解释",
                omission_reason: null,
              },
            ],
            source_slides: [
              {
                slide_id: "slide_0202",
                page_index: 1,
                image_url: null,
                vlm_summary: "slide 解释",
                extracted_text: "slide 原文",
                visual_entities: [],
                formula_notes: ["公式解释"],
              },
            ],
          },
        ],
      },
    });

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    const modalMarkdown = document.body.querySelector(".inline-cite-modal-markdown");
    const evidenceMarkdown = document.body.querySelector(".inline-cite-evidence-markdown");

    expect(modalMarkdown?.getAttribute("style")).toBeNull();
    expect(evidenceMarkdown?.getAttribute("style")).toBeNull();
  });

  it("会在 cite PPT 证据缺少图片时回退为 text-only 卡片", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F1002]",
        citationSources: [
          {
            cite_id: "F1002",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "证据预览",
            full_text: "来源正文。",
            source_subtitle_ids: [],
            source_slide_ids: ["slide_0102"],
            source_subtitles: [],
            source_slides: [
              {
                slide_id: "slide_0102",
                page_index: 4,
                image_url: null,
                vlm_summary: "这一页解释牛顿第二定律。",
                extracted_text: "F = ma",
                visual_entities: [],
                formula_notes: [],
              },
            ],
          },
        ],
      },
    });

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    expect(document.body.textContent).toContain("slide_0102");
    expect(document.body.textContent).toContain("F = ma");
    expect(document.body.querySelector(".inline-cite-evidence-card img")).toBeNull();
  });

  it("会兼容 PPT 证据中未加定界符的 TeX 公式摘要", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F7199]",
        citationSources: [
          {
            cite_id: "F7199",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "证据预览",
            full_text: "来源正文。",
            source_subtitle_ids: [],
            source_slide_ids: ["slide_71998_8"],
            source_subtitles: [],
            source_slides: [
              {
                slide_id: "slide_71998_8",
                page_index: 8,
                image_url: null,
                vlm_summary:
                  String.raw`基波角频率 \u03c9_0=2\pi/T，谱线位于 k\omega_0，系数服从 sinc 形包络。`,
                extracted_text: String.raw`a_k = \frac{\tau}{T}\operatorname{sinc}\left(\frac{k\omega_0\tau}{2}\right)`,
                visual_entities: [],
                formula_notes: [
                  String.raw`envelope function: X(\omega)=\tau \operatorname{sinc}\left(\omega\tau/2\right)`,
                ],
              },
            ],
          },
        ],
      },
    });

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    const evidenceHtml = document.body.querySelector(
      ".inline-cite-evidence-card--slide"
    )?.innerHTML;
    expect(evidenceHtml).toContain("\\(");
    expect(evidenceHtml).toContain("\\omega_0=2\\pi/T");
    expect(evidenceHtml).toContain("\\operatorname{sinc}");
    expect(evidenceHtml).not.toContain("\\u03c9");
  });

  it("会把 fragment 证据中的字面量换行转成真实换行", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F7198]",
        citationSources: [
          {
            cite_id: "F7198",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "证据预览",
            full_text: "来源正文。",
            source_subtitle_ids: ["sub_71998"],
            source_slide_ids: [],
            source_subtitles: [
              {
                subtitle_id: "sub_71998",
                start_ts: 0,
                end_ts: 8,
                text: String.raw`第一行\n第二行`,
                explanation: String.raw`解释第一行\n解释第二行`,
                omission_reason: null,
              },
            ],
            source_slides: [],
          },
        ],
      },
    });

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    const evidenceHtml = document.body.querySelector(
      ".inline-cite-evidence-card--subtitle"
    )?.innerHTML;
    expect(evidenceHtml).toContain("第一行<br>");
    expect(evidenceHtml).toContain("解释第一行<br>");
    expect(document.body.textContent).not.toContain(String.raw`\n`);
  });

  it("会修复正文中只有起始定界符的历史行内公式", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content:
          String.raw`离散时间频率响应\(H(e^{j\omega}))对\(\omega)是以\(2\pi)为周期。`,
      },
    });

    await flushPromises();

    expect(wrapper.html()).toContain("\\(H(e^{j\\omega})\\)");
    expect(wrapper.html()).toContain("\\(\\omega\\)");
    expect(wrapper.html()).toContain("\\(2\\pi\\)");
    expect(wrapper.text()).not.toContain(String.raw`\(H(e^{j\omega}))`);
    expect(wrapper.text()).not.toContain(String.raw`\(\omega)`);
  });

  it("hover 预览会展示具体 PPT 页号且不提前展开证据卡", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F1003]",
        citationSources: [
          {
            cite_id: "F1003",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "这是轻量预览。",
            full_text: "来源正文。",
            source_subtitle_ids: ["sub_0201"],
            source_slide_ids: ["slide_0201", "slide_0203", "slide_0201_copy"],
            source_subtitles: [
              {
                subtitle_id: "sub_0201",
                start_ts: 0,
                end_ts: 6,
                text: "字幕原文",
                explanation: "字幕解释",
                omission_reason: null,
              },
            ],
            source_slides: [
              {
                slide_id: "slide_0201",
                page_index: 3,
                image_url: "/api/assets?path=.cache/slide_0201.png",
                vlm_summary: "slide 摘要",
                extracted_text: "slide 原文",
                visual_entities: [],
                formula_notes: [],
              },
              {
                slide_id: "slide_0203",
                page_index: 1,
                image_url: "/api/assets?path=.cache/slide_0203.png",
                vlm_summary: "另一页 slide 摘要",
                extracted_text: "另一页 slide 原文",
                visual_entities: [],
                formula_notes: [],
              },
              {
                slide_id: "slide_0201_copy",
                page_index: 3,
                image_url: "/api/assets?path=.cache/slide_0201_copy.png",
                vlm_summary: "重复页号 slide 摘要",
                extracted_text: "重复页号 slide 原文",
                visual_entities: [],
                formula_notes: [],
              },
            ],
          },
        ],
      },
    });

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("mouseover");
    await flushPromises();

    expect(document.body.textContent).toContain("这是轻量预览。");
    expect(document.body.textContent).toContain("字幕 1 条");
    expect(document.body.textContent).toContain("PPT 第 1、3 页");
    expect(document.body.textContent).not.toContain("PPT 3 页");
    expect(document.body.querySelector(".inline-cite-evidence-card")).toBeNull();
    expect(document.body.textContent).not.toContain("字幕解释");
  });

  it("不会把 cite 证据卡中的普通代码块误判为数学公式", async () => {
    const wrapper = mount(MarkdownContent, {
      attachTo: document.body,
      props: {
        content: "正文",
        contentWithCite: "正文[cite:F1004]",
        citationSources: [
          {
            cite_id: "F1004",
            strategy_name: "statement",
            source_tag: "exposition",
            content_type: "正文讲解",
            preview_text: "证据预览",
            full_text: "来源正文。",
            source_subtitle_ids: [],
            source_slide_ids: ["slide_0301"],
            source_subtitles: [],
            source_slides: [
              {
                slide_id: "slide_0301",
                page_index: 2,
                image_url: null,
                vlm_summary: "```python\nprint('hello')\n```",
                extracted_text: "",
                visual_entities: [],
                formula_notes: [],
              },
            ],
          },
        ],
      },
    });

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    const codeBlock = document.body.querySelector(
      ".inline-cite-evidence-markdown pre code.language-python"
    );
    expect(codeBlock?.textContent).toContain("print('hello')");
    expect(document.body.textContent).not.toContain("\\dot{\\mathbf");
  });
});
