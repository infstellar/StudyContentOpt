/**
 * 作用：
 *   验证 Slides 面板与 slide 预览弹层会使用一致的文本选择规则和渲染入口。
 *
 * 调用场景：
 *   前端调整 `App.vue` 中的 slide 展示逻辑后，通过 vitest 运行本文件做回归验证。
 */

import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import type { DOMWrapper, VueWrapper } from "@vue/test-utils";
import { nextTick } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import App from "./App.vue";
import type {
  ViewerAuxiliarySubtitleItem,
  ViewerMaterial,
  ViewerMaterialSummary,
} from "./types";

const {
  fetchMaterialQuestionConversationsMock,
  fetchQuestionConversationDetailMock,
  fetchSectionQuestionConversationMock,
  fetchMaterialSummariesMock,
  fetchViewerMaterialMock,
  invokeManualStrategyMock,
  requestTextPolishingMock,
  streamQuestionChatMock,
  submitQuestionMock,
  typesetElementMock,
} = vi.hoisted(() => ({
  fetchMaterialQuestionConversationsMock: vi.fn(),
  fetchQuestionConversationDetailMock: vi.fn(),
  fetchSectionQuestionConversationMock: vi.fn(),
  fetchMaterialSummariesMock: vi.fn<() => Promise<ViewerMaterialSummary[]>>(),
  fetchViewerMaterialMock: vi.fn<(materialKey: string) => Promise<ViewerMaterial>>(),
  invokeManualStrategyMock: vi.fn(),
  requestTextPolishingMock: vi.fn(),
  streamQuestionChatMock: vi.fn(),
  submitQuestionMock: vi.fn(),
  typesetElementMock: vi.fn(async () => undefined),
}));

vi.mock("./api", () => ({
  fetchMaterialQuestionConversations: fetchMaterialQuestionConversationsMock,
  fetchQuestionConversationDetail: fetchQuestionConversationDetailMock,
  fetchSectionQuestionConversation: fetchSectionQuestionConversationMock,
  fetchMaterialSummaries: fetchMaterialSummariesMock,
  fetchViewerMaterial: fetchViewerMaterialMock,
  invokeManualStrategy: invokeManualStrategyMock,
  requestTextPolishing: requestTextPolishingMock,
  streamQuestionChat: streamQuestionChatMock,
  submitQuestion: submitQuestionMock,
}));

vi.mock("./composables/useMathJax", () => ({
  typesetElement: typesetElementMock,
}));

enableAutoUnmount(afterEach);

type IntersectionCallback = (
  entries: Array<Pick<IntersectionObserverEntry, "isIntersecting" | "target">>
) => void;

class MockIntersectionObserver {
  static instances: MockIntersectionObserver[] = [];

  private readonly callback: IntersectionCallback;

  private readonly observedElements = new Set<Element>();

  constructor(callback: IntersectionCallback) {
    this.callback = callback;
    MockIntersectionObserver.instances.push(this);
  }

  observe(element: Element): void {
    this.observedElements.add(element);
  }

  unobserve(element: Element): void {
    this.observedElements.delete(element);
  }

  disconnect(): void {
    this.observedElements.clear();
  }

  triggerBySectionId(sectionId: string, isIntersecting: boolean): void {
    const matchedEntry = [...this.observedElements]
      .filter(
        (element) =>
          element instanceof HTMLElement && element.dataset.sectionId === sectionId
      )
      .map((element) => ({
        isIntersecting,
        target: element,
      }));
    if (matchedEntry.length > 0) {
      this.callback(matchedEntry);
    }
  }
}

function triggerSectionVisibility(sectionId: string, isIntersecting: boolean): void {
  for (const observer of MockIntersectionObserver.instances) {
    observer.triggerBySectionId(sectionId, isIntersecting);
  }
}

/**
 * 作用：
 *   在 jsdom 中模拟一次正文选区，补齐 Range 定位能力以触发选区工具栏逻辑。
 *
 * 调用场景：
 *   App 级选区提问交互测试需要绕过真实浏览器拖拽选择时复用。
 */
function mockReadingSelection(options: {
  selectedText: string;
  anchorElement: Element;
  rect?: Partial<DOMRect>;
}): () => void {
  const rect = {
    left: 120,
    top: 180,
    right: 240,
    bottom: 206,
    width: 120,
    height: 26,
    x: 120,
    y: 180,
    toJSON: () => ({}),
    ...options.rect,
  } as DOMRect;
  const range = {
    collapsed: false,
    commonAncestorContainer: options.anchorElement,
    startContainer: options.anchorElement,
    endContainer: options.anchorElement,
    getBoundingClientRect: vi.fn(() => rect),
  } as unknown as Range;
  const selection = {
    rangeCount: 1,
    isCollapsed: false,
    toString: vi.fn(() => options.selectedText),
    getRangeAt: vi.fn(() => range),
    removeAllRanges: vi.fn(),
  } as unknown as Selection;
  const spy = vi.spyOn(window, "getSelection").mockReturnValue(selection);
  return () => spy.mockRestore();
}

/**
 * 作用：
 *   读取浮动提问面板中的 textarea，适配面板脱离 Vue wrapper 常规查询范围的实现。
 *
 * 调用场景：
 *   App 提问入口测试需要输入问题文本时复用。
 */
function getQuestionTextarea(container: ParentNode): HTMLTextAreaElement {
  const textarea = container.querySelector(
    "[data-testid='question-textarea']"
  ) as HTMLTextAreaElement | null;
  expect(textarea).not.toBeNull();
  return textarea!;
}

/**
 * 作用：
 *   读取浮动提问面板中的提交按钮。
 *
 * 调用场景：
 *   App 提问入口测试需要触发提交时复用。
 */
function getQuestionSubmitButton(container: ParentNode): HTMLButtonElement {
  const button = container.querySelector(
    "[data-testid='question-submit-button']"
  ) as HTMLButtonElement | null;
  expect(button).not.toBeNull();
  return button!;
}

/**
 * 作用：
 *   在脱离 wrapper 的浮动提问面板中写入文本。
 *
 * 调用场景：
 *   section、cite、选区和历史会话提问测试复用。
 */
function setFloatingQuestionText(container: ParentNode, value: string): void {
  const textarea = getQuestionTextarea(container);
  textarea.value = value;
  textarea.dispatchEvent(new Event("input", { bubbles: true }));
}

/**
 * 作用：
 *   读取浮动提问面板中的 deep-chat 元素，便于直接验证它接收到的配置和历史。
 *
 * 调用场景：
 *   App 提问聊天壳测试需要绕过 shadow DOM，直接调用 connect.handler 时复用。
 */
function getQuestionDeepChat(): HTMLElement & {
  connect?: {
    handler?: (body: unknown, signals: DeepChatHandlerSignals) => Promise<void> | void;
  };
  history?: Array<{ role?: string; text?: string; html?: string }>;
} {
  const element = document.body.querySelector(
    "[data-testid='question-deep-chat']"
  ) as (HTMLElement & {
    connect?: {
      handler?: (body: unknown, signals: DeepChatHandlerSignals) => Promise<void> | void;
    };
    history?: Array<{ role?: string; text?: string; html?: string }>;
  }) | null;
  expect(element).not.toBeNull();
  return element!;
}

interface DeepChatHandlerSignals {
  onResponse: (response: {
    text?: string;
    html?: string;
    error?: string;
    overwrite?: boolean;
  }) => Promise<void>;
  onOpen: () => void;
  onClose: () => void;
  stopClicked: {
    listener: () => void;
  };
  newUserMessage: {
    listener: (body: unknown) => void;
  };
}

/**
 * 作用：
 *   通过 deep-chat handler 提交一条测试消息，并收集前端推给聊天壳的响应片段。
 *
 * 调用场景：
 *   App 级聊天壳测试需要验证 payload 和流式响应消费时复用。
 */
async function submitDeepChatQuestion(
  text: string,
  body: unknown = { messages: [{ role: "user", text }] }
): Promise<Array<{ text?: string; html?: string; error?: string; overwrite?: boolean }>> {
  const responses: Array<{ text?: string; html?: string; error?: string; overwrite?: boolean }> = [];
  const handler = getQuestionDeepChat().connect?.handler;
  expect(handler).toBeTypeOf("function");
  await handler?.(
    body,
    {
      onResponse: vi.fn(async (response) => {
        responses.push(response);
      }),
      onOpen: vi.fn(),
      onClose: vi.fn(),
      stopClicked: { listener: vi.fn() },
      newUserMessage: { listener: vi.fn() },
    }
  );
  await flushPromises();
  return responses;
}

/**
 * 作用：
 *   构造流式提问 mock 事件序列，模拟后端先返回增量文本再返回最终元数据。
 *
 * 调用场景：
 *   deep-chat handler 测试需要稳定复现流式响应时复用。
 */
async function* buildQuestionChatStreamEvents(content = "这是本次问题的回答。") {
  yield { type: "delta", text: content.slice(0, 4) };
  yield { type: "delta", text: content.slice(4) };
  yield {
    type: "done",
    conversation_id: "conversation_001",
    question_id: "question_001",
    content,
    answer_status: "answered",
  };
}

/**
 * 作用：
 *   读取 Teleport 到 body 的选区提问按钮。
 *
 * 调用场景：
 *   选区工具栏测试需要断言真实浮层位置时复用。
 */
function getSelectionQuestionButton(): HTMLButtonElement | null {
  return document.body.querySelector(
    "[data-testid='selection-question-button']"
  ) as HTMLButtonElement | null;
}

/**
 * 作用：
 *   在当前 wrapper 中按按钮文本查找对应按钮，便于测试侧栏和辅助入口的切换行为。
 *
 * 调用场景：
 *   需要点击“行政安排”或 period 导航按钮时复用。
 */
function getButtonByText(wrapper: VueWrapper, text: string): HTMLButtonElement {
  const button = wrapper
    .findAll("button")
    .find((item: DOMWrapper<Element>) => item.text().includes(text));
  expect(button).toBeDefined();
  return button!.element as HTMLButtonElement;
}

/**
 * 作用：
 *   为不同润色目标构造默认成功响应，减少各个测试对调用顺序的耦合。
 *
 * 调用场景：
 *   前端 App 回归测试在需要默认成功结果时复用。
 */
function buildPolishingSuccessResponse(payload: {
  target_type: string;
  target_id: string;
  source_hash: string;
}): {
  target_type: string;
  target_id: string;
  source_hash: string;
  status: "success";
  polished_text: string;
  cache_hit: boolean;
  error_code: null;
  error_message: null;
} {
  const polishedTextByTargetType: Record<string, string> = {
    section: "润色后的正文",
    fragment: "润色后的引用全文",
    period_summary: "润色后的 Period Summary 文案。",
  };
  return {
    target_type: payload.target_type,
    target_id: payload.target_id,
    source_hash: payload.source_hash,
    status: "success",
    polished_text: polishedTextByTargetType[payload.target_type] ?? "润色后的正文",
    cache_hit: false,
    error_code: null,
    error_message: null,
  };
}

function buildViewerMaterial(options?: {
  auxiliaryItems?: ViewerAuxiliarySubtitleItem[];
}): ViewerMaterial {
  const auxiliaryItems = options?.auxiliaryItems ?? [
    {
      subtitle_id: "sub_admin_001",
      period_id: "period_001",
      period_title: "Period 1",
      start_ts: 26,
      end_ts: 34,
      text: "下节课请带上作业。",
      marker: "administrative",
      source_chunk_id: "chunk_admin_001",
      source_chunk_summary: "行政安排片段。",
    },
  ];
  return {
    api_version: "test",
    material_key: "sample-course",
    material_id: "material_test",
    material_fingerprint: "fingerprint_001",
    title: "Sample Material",
    capabilities: {
      question: true,
      feedback: false,
      annotation: false,
      text_polishing: true,
      text_polishing_min_length: 2,
      manual_strategy_invocation: true,
      available_manual_strategies: ["drawing_explanation"],
    },
    auxiliary_sidebar: {
      label: "附加内容",
      entries: [
        {
          entry_id: "administrative_arrangements",
          title: "行政安排",
          kind: "marked_subtitles",
          items: auxiliaryItems,
        },
      ],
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
            source_subtitle_ids: ["sub_001"],
            source_slide_ids: ["slide_001"],
            section_subtitles: [
              {
                subtitle_id: "sub_001",
                start_ts: 12,
                end_ts: 24,
                text: "这里是字幕原文。",
                explanation: "这里是解释。",
                omission_reason: null,
              },
            ],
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
            source_contribution_ids: [],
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
  } as ViewerMaterial;
}

/**
 * 作用：
 *   构造绘图解释策略成功响应，避免各个前端测试重复维护返回体结构。
 *
 * 调用场景：
 *   section 工具栏主动策略入口相关测试需要模拟成功、缓存命中和叠加展示时复用。
 */
function buildDrawingExplanationResponse(payload: {
  material_key: string;
  material_fingerprint: string;
  section_id: string;
  drawing_instructions?: string | null;
  selected_text?: string | null;
  cache_hit?: boolean;
  image_url?: string;
  created_at?: string;
}): {
  strategy_name: "drawing_explanation";
  material_key: string;
  material_fingerprint: string;
  anchor: {
    anchor_type: "section";
    period_id: string;
    section_id: string;
  };
  status: "success";
  cache_hit: boolean;
  result: {
    kind: "drawing_explanation";
    strategy_name: "drawing_explanation";
    material_key: string;
    material_id: string;
    material_fingerprint: string;
    anchor: {
      anchor_type: "section";
      period_id: string;
      section_id: string;
    };
    title: string;
    prompt_summary: string;
    image_url: string;
    artifact_path: string;
    model_name: string;
    selected_text: string | null;
    drawing_instructions: string | null;
    created_at: string;
  };
  error_code: null;
  error_message: null;
  created_at: string;
} {
  const createdAt = payload.created_at ?? "2026-01-01T00:00:20+00:00";
  return {
    strategy_name: "drawing_explanation",
    material_key: payload.material_key,
    material_fingerprint: payload.material_fingerprint,
    anchor: {
      anchor_type: "section",
      period_id: "period_001",
      section_id: payload.section_id,
    },
    status: "success",
    cache_hit: payload.cache_hit ?? false,
    result: {
      kind: "drawing_explanation",
      strategy_name: "drawing_explanation",
      material_key: payload.material_key,
      material_id: "material_test",
      material_fingerprint: payload.material_fingerprint,
      anchor: {
        anchor_type: "section",
        period_id: "period_001",
        section_id: payload.section_id,
      },
      title: "绘图解释",
      prompt_summary: "把当前段落画成学习解释图。",
      image_url:
        payload.image_url ??
        `/api/assets?path=artifacts/drawing-${payload.section_id}-${encodeURIComponent(createdAt)}.png`,
      artifact_path: `artifacts/drawing-${payload.section_id}.png`,
      model_name: "gpt-image-2",
      selected_text: payload.selected_text ?? null,
      drawing_instructions: payload.drawing_instructions ?? null,
      created_at: createdAt,
    },
    error_code: null,
    error_message: null,
    created_at: createdAt,
  };
}

describe("App slide rendering", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    MockIntersectionObserver.instances = [];
    vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);
    fetchMaterialSummariesMock.mockResolvedValue([
      {
        key: "sample-course",
        title: "Sample Material",
        path_label: "artifacts/sample-course",
        period_count: 1,
        section_count: 0,
        course_id: "sample",
        course_name: "测试样例",
        lesson_id: null,
        lesson_order: null,
      },
    ]);
    fetchViewerMaterialMock.mockResolvedValue(buildViewerMaterial());
    fetchMaterialQuestionConversationsMock.mockReset();
    fetchMaterialQuestionConversationsMock.mockResolvedValue({
      material_key: "sample-course",
      material_fingerprint: "fingerprint_001",
      items: [
        {
          conversation_id: "conversation_001",
          material_key: "sample-course",
          material_id: "material_test",
          material_fingerprint: "fingerprint_001",
          message_count: 2,
          created_at: "2026-01-01T00:00:00+00:00",
          updated_at: "2026-01-01T00:00:10+00:00",
          anchor: {
            anchor_type: "section",
            period_id: "period_001",
            section_id: "section_001",
          },
          preview_text: "历史问题",
        },
      ],
    });
    fetchSectionQuestionConversationMock.mockReset();
    fetchSectionQuestionConversationMock.mockResolvedValue(null);
    fetchQuestionConversationDetailMock.mockReset();
    fetchQuestionConversationDetailMock.mockResolvedValue({
      conversation_id: "conversation_001",
      material_key: "sample-course",
      material_id: "material_test",
      material_fingerprint: "fingerprint_001",
      message_count: 2,
      created_at: "2026-01-01T00:00:00+00:00",
      updated_at: "2026-01-01T00:00:10+00:00",
      anchor: {
        anchor_type: "section",
        period_id: "period_001",
        section_id: "section_001",
      },
      messages: [
        {
          message_id: "message_001",
          question_id: "question_001",
          role: "user",
          message_order: 1,
          content: "历史问题",
          created_at: "2026-01-01T00:00:00+00:00",
        },
        {
          message_id: "message_002",
          question_id: "question_001",
          answer_id: "answer_001",
          role: "assistant",
          message_order: 2,
          content: "**历史回答** $x^2$",
          answer_status: "answered",
          created_at: "2026-01-01T00:00:01+00:00",
        },
      ],
    });
    requestTextPolishingMock.mockReset();
    requestTextPolishingMock.mockImplementation(async (payload) =>
      buildPolishingSuccessResponse(payload)
    );
    streamQuestionChatMock.mockReset();
    streamQuestionChatMock.mockImplementation(() => buildQuestionChatStreamEvents());
    invokeManualStrategyMock.mockReset();
    invokeManualStrategyMock.mockResolvedValue(
      buildDrawingExplanationResponse({
        material_key: "sample-course",
        material_fingerprint: "fingerprint_001",
        section_id: "section_001",
      })
    );
    typesetElementMock.mockClear();
    submitQuestionMock.mockReset();
    document.body.innerHTML = "";
    window.getSelection()?.removeAllRanges();
    submitQuestionMock.mockResolvedValue({
      conversation_id: "conversation_001",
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

  it("点击正文内 PPT 图片时会匹配当前 slide 元数据并打开预览", async () => {
    fetchViewerMaterialMock.mockResolvedValueOnce({
      ...buildViewerMaterial(),
      periods: [
        {
          ...buildViewerMaterial().periods[0],
          sections: [
            {
              ...buildViewerMaterial().periods[0].sections[0],
              content:
                "正文中的 PPT。\n\n![PPT 第 1 页：公式图](/api/assets?path=.cache/slide_0001.png)\n\n*公式图说明。*",
              content_with_cite: null,
            },
          ],
        },
      ],
    });
    const wrapper = mount(App);

    await flushPromises();
    await wrapper.get(".markdown-content img").trigger("click");
    await flushPromises();

    expect(wrapper.find(".preview-overlay").exists()).toBe(true);
    expect(wrapper.find(".preview-shell").text()).toContain("第 1 页");
    expect(wrapper.find(".preview-shell").text()).toContain("summary / text_only");
    expect(wrapper.find(".preview-shell .slide-text-content").html()).toContain("x^2 + y^2");
  });

  it("正文 PPT 图片无法匹配 slide 元数据时仍会打开轻量预览", async () => {
    fetchViewerMaterialMock.mockResolvedValueOnce({
      ...buildViewerMaterial(),
      periods: [
        {
          ...buildViewerMaterial().periods[0],
          sections: [
            {
              ...buildViewerMaterial().periods[0].sections[0],
              content:
                "正文中的外部 PPT。\n\n![PPT 第 9 页：外部图](https://viewer.example.com/api/assets?path=.cache/unmatched.png)\n\n*外部图说明。*",
              content_with_cite: null,
            },
          ],
        },
      ],
    });
    const wrapper = mount(App);

    await flushPromises();
    await wrapper.get(".markdown-content img").trigger("click");
    await flushPromises();

    expect(wrapper.find(".preview-overlay").exists()).toBe(true);
    expect(wrapper.find(".preview-shell").text()).toContain("PPT 图片预览");
    expect(wrapper.find(".preview-shell").text()).toContain("外部图说明。");
    expect(wrapper.get(".preview-image").attributes("src")).toBe(
      "https://viewer.example.com/api/assets?path=.cache/unmatched.png"
    );
  });

  it("会按课程分组折叠材料，并在切换材料时展开所属课程", async () => {
    fetchMaterialSummariesMock.mockResolvedValueOnce([
      {
        key: "courses_71998_2",
        title: "信号第 2 讲",
        path_label: "artifacts/71998/courses_71998_2",
        period_count: 1,
        section_count: 1,
        course_id: "71998",
        course_name: "信号与系统",
        lesson_id: "2",
        lesson_order: 2,
      },
      {
        key: "courses_71998_10",
        title: "信号第 10 讲",
        path_label: "artifacts/71998/courses_71998_10",
        period_count: 1,
        section_count: 1,
        course_id: "71998",
        course_name: "信号与系统",
        lesson_id: "10",
        lesson_order: 10,
      },
      {
        key: "zeta_material",
        title: "调试材料",
        path_label: "artifacts/debug/zeta",
        period_count: 1,
        section_count: 1,
        course_id: "debug-sample",
        course_name: "调试样例",
        lesson_id: null,
        lesson_order: null,
      },
    ]);
    fetchViewerMaterialMock.mockImplementation(async (materialKey: string) => ({
      ...buildViewerMaterial(),
      material_key: materialKey,
      title: materialKey,
    }));
    const wrapper = mount(App);

    await flushPromises();

    const groups = wrapper.findAll("[data-testid='material-course-group']");
    expect(groups).toHaveLength(2);
    expect(groups[0].text()).toContain("信号与系统");
    expect(groups[0].text()).toContain("71998");
    expect(groups[0].text()).toContain("2 个材料");
    expect(groups[1].text()).toContain("调试样例");
    expect(groups[1].text()).toContain("debug-sample");
    expect(groups[0].text().indexOf("02")).toBeLessThan(groups[0].text().indexOf("10"));

    await wrapper.get("[data-testid='material-course-toggle-debug-sample']").trigger("click");
    await flushPromises();
    expect(wrapper.find("[data-testid='material-button-zeta_material']").exists()).toBe(false);

    await wrapper.get("[data-testid='material-button-courses_71998_10']").trigger("click");
    await flushPromises();
    expect(fetchViewerMaterialMock).toHaveBeenLastCalledWith("courses_71998_10");
    expect(wrapper.get("[data-testid='material-button-courses_71998_10']").classes()).toContain(
      "active"
    );
  });

  it("lesson order 为空时只显示 path label，不显示未排序标签", async () => {
    fetchMaterialSummariesMock.mockResolvedValueOnce([
      {
        key: "zeta_material",
        title: "调试材料",
        path_label: "artifacts/debug/zeta",
        period_count: 1,
        section_count: 1,
        course_id: "debug-sample",
        course_name: "调试样例",
        lesson_id: null,
        lesson_order: null,
      },
    ]);
    fetchViewerMaterialMock.mockImplementation(async (materialKey: string) => ({
      ...buildViewerMaterial(),
      material_key: materialKey,
    }));
    const wrapper = mount(App);

    await flushPromises();

    const materialButton = wrapper.get("[data-testid='material-button-zeta_material']");
    expect(materialButton.text()).toContain("artifacts/debug/zeta");
    expect(materialButton.text()).toContain("1 periods");
    expect(materialButton.text()).not.toContain("未排序");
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

  it("会按 placement 渲染 adaptive blocks，并保留 derived 标记", async () => {
    const material = buildViewerMaterial();
    material.periods[0] = {
      ...material.periods[0],
      adaptive_blocks: [
        {
          block_id: "adaptive_inside",
          period_id: "period_001",
          placement: "inside_section",
          purpose: "补充澄清",
          content: "section 内补充说明",
          anchor_section_id: "section_001",
          base_section_ids: [],
          interaction_type: "rhetorical_check",
          is_derived: false,
          source_subtitle_ids: [],
          source_slide_ids: [],
          source_fragment_ids: [],
        },
        {
          block_id: "adaptive_derived",
          period_id: "period_001",
          placement: "derived_section",
          purpose: "派生说明",
          content: "派生 section 内容",
          insertion_after_section_id: "section_001",
          base_section_ids: ["section_001"],
          is_derived: true,
          source_subtitle_ids: [],
          source_slide_ids: [],
          source_fragment_ids: [],
        },
      ],
    };
    fetchViewerMaterialMock.mockResolvedValueOnce(material);
    const wrapper = mount(App);

    await flushPromises();

    const insideBlock = wrapper.find("[data-adaptive-block-id='adaptive_inside']");
    const derivedBlock = wrapper.find("[data-adaptive-block-id='adaptive_derived']");
    expect(insideBlock.text()).toContain("section 内补充说明");
    expect(insideBlock.text()).toContain("rhetorical_check");
    expect(derivedBlock.text()).toContain("derived");
    expect(derivedBlock.text()).toContain("派生 section 内容");
  });

  it("会在右侧信息区展示当前 period 摘要", async () => {
    requestTextPolishingMock.mockImplementationOnce(async (payload) => {
      if (payload.target_type === "period_summary") {
        return {
          target_type: "period_summary",
          target_id: "period_001",
          source_hash: payload.source_hash,
          status: "error",
          polished_text: null,
          cache_hit: false,
          error_code: "model_error",
          error_message: "暂不润色摘要。",
        };
      }
      return buildPolishingSuccessResponse(payload);
    });
    const wrapper = mount(App);

    await flushPromises();

    const summaryBlock = wrapper.find(".period-summary-block");
    expect(summaryBlock.exists()).toBe(true);
    expect(summaryBlock.text()).toContain("当前 period 的阅读目标");
  });

  it("会自动润色 Period Summary，并允许在原文和润色版之间切换", async () => {
    const wrapper = mount(App);

    await flushPromises();

    expect(requestTextPolishingMock).toHaveBeenCalledWith(
      expect.objectContaining({
        target_type: "period_summary",
        target_id: "period_001",
        source_text:
          "这一段先说明当前 period 的阅读目标，再概括本段如何通过正文和引用来源帮助用户建立整体理解。",
      })
    );
    expect(wrapper.text()).toContain("润色后的 Period Summary 文案。");

    const polishButton = wrapper.get("[data-testid='period-summary-polish-button']");
    expect(polishButton.text()).toContain("看原文");

    await polishButton.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("当前 period 的阅读目标");

    await wrapper.get("[data-testid='period-summary-polish-button']").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("润色后的 Period Summary 文案。");
  });

  it("会在根容器暴露阅读字号语义变量，并让 period 摘要接入摘要阅读区 class", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const appShell = wrapper.get(".app-shell");
    expect(appShell.attributes("style")).toContain("--reader-font-size:");
    expect(appShell.attributes("style")).toContain("--reader-summary-font-size:");
    expect(appShell.attributes("style")).toContain("--reader-explanation-font-size:");

    const summaryText = wrapper.get(".period-summary-text");
    expect(summaryText.classes()).toContain("reader-summary-content");
  });

  it("会在 section 下方渲染默认折叠的字幕与解释来源框", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const sourceBox = wrapper.get("[data-testid='section-source-box']");
    expect(sourceBox.text()).toContain("字幕与解释");
    expect(sourceBox.text()).toContain("sub_001");
    expect(sourceBox.text()).toContain("00:12 - 00:24");
    expect(sourceBox.text()).toContain("这里是字幕原文。");
    expect(sourceBox.text()).toContain("这里是解释。");
    expect(sourceBox.attributes("open")).toBeUndefined();
  });

  it("会在附加内容中渲染行政安排，并支持切回 period 阅读流", async () => {
    const wrapper = mount(App);

    await flushPromises();

    expect(wrapper.text()).toContain("附加内容");
    expect(wrapper.text()).toContain("行政安排");

    getButtonByText(wrapper, "行政安排").click();
    await flushPromises();

    expect(wrapper.text()).toContain("下节课请带上作业。");
    expect(wrapper.find(".section-card[data-section-id='section_001']").exists()).toBe(false);

    getButtonByText(wrapper, "Period 1").click();
    await flushPromises();

    expect(wrapper.find(".section-card[data-section-id='section_001']").exists()).toBe(true);
    expect(wrapper.text()).toContain("正文");
  });

  it("会在没有行政字幕时保留附加内容入口的空状态", async () => {
    fetchViewerMaterialMock.mockResolvedValueOnce(buildViewerMaterial({ auxiliaryItems: [] }));
    const wrapper = mount(App);

    await flushPromises();

    getButtonByText(wrapper, "行政安排").click();
    await flushPromises();

    expect(wrapper.text()).toContain("当前没有可展示的行政字幕。");
    expect(wrapper.find(".auxiliary-entry-item").exists()).toBe(false);
  });

  it("会把阅读字号语义变量同步到文档根节点，供 Teleport 弹层继承", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const fontInput = wrapper.get("input[type='number']");
    await fontInput.setValue("28");
    await fontInput.trigger("change");
    await flushPromises();

    const rootStyle = document.documentElement.style;
    expect(rootStyle.getPropertyValue("--reader-font-size")).toBe("28px");
    expect(rootStyle.getPropertyValue("--reader-body-font-size")).toBe("28px");
    expect(rootStyle.getPropertyValue("--reader-summary-font-size")).toBe("26px");
    expect(rootStyle.getPropertyValue("--reader-explanation-font-size")).toBe("27px");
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

  it("默认不显示常驻提问面板", async () => {
    const wrapper = mount(App);

    await flushPromises();

    expect(wrapper.find("[data-testid='question-textarea']").exists()).toBe(false);
    expect(document.body.querySelector("[data-testid='floating-question-panel']")).toBeNull();
  });

  it("从 section 提问入口提交 section payload", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-testid='section-question-button']").trigger("click");
    await flushPromises();
    const responses = await submitDeepChatQuestion("这里为什么这样定义？");

    expect(streamQuestionChatMock).toHaveBeenCalledWith({
      material_key: "sample-course",
      question_text: "这里为什么这样定义？",
      conversation_id: null,
      anchor: {
        anchor_type: "section",
        period_id: "period_001",
        section_id: "section_001",
      },
      selected_text: null,
      context_excerpt: "正文",
    });
    expect(responses.every((item) => item.text === undefined)).toBe(true);
    expect(responses.at(-1)?.html).toContain("这是本次问题的回答。");
    expect(document.body.querySelector("[data-testid='question-thread']")).toBeNull();
  });

  it("会把流式 assistant 回答渲染成 deep-chat html 响应", async () => {
    streamQuestionChatMock.mockImplementationOnce(() =>
      buildQuestionChatStreamEvents("**回答正文** $x^2$")
    );
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-testid='section-question-button']").trigger("click");
    await flushPromises();
    const responses = await submitDeepChatQuestion("这里的公式怎么理解？");

    expect(responses.length).toBeGreaterThan(0);
    expect(responses.every((item) => item.text === undefined)).toBe(true);
    expect(responses.every((item) => item.overwrite === true)).toBe(true);
    expect(responses.at(-1)?.html).toContain("<strong>回答正文</strong>");
    expect(responses.at(-1)?.html).toContain("$x^2$");
  });

  it("section 提问入口打开课程历史侧栏但默认创建新 conversation", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-testid='section-question-button']").trigger("click");
    await flushPromises();

    expect(fetchMaterialQuestionConversationsMock).toHaveBeenCalledWith("sample-course");
    expect(document.body.querySelector("[data-testid='question-history-sidebar']")?.textContent)
      .toContain("历史问题");
    expect(getQuestionDeepChat().history).toEqual([]);

    await submitDeepChatQuestion("继续解释一下");

    expect(streamQuestionChatMock).toHaveBeenLastCalledWith({
      material_key: "sample-course",
      question_text: "继续解释一下",
      conversation_id: null,
      anchor: {
        anchor_type: "section",
        period_id: "period_001",
        section_id: "section_001",
      },
      selected_text: null,
      context_excerpt: "正文",
    });
  });

  it("点击提问浮窗外部不会关闭聊天壳", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-testid='section-question-button']").trigger("click");
    await flushPromises();
    expect(document.body.querySelector("[data-testid='floating-question-panel']")).not.toBeNull();

    document.dispatchEvent(
      new MouseEvent("mousedown", {
        bubbles: true,
        cancelable: true,
      })
    );
    await flushPromises();

    expect(document.body.querySelector("[data-testid='floating-question-panel']")).not.toBeNull();
  });

  it("选中 section 正文后显示工具栏，并打开带上下文的浮动提问面板", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const markdownElement = wrapper.get(".section-card[data-section-id='section_001'] .markdown-content")
      .element;
    const restoreSelection = mockReadingSelection({
      selectedText: "正文",
      anchorElement: markdownElement,
    });
    document.dispatchEvent(new Event("selectionchange"));
    await nextTick();
    await flushPromises();

    const toolbarButton = getSelectionQuestionButton();
    expect(toolbarButton).not.toBeNull();
    toolbarButton?.click();
    await flushPromises();

    const floatingPanel = document.body.querySelector(
      "[data-testid='floating-question-panel']"
    ) as HTMLElement | null;
    expect(floatingPanel).not.toBeNull();
    expect(floatingPanel?.textContent).toContain("Period 1");
    expect(floatingPanel?.textContent).toContain("正文讲解");
    expect(floatingPanel?.textContent).toContain("正文");

    restoreSelection();
  });

  it("从选区提问入口提交 section payload，并携带冻结的 selected_text", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const markdownElement = wrapper.get(".section-card[data-section-id='section_001'] .markdown-content")
      .element;
    const restoreSelection = mockReadingSelection({
      selectedText: "正文",
      anchorElement: markdownElement,
    });
    document.dispatchEvent(new Event("selectionchange"));
    await nextTick();
    await flushPromises();

    const toolbarButton = getSelectionQuestionButton();
    toolbarButton?.click();
    await flushPromises();

    await submitDeepChatQuestion("这里为什么这样定义？");

    expect(streamQuestionChatMock).toHaveBeenCalledWith({
      material_key: "sample-course",
      question_text: "这里为什么这样定义？",
      conversation_id: null,
      anchor: {
        anchor_type: "section",
        period_id: "period_001",
        section_id: "section_001",
      },
      selected_text: "正文",
      context_excerpt: "正文",
    });

    restoreSelection();
  });

  it("空选区或跨 section 选区不会显示选区工具栏", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const markdownElement = wrapper.get(".section-card[data-section-id='section_001'] .markdown-content")
      .element;
    const restoreEmptySelection = mockReadingSelection({
      selectedText: "   ",
      anchorElement: markdownElement,
    });
    document.dispatchEvent(new Event("selectionchange"));
    await nextTick();
    await flushPromises();
    expect(getSelectionQuestionButton()).toBeNull();
    restoreEmptySelection();

    const outsideElement = wrapper.get(".hero").element;
    const restoreOutsideSelection = mockReadingSelection({
      selectedText: "跨区域文本",
      anchorElement: outsideElement,
    });
    document.dispatchEvent(new Event("selectionchange"));
    await nextTick();
    await flushPromises();
    expect(getSelectionQuestionButton()).toBeNull();
    restoreOutsideSelection();
  });

  it("cite 固定详情打开时不会继续显示选区工具栏", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-cite-token='true']").trigger("click");
    await flushPromises();

    const markdownElement = wrapper.get(".section-card[data-section-id='section_001'] .markdown-content")
      .element;
    const restoreSelection = mockReadingSelection({
      selectedText: "正文",
      anchorElement: markdownElement,
    });
    document.dispatchEvent(new Event("selectionchange"));
    await nextTick();
    await flushPromises();

    expect(getSelectionQuestionButton()).toBeNull();
    restoreSelection();
  });

  it("选区逻辑不会向 Markdown 或 MathJax 正文插入包装节点", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const markdownWrapper = wrapper.get(
      ".section-card[data-section-id='section_001'] .markdown-content"
    );
    const htmlBeforeSelection = markdownWrapper.html();
    const restoreSelection = mockReadingSelection({
      selectedText: "x^2 + y^2",
      anchorElement: markdownWrapper.element,
    });

    document.dispatchEvent(new Event("selectionchange"));
    await nextTick();
    await flushPromises();

    expect(markdownWrapper.html()).toBe(htmlBeforeSelection);
    restoreSelection();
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

    await submitDeepChatQuestion("这个来源是什么意思？");

    expect(streamQuestionChatMock).toHaveBeenCalledWith({
      material_key: "sample-course",
      question_text: "这个来源是什么意思？",
      conversation_id: null,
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

  it("会在 section 旁打开历史会话并展示消息流", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-testid='section-conversation-button']").trigger("click");
    await flushPromises();

    expect(fetchMaterialQuestionConversationsMock).toHaveBeenCalledWith("sample-course");
    expect(fetchQuestionConversationDetailMock).toHaveBeenCalledWith("conversation_001");
    expect(getQuestionDeepChat().history).toEqual([
      { role: "user", text: "历史问题" },
      {
        role: "ai",
        html: expect.stringContaining("<strong>历史回答</strong>"),
      },
    ]);
  });

  it("左侧栏切换历史线程后，新会话入口会清空 conversation_id", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-testid='section-question-button']").trigger("click");
    await flushPromises();

    document.body.querySelector<HTMLButtonElement>("[data-testid='question-history-item']")?.click();
    await flushPromises();

    expect(fetchQuestionConversationDetailMock).toHaveBeenCalledWith("conversation_001");
    expect(getQuestionDeepChat().history).toEqual([
      { role: "user", text: "历史问题" },
      {
        role: "ai",
        html: expect.stringContaining("<strong>历史回答</strong>"),
      },
    ]);

    document.body.querySelector<HTMLButtonElement>(
      "[data-testid='question-new-conversation-button']"
    )?.click();
    await flushPromises();
    await submitDeepChatQuestion("换个角度问");

    expect(streamQuestionChatMock).toHaveBeenLastCalledWith({
      material_key: "sample-course",
      question_text: "换个角度问",
      conversation_id: null,
      anchor: {
        anchor_type: "section",
        period_id: "period_001",
        section_id: "section_001",
      },
      selected_text: null,
      context_excerpt: "正文",
    });
  });

  it("继续追问时会携带 conversation_id 并把新回答追加到消息流", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.find("[data-testid='section-conversation-button']").trigger("click");
    await flushPromises();
    const responses = await submitDeepChatQuestion("继续问一个例子");

    expect(streamQuestionChatMock).toHaveBeenLastCalledWith({
      material_key: "sample-course",
      question_text: "继续问一个例子",
      conversation_id: "conversation_001",
      anchor: {
        anchor_type: "section",
        period_id: "period_001",
        section_id: "section_001",
      },
      selected_text: null,
      context_excerpt: "正文",
    });
    expect(responses.every((item) => item.text === undefined)).toBe(true);
    expect(responses.at(-1)?.html).toContain("这是本次问题的回答。");
    expect(document.body.querySelector("[data-testid='question-thread']")).toBeNull();
  });

  it("会为 section 提供润色入口，并允许在原文和润色版之间切换", async () => {
    const wrapper = mount(App);

    await flushPromises();
    triggerSectionVisibility("section_001", true);
    await flushPromises();

    const polishButton = wrapper.get("[data-testid='section-polish-button']");
    expect(requestTextPolishingMock).toHaveBeenCalledWith(
      expect.objectContaining({
        target_type: "section",
        target_id: "section_001",
        source_text: "正文[cite:F0001]",
      })
    );
    expect(wrapper.text()).toContain("润色后的正文");

    await polishButton.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("正文");

    await wrapper.get("[data-testid='section-polish-button']").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("润色后的正文");
  });

  it("会在润色失败时保留原文并展示轻量错误提示", async () => {
    requestTextPolishingMock.mockImplementation((payload) => {
      if (payload.target_type === "section" && payload.target_id === "section_001") {
        return Promise.resolve({
          target_type: "section",
          target_id: "section_001",
          source_hash: payload.source_hash,
          status: "error",
          polished_text: null,
          cache_hit: false,
          error_code: "model_error",
          error_message: "上游模型暂时不可用。",
        });
      }
      return Promise.resolve(buildPolishingSuccessResponse(payload));
    });
    const wrapper = mount(App);

    await flushPromises();
    triggerSectionVisibility("section_001", true);
    await flushPromises();

    expect(wrapper.text()).toContain("正文");
    expect(wrapper.text()).toContain("上游模型暂时不可用。");
    expect(wrapper.findAll("[data-testid='section-polish-button']")).toHaveLength(0);
  });

  it("会在 section 进入视口后自动润色，并允许局部切换显示版本", async () => {
    const wrapper = mount(App);

    await flushPromises();

    const globalToggle = wrapper.get("[data-testid='global-polish-toggle']");
    expect(globalToggle.text()).toContain("自动润色");
    requestTextPolishingMock.mockClear();

    triggerSectionVisibility("section_001", true);
    await flushPromises();

    expect(requestTextPolishingMock).toHaveBeenCalledWith(
      expect.objectContaining({
        target_type: "section",
        target_id: "section_001",
      })
    );
    expect(wrapper.text()).toContain("润色后的正文");
    expect(wrapper.get("[data-testid='section-polish-button']").text()).toContain("看原文");

    await wrapper.get("[data-testid='section-polish-button']").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("正文");

    await wrapper.get("[data-testid='section-polish-button']").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("润色后的正文");
  });

  it("会在 cite 详情打开后自动润色 fragment/source 文本", async () => {
    const wrapper = mount(App);

    await flushPromises();
    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    expect(requestTextPolishingMock).toHaveBeenCalledWith(
      expect.objectContaining({
        target_type: "fragment",
        target_id: "F0001",
        source_text: "引用全文",
      })
    );
    expect(document.body.textContent).toContain("润色后的引用全文");
  });

  it("关闭自动润色后，不会再为新可见 section 或新打开来源自动请求", async () => {
    fetchViewerMaterialMock.mockResolvedValueOnce({
      ...buildViewerMaterial(),
      periods: [
        {
          ...buildViewerMaterial().periods[0],
          sections: [
            {
              ...buildViewerMaterial().periods[0].sections[0],
              section_id: "section_001",
            },
            {
              ...buildViewerMaterial().periods[0].sections[0],
              section_id: "section_002",
              content: "这是第二段同样足够长的正文内容。",
              content_with_cite: "这是第二段同样足够长的正文内容。[cite:F0001]",
              interaction_context: {
                ...buildViewerMaterial().periods[0].sections[0].interaction_context,
                section_id: "section_002",
              },
            },
          ],
        },
      ],
    });
    const wrapper = mount(App);

    await flushPromises();
    triggerSectionVisibility("section_001", true);
    await flushPromises();

    expect(requestTextPolishingMock).toHaveBeenCalledWith(
      expect.objectContaining({
        target_type: "section",
        target_id: "section_001",
      })
    );

    await wrapper.get("[data-testid='global-polish-toggle']").trigger("click");
    await flushPromises();

    const callCountAfterDisabling = requestTextPolishingMock.mock.calls.length;
    triggerSectionVisibility("section_002", true);
    await flushPromises();

    await wrapper.get("[data-cite-token='true']").trigger("click");
    await flushPromises();

    expect(requestTextPolishingMock.mock.calls.length).toBe(callCountAfterDisabling);
  });

  it("section 已有成功结果后重新进入视口，不会重复请求，也不会误切换回原文", async () => {
    const wrapper = mount(App);

    await flushPromises();
    triggerSectionVisibility("section_001", true);
    await flushPromises();

    expect(wrapper.text()).toContain("润色后的正文");
    await wrapper.get("[data-testid='section-polish-button']").trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("正文");

    triggerSectionVisibility("section_001", false);
    triggerSectionVisibility("section_001", true);
    await flushPromises();

    expect(
      requestTextPolishingMock.mock.calls.filter(
        ([payload]) =>
          payload.target_type === "section" && payload.target_id === "section_001"
      )
    ).toHaveLength(1);
    expect(wrapper.text()).toContain("正文");
    expect(wrapper.get("[data-testid='section-polish-button']").text()).toContain("看润色版");
  });

  it("error 目标不会因重新进入视口或局部按钮而无限自动重试", async () => {
    requestTextPolishingMock.mockImplementation((payload) => {
      if (payload.target_type === "section" && payload.target_id === "section_001") {
        return Promise.resolve({
          target_type: "section",
          target_id: "section_001",
          source_hash: payload.source_hash,
          status: "error",
          polished_text: null,
          cache_hit: false,
          error_code: "model_error",
          error_message: "上游模型暂时不可用。",
        });
      }
      return Promise.resolve(buildPolishingSuccessResponse(payload));
    });
    const wrapper = mount(App);

    await flushPromises();
    triggerSectionVisibility("section_001", true);
    await flushPromises();

    expect(
      requestTextPolishingMock.mock.calls.filter(
        ([payload]) =>
          payload.target_type === "section" && payload.target_id === "section_001"
      )
    ).toHaveLength(1);
    expect(wrapper.text()).toContain("上游模型暂时不可用。");
    expect(wrapper.findAll("[data-testid='section-polish-button']")).toHaveLength(0);

    triggerSectionVisibility("section_001", false);
    triggerSectionVisibility("section_001", true);
    await flushPromises();

    expect(
      requestTextPolishingMock.mock.calls.filter(
        ([payload]) =>
          payload.target_type === "section" && payload.target_id === "section_001"
      )
    ).toHaveLength(1);
  });

  it("能力关闭时不会显示绘图解释入口", async () => {
    fetchViewerMaterialMock.mockResolvedValueOnce({
      ...buildViewerMaterial(),
      capabilities: {
        ...buildViewerMaterial().capabilities,
        manual_strategy_invocation: false,
        available_manual_strategies: [],
      },
    } as ViewerMaterial);
    const wrapper = mount(App);

    await flushPromises();

    expect(wrapper.findAll("[data-testid='section-drawing-button']")).toHaveLength(0);
  });

  it("会提交附加说明并把成功结果内联展示在对应 section 下方", async () => {
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.get("[data-testid='section-drawing-button']").trigger("click");
    await flushPromises();
    await wrapper
      .get("[data-testid='drawing-instructions-input']")
      .setValue("画成流程图，突出前后关系");
    await wrapper.get("[data-testid='drawing-submit-button']").trigger("click");
    await flushPromises();

    expect(invokeManualStrategyMock).toHaveBeenCalledWith({
      material_key: "sample-course",
      material_fingerprint: "fingerprint_001",
      strategy_name: "drawing_explanation",
      anchor: {
        anchor_type: "section",
        period_id: "period_001",
        section_id: "section_001",
      },
      selected_text: null,
      drawing_instructions: "画成流程图，突出前后关系",
    });

    const drawingBlock = wrapper.get("[data-testid='drawing-result-section_001']");
    expect(drawingBlock.text()).toContain("绘图解释");
    expect(drawingBlock.text()).toContain("画成流程图，突出前后关系");
    expect(drawingBlock.find("img").attributes("src")).toContain("drawing-section_001");
  });

  it("同一 section 的绘图解释结果会继续叠加展示，并标记缓存命中", async () => {
    invokeManualStrategyMock
      .mockResolvedValueOnce(
        buildDrawingExplanationResponse({
          material_key: "sample-course",
          material_fingerprint: "fingerprint_001",
          section_id: "section_001",
          drawing_instructions: "先画结构图",
          created_at: "2026-01-01T00:00:20+00:00",
        })
      )
      .mockResolvedValueOnce(
        buildDrawingExplanationResponse({
          material_key: "sample-course",
          material_fingerprint: "fingerprint_001",
          section_id: "section_001",
          drawing_instructions: "再强调变量关系",
          cache_hit: true,
          created_at: "2026-01-01T00:01:20+00:00",
        })
      );
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.get("[data-testid='section-drawing-button']").trigger("click");
    await wrapper.get("[data-testid='drawing-instructions-input']").setValue("先画结构图");
    await wrapper.get("[data-testid='drawing-submit-button']").trigger("click");
    await flushPromises();

    await wrapper.get("[data-testid='section-drawing-button']").trigger("click");
    await wrapper.get("[data-testid='drawing-instructions-input']").setValue("再强调变量关系");
    await wrapper.get("[data-testid='drawing-submit-button']").trigger("click");
    await flushPromises();

    const drawings = wrapper.findAll("[data-testid='drawing-result-section_001']");
    expect(drawings).toHaveLength(2);
    expect(drawings[0].text()).toContain("先画结构图");
    expect(drawings[1].text()).toContain("再强调变量关系");
    expect(drawings[1].text()).toContain("已复用缓存");
  });

  it("绘图解释失败后允许按原参数重试", async () => {
    invokeManualStrategyMock
      .mockRejectedValueOnce(new Error("上游图片接口暂时不可用。"))
      .mockResolvedValueOnce(
        buildDrawingExplanationResponse({
          material_key: "sample-course",
          material_fingerprint: "fingerprint_001",
          section_id: "section_001",
          drawing_instructions: "强调变量关系",
        })
      );
    const wrapper = mount(App);

    await flushPromises();

    await wrapper.get("[data-testid='section-drawing-button']").trigger("click");
    await wrapper
      .get("[data-testid='drawing-instructions-input']")
      .setValue("强调变量关系");
    await wrapper.get("[data-testid='drawing-submit-button']").trigger("click");
    await flushPromises();

    const failedBlock = wrapper.get("[data-testid='drawing-result-section_001']");
    expect(failedBlock.text()).toContain("上游图片接口暂时不可用。");

    await failedBlock.get("[data-testid='drawing-retry-button']").trigger("click");
    await flushPromises();

    expect(invokeManualStrategyMock).toHaveBeenNthCalledWith(2, {
      material_key: "sample-course",
      material_fingerprint: "fingerprint_001",
      strategy_name: "drawing_explanation",
      anchor: {
        anchor_type: "section",
        period_id: "period_001",
        section_id: "section_001",
      },
      selected_text: null,
      drawing_instructions: "强调变量关系",
    });
    expect(wrapper.findAll("[data-testid='drawing-result-section_001']")).toHaveLength(2);
  });

  it("不同 section 的绘图解释状态彼此独立", async () => {
    fetchViewerMaterialMock.mockResolvedValueOnce({
      ...buildViewerMaterial(),
      periods: [
        {
          ...buildViewerMaterial().periods[0],
          sections: [
            buildViewerMaterial().periods[0].sections[0],
            {
              ...buildViewerMaterial().periods[0].sections[0],
              section_id: "section_002",
              content: "第二段正文",
              content_with_cite: "第二段正文[cite:F0001]",
              interaction_context: {
                ...buildViewerMaterial().periods[0].sections[0].interaction_context,
                section_id: "section_002",
              },
            },
          ],
        },
      ],
    } as ViewerMaterial);
    invokeManualStrategyMock
      .mockResolvedValueOnce(
        buildDrawingExplanationResponse({
          material_key: "sample-course",
          material_fingerprint: "fingerprint_001",
          section_id: "section_001",
          drawing_instructions: "第一段",
        })
      )
      .mockResolvedValueOnce(
        buildDrawingExplanationResponse({
          material_key: "sample-course",
          material_fingerprint: "fingerprint_001",
          section_id: "section_002",
          drawing_instructions: "第二段",
        })
      );
    const wrapper = mount(App);

    await flushPromises();

    const drawingButtons = wrapper.findAll("[data-testid='section-drawing-button']");
    await drawingButtons[0].trigger("click");
    await wrapper.get("[data-testid='drawing-instructions-input']").setValue("第一段");
    await wrapper.get("[data-testid='drawing-submit-button']").trigger("click");
    await flushPromises();

    await drawingButtons[1].trigger("click");
    await wrapper.get("[data-testid='drawing-instructions-input']").setValue("第二段");
    await wrapper.get("[data-testid='drawing-submit-button']").trigger("click");
    await flushPromises();

    expect(wrapper.findAll("[data-testid='drawing-result-section_001']")).toHaveLength(1);
    expect(wrapper.findAll("[data-testid='drawing-result-section_002']")).toHaveLength(1);
    expect(wrapper.text()).toContain("第一段");
    expect(wrapper.text()).toContain("第二段");
  });
});
