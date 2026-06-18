<script setup lang="ts">
/**
 * 作用：
 *   组织最小 viewer 页面，把材料列表、period 导航、正文和 slide 侧栏组合到一起。
 *
 * 调用场景：
 *   前端应用启动后作为根组件挂载。
 */

import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import "./registerDeepChat";

import {
  fetchMaterialQuestionConversations,
  fetchQuestionConversationDetail,
  fetchMaterialSummaries,
  fetchViewerMaterial,
  invokeManualStrategy,
  requestTextPolishing,
  streamQuestionChat,
} from "./api";
import { typesetElement } from "./composables/useMathJax";
import MarkdownContent from "./components/MarkdownContent.vue";
import type { InlinePptPreviewPayload } from "./components/MarkdownContent.vue";
import QuizInteractiveBlock from "./components/QuizInteractiveBlock.vue";
import SlideTextContent from "./components/SlideTextContent.vue";
import { renderMarkdownWithProtectedMath } from "./utils/renderMarkdown";
import type {
  DrawingExplanationResultPayload,
  ManualStrategyInvocationRequest,
  QuestionConversationDetail,
  QuestionConversationSummary,
  QuestionConversationMessage,
  QuestionChatStreamEvent,
  SubmitQuestionPayload,
  ViewerAuxiliaryEntry,
  ViewerCitationSlideSource,
  ViewerCitationSource,
  ViewerAdaptivePeriodBlock,
  ViewerMaterial,
  ViewerMaterialSummary,
  ViewerPeriod,
  ViewerSection,
  ViewerSlide,
  ViewerTextPolishingResponse,
} from "./types";

type TextPolishingTargetType = "section" | "fragment" | "period_summary";

interface TextPolishingTask {
  key: string;
  targetType: TextPolishingTargetType;
  targetId: string;
  sourceText: string;
  sourceHash: string;
}

interface TextPolishingOverlayState {
  targetType: TextPolishingTargetType;
  targetId: string;
  sourceHash: string;
  status: "idle" | "loading" | "success" | "error";
  polishedText: string | null;
  errorMessage: string | null;
  cacheHit: boolean;
  showPolished: boolean;
}

type DrawingExplanationEntryStatus = "loading" | "success" | "error";

interface DrawingExplanationEntry {
  entryId: string;
  status: DrawingExplanationEntryStatus;
  drawingInstructions: string;
  selectedText: string | null;
  cacheHit: boolean;
  result: DrawingExplanationResultPayload | null;
  errorMessage: string | null;
  createdAt: string;
}

interface DrawingExplanationComposerState {
  anchor: ManualStrategyInvocationRequest["anchor"];
  drawingInstructions: string;
  selectedText: string | null;
  submitting: boolean;
  errorMessage: string;
  currentDraftEntryId: string | null;
}

interface QuestionComposerState {
  anchor: SubmitQuestionPayload["anchor"];
  conversationId: string | null;
  conversationLoading: boolean;
  messages: QuestionConversationMessage[];
  contextExcerpt: string | null;
  selectedText: string | null;
  targetLabel: string;
  periodLabel: string;
  sectionLabel: string;
}

interface QuestionWorkspaceState {
  conversations: QuestionConversationSummary[];
  loading: boolean;
  errorMessage: string;
}

interface DeepChatSignals {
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

interface DeepChatConnectConfig {
  handler: (body: unknown, signals: DeepChatSignals) => Promise<void>;
  stream: {
    simulation: boolean;
    partialRender: boolean;
  };
}

interface SelectionQuestionToolbarState {
  sectionId: string;
  selectedText: string;
  style: Record<string, string>;
}

interface MaterialCourseGroup {
  courseId: string;
  courseName: string;
  materials: ViewerMaterialSummary[];
}

const materials = ref<ViewerMaterialSummary[]>([]);
const currentMaterial = ref<ViewerMaterial | null>(null);
const selectedMaterialKey = ref<string>("");
const activePeriodId = ref<string>("");
const activeAuxiliaryEntryId = ref<string>("");
const selectedSlideInstanceId = ref<string>("");
const isMaterialsPanelCollapsed = ref(false);
const collapsedMaterialCourseIds = ref<Record<string, boolean>>({});
const previewingSlide = ref<ViewerSlide | null>(null);
const lastInlinePptPreviewTrigger = ref<HTMLElement | null>(null);
const loading = ref(false);
const errorMessage = ref("");
const readerFontSizePx = ref(16);
const readerFontSizeInput = ref("16");
const questionComposer = ref<QuestionComposerState | null>(null);
const questionDeepChatElement = ref<HTMLElement | null>(null);
const questionWorkspace = ref<QuestionWorkspaceState>({
  conversations: [],
  loading: false,
  errorMessage: "",
});
const questionSubmitting = ref(false);
const questionStatusMessage = ref("");
const selectionQuestionToolbar = ref<SelectionQuestionToolbarState | null>(null);
const isCitationPinnedModalOpen = ref(false);
const autoTextPolishingEnabled = ref(true);
const textPolishingStateByKey = ref<Record<string, TextPolishingOverlayState>>({});
const visibleSectionIds = ref<Record<string, boolean>>({});
const drawingExplanationComposerBySectionId = ref<
  Record<string, DrawingExplanationComposerState | null>
>({});
const drawingExplanationEntriesBySectionId = ref<Record<string, DrawingExplanationEntry[]>>({});

const sectionCardElementMap = new Map<string, HTMLElement>();
const textPolishingTaskQueue: TextPolishingTask[] = [];
const queuedTextPolishingKeys = new Set<string>();
const inflightTextPolishingKeys = new Set<string>();
const maxConcurrentTextPolishingRequests = 2;
let activeTextPolishingRequests = 0;
let sectionVisibilityObserver: IntersectionObserver | null = null;
let questionDeepChatTypesetTimer: number | null = null;

const readerFontSizeValue = computed(() => `${readerFontSizePx.value}px`);
const questionDeepChatHistory = computed(() =>
  (questionComposer.value?.messages ?? []).map((message) =>
    message.role === "user"
      ? {
          role: "user",
          text: message.content,
        }
      : {
          role: "ai",
          html: renderQuestionAnswerHtml(message.content),
        }
  )
);
const questionDeepChatConnect = computed<DeepChatConnectConfig>(() => ({
  handler: handleDeepChatQuestion,
  stream: {
    simulation: false,
    partialRender: false,
  },
}));
const questionDeepChatAuxiliaryStyle = `
  .question-chat-markdown {
    color: #27374c;
    font-size: 0.95rem;
    line-height: 1.65;
    overflow-wrap: anywhere;
  }
  .question-chat-markdown p {
    margin: 0 0 0.7em;
  }
  .question-chat-markdown p:last-child {
    margin-bottom: 0;
  }
  .question-chat-markdown :is(h1, h2, h3, h4) {
    margin: 0.85em 0 0.45em;
    color: #17355e;
    line-height: 1.3;
  }
  .question-chat-markdown ul,
  .question-chat-markdown ol {
    margin: 0.45em 0 0.7em;
    padding-left: 1.35em;
  }
  .question-chat-markdown li + li {
    margin-top: 0.25em;
  }
  .question-chat-markdown code {
    border-radius: 4px;
    background: rgba(23, 53, 94, 0.08);
    padding: 0.12em 0.32em;
  }
  .question-chat-markdown pre {
    overflow: auto;
    border-radius: 8px;
    background: #172033;
    color: #eef4ff;
    padding: 0.75em;
  }
  .question-chat-markdown pre code {
    background: transparent;
    padding: 0;
  }
  .question-chat-markdown mjx-container {
    max-width: 100%;
    overflow-x: auto;
    overflow-y: hidden;
  }
`;
const activeQuestionConversationId = computed(() => questionComposer.value?.conversationId ?? null);
/**
 * 作用：
 *   把单一的正文字号状态扩展为多组阅读语义变量，供正文、摘要和解释区统一消费。
 *
 * 关键输入输出：
 *   输入为当前生效的正文字号像素值；输出为根容器 style 绑定使用的 CSS 变量字典。
 *
 * 调用场景：
 *   根容器渲染时调用，让各阅读区在不新增状态入口的前提下共享同一字号来源。
 */
const readerTypographyVariables = computed<Record<string, string>>(() => {
  const summaryFontSizePx = Math.max(12, Math.round(readerFontSizePx.value * 0.94));
  const explanationFontSizePx = Math.max(12, Math.round(readerFontSizePx.value * 0.96));
  return {
    "--reader-font-size": readerFontSizeValue.value,
    "--reader-body-font-size": readerFontSizeValue.value,
    "--reader-body-line-height": "1.75",
    "--reader-summary-font-size": `${summaryFontSizePx}px`,
    "--reader-summary-line-height": "1.68",
    "--reader-explanation-font-size": `${explanationFontSizePx}px`,
    "--reader-explanation-line-height": "1.65",
  };
});
const textPolishingEnabled = computed(
  () => currentMaterial.value?.capabilities.text_polishing ?? false
);
const manualStrategyEnabled = computed(
  () => currentMaterial.value?.capabilities.manual_strategy_invocation ?? false
);
const availableManualStrategies = computed(
  () => currentMaterial.value?.capabilities.available_manual_strategies ?? []
);
const textPolishingMinLength = computed(
  () => currentMaterial.value?.capabilities.text_polishing_min_length ?? 0
);
const groupedMaterials = computed<MaterialCourseGroup[]>(() => {
  const groups = new Map<
    string,
    { courseName: string; materials: Array<{ material: ViewerMaterialSummary; index: number }> }
  >();
  materials.value.forEach((material, index) => {
    const courseId = material.course_id || "unknown";
    const existingGroup = groups.get(courseId);
    if (existingGroup) {
      existingGroup.materials.push({ material, index });
    } else {
      groups.set(courseId, {
        courseName: material.course_name || courseId,
        materials: [{ material, index }],
      });
    }
  });
  return [...groups.entries()].map(([courseId, group]) => ({
    courseId,
    courseName: group.courseName,
    materials: group.materials
      .sort((left, right) => {
        const leftOrder = left.material.lesson_order ?? Number.MAX_SAFE_INTEGER;
        const rightOrder = right.material.lesson_order ?? Number.MAX_SAFE_INTEGER;
        if (leftOrder !== rightOrder) {
          return leftOrder - rightOrder;
        }
        if (left.index !== right.index) {
          return left.index - right.index;
        }
        return left.material.key.localeCompare(right.material.key);
      })
      .map((item) => item.material),
  }));
});
const renderedSections = computed(() => {
  if (!currentMaterial.value || !activePeriod.value) {
    return [];
  }
  return [
    ...currentMaterial.value.before_all_sections,
    ...activePeriod.value.sections,
    ...currentMaterial.value.after_all_sections,
  ];
});

const activePeriod = computed(() => {
  if (!currentMaterial.value) {
    return null;
  }
  return (
    currentMaterial.value.periods.find((period) => period.period_id === activePeriodId.value) ??
    currentMaterial.value.periods[0] ??
    null
  );
});

const auxiliarySidebar = computed(() => currentMaterial.value?.auxiliary_sidebar ?? null);

const activeAuxiliaryEntry = computed<ViewerAuxiliaryEntry | null>(() => {
  if (!auxiliarySidebar.value) {
    return null;
  }
  return (
    auxiliarySidebar.value.entries.find(
      (entry) => entry.entry_id === activeAuxiliaryEntryId.value
    ) ?? null
  );
});

/**
 * 作用：
 *   读取当前 period 的 adaptive blocks，并兼容历史产物缺失字段的情况。
 *
 * 调用场景：
 *   阅读流渲染 section 内补充、derived section 和 period 补充区时调用。
 */
function getActiveAdaptiveBlocks(): ViewerAdaptivePeriodBlock[] {
  return activePeriod.value?.adaptive_blocks ?? [];
}

/**
 * 作用：
 *   按目标 section 与 placement 筛选 adaptive blocks。
 *
 * 关键输入输出：
 *   输入为 section id 和挂载位置；输出为匹配的 block 列表。
 *
 * 调用场景：
 *   section 卡片内部和 section 之后的 inline block 渲染时调用。
 */
function getAdaptiveBlocksForSection(
  sectionId: string,
  placement: ViewerAdaptivePeriodBlock["placement"]
): ViewerAdaptivePeriodBlock[] {
  return getActiveAdaptiveBlocks().filter(
    (block) => block.placement === placement && block.anchor_section_id === sectionId
  );
}

/**
 * 作用：
 *   获取某个 base section 之后应内联展示的 derived/adaptive blocks。
 *
 * 调用场景：
 *   阅读流需要在不修改 base sections 的前提下展示 derived section 时调用。
 */
function getAdaptiveBlocksAfterSection(sectionId: string): ViewerAdaptivePeriodBlock[] {
  return getActiveAdaptiveBlocks().filter(
    (block) =>
      block.insertion_after_section_id === sectionId ||
      (block.placement === "derived_section" && block.base_section_ids.includes(sectionId))
  );
}

/**
 * 作用：
 *   获取 period 级补充 blocks。
 *
 * 调用场景：
 *   period 阅读流末尾渲染不归属单个 section 的补充内容时调用。
 */
function getPeriodSupplementBlocks(): ViewerAdaptivePeriodBlock[] {
  return getActiveAdaptiveBlocks().filter((block) => block.placement === "period_supplement");
}

/**
 * 作用：
 *   把阅读字号语义变量同步到文档根节点，确保 Teleport 到 `body` 的阅读弹层也能继承同一套字号配置。
 *
 * 关键输入输出：
 *   输入为当前计算得到的 CSS 变量字典；输出为更新后的 `document.documentElement.style`。
 *
 * 调用场景：
 *   正文字号初始化、用户修改字号以及组件卸载清理时调用。
 */
function syncReaderTypographyVariablesToDocument(
  variables: Record<string, string> | null
): void {
  if (typeof document === "undefined") {
    return;
  }
  for (const variableName of Object.keys(readerTypographyVariables.value)) {
    if (variables) {
      document.documentElement.style.setProperty(variableName, variables[variableName] ?? "");
    } else {
      document.documentElement.style.removeProperty(variableName);
    }
  }
}

/**
 * 作用：
 *   载入材料列表，并在有结果时默认打开第一份材料。
 *
 * 调用场景：
 *   根组件初始化时调用一次。
 */
async function loadMaterials(): Promise<void> {
  loading.value = true;
  errorMessage.value = "";
  try {
    materials.value = await fetchMaterialSummaries();
    if (materials.value.length > 0) {
      await loadMaterial(materials.value[0].key);
    }
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "加载材料列表失败。";
  } finally {
    loading.value = false;
  }
}

/**
 * 作用：
 *   切换当前查看的学习材料，并初始化 period 与 slide 选中状态。
 *
 * 调用场景：
 *   页面首次进入或用户切换材料时调用。
 */
async function loadMaterial(materialKey: string): Promise<void> {
  loading.value = true;
  errorMessage.value = "";
  try {
    const material = await fetchViewerMaterial(materialKey);
    currentMaterial.value = material;
    resetTextPolishingRuntimeState();
    resetDrawingExplanationRuntimeState();
    closeQuestionComposer();
    closeSelectionQuestionToolbar();
    selectedMaterialKey.value = materialKey;
    expandMaterialCourseForKey(materialKey);
    activePeriodId.value = material.periods[0]?.period_id ?? "";
    activeAuxiliaryEntryId.value = "";
    selectedSlideInstanceId.value = material.periods[0]?.slides[0]?.slide_instance_id ?? "";
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "加载材料详情失败。";
  } finally {
    loading.value = false;
  }
}

/**
 * 作用：
 *   切换当前阅读的 period，并在该 period 有 slide 时重置选中 slide。
 *
 * 调用场景：
 *   用户点击 period 导航时调用。
 */
function selectPeriod(periodId: string): void {
  closeSelectionQuestionToolbar();
  activePeriodId.value = periodId;
  activeAuxiliaryEntryId.value = "";
  selectedSlideInstanceId.value =
    currentMaterial.value?.periods.find((period) => period.period_id === periodId)?.slides[0]
      ?.slide_instance_id ?? "";
}

/**
 * 作用：
 *   切换到某个辅助入口，并保留当前 period 阅读状态不变。
 *
 * 调用场景：
 *   用户点击左侧“附加内容”区块中的入口按钮时调用。
 */
function selectAuxiliaryEntry(entryId: string): void {
  closeSelectionQuestionToolbar();
  activeAuxiliaryEntryId.value = entryId;
}

/**
 * 作用：
 *   打开 slide 图片放大预览层，同时保留当前 slide 的上下文信息。
 *
 * 调用场景：
 *   用户点击 slide 缩略图时调用。
 */
function openSlidePreview(slide: ViewerSlide): void {
  previewingSlide.value = slide;
}

/**
 * 作用：
 *   把 cite 弹层里的 PPT 证据映射到统一的 slide 预览弹层，
 *   优先复用当前材料中已有的 `ViewerSlide`，找不到时再构造回退预览对象。
 *
 * 关键输入输出：
 *   输入为 cite 中的单个 PPT 来源；输出通过响应式状态打开统一 preview overlay。
 *
 * 调用场景：
 *   `MarkdownContent` 在 cite pinned modal 中点击 PPT 图片时调用。
 */
function openCitationSlidePreview(slide: ViewerCitationSlideSource): void {
  const matchedSlide = currentMaterial.value?.periods
    .flatMap((period) => period.slides)
    .find(
      (item) =>
        item.slide_id === slide.slide_id &&
        item.page_index === slide.page_index &&
        item.image_url === slide.image_url
    );
  if (matchedSlide) {
    openSlidePreview(matchedSlide);
    return;
  }

  openSlidePreview({
    slide_instance_id: `citation:${slide.slide_id}:${slide.page_index}`,
    period_id: activePeriodId.value,
    slide_id: slide.slide_id,
    page_index: slide.page_index,
    image_url: slide.image_url ?? null,
    source_file_url: null,
    slide_type: "citation",
    visual_content_type: "citation_source",
    extracted_text: slide.extracted_text,
    vlm_summary: slide.vlm_summary,
    visual_entities: [...slide.visual_entities],
    formula_notes: [...slide.formula_notes],
    renderer_type: "slide_card",
    interaction_context: {
      material_id: currentMaterial.value?.material_id ?? "",
      period_id: activePeriodId.value,
      slide_instance_id: `citation:${slide.slide_id}:${slide.page_index}`,
      slide_id: slide.slide_id,
      anchor_type: "slide",
    },
  });
}

/**
 * 作用：
 *   把图片 URL 规范化为可比较的资源键，兼容相对 URL 与同源绝对 URL。
 *
 * 关键输入输出：
 *   输入为图片 URL；输出优先为 pathname + search，解析失败时回退为原始字符串。
 *
 * 调用场景：
 *   正文 inline PPT 图片需要匹配现有 slide 元数据时调用。
 */
function normalizePreviewImageUrl(sourceUrl: string | null | undefined): string {
  const trimmedUrl = sourceUrl?.trim();
  if (!trimmedUrl) {
    return "";
  }
  try {
    const parsedUrl = new URL(trimmedUrl, window.location.origin);
    return `${parsedUrl.pathname}${parsedUrl.search}`;
  } catch {
    return trimmedUrl;
  }
}

function findSlideByImageUrl(imageUrl: string): ViewerSlide | null {
  const targetKey = normalizePreviewImageUrl(imageUrl);
  if (!targetKey || !currentMaterial.value) {
    return null;
  }
  const currentPeriodSlides = activePeriod.value?.slides ?? [];
  const allSlides = currentMaterial.value.periods.flatMap((period) => period.slides);
  return (
    currentPeriodSlides.find(
      (slide) => normalizePreviewImageUrl(slide.image_url) === targetKey
    ) ??
    allSlides.find((slide) => normalizePreviewImageUrl(slide.image_url) === targetKey) ??
    null
  );
}

function buildInlineFallbackSlide(payload: InlinePptPreviewPayload): ViewerSlide {
  const fallbackTitle = payload.altText.trim() || "PPT 图片预览";
  const fallbackSummary = payload.captionText.trim() || fallbackTitle;
  return {
    slide_instance_id: `inline:${payload.imageUrl}`,
    period_id: activePeriodId.value,
    slide_id: fallbackTitle,
    page_index: 0,
    image_url: payload.imageUrl,
    source_file_url: null,
    slide_type: "PPT 图片预览",
    visual_content_type: "inline_markdown",
    extracted_text: fallbackSummary,
    vlm_summary: fallbackSummary,
    visual_entities: [],
    formula_notes: [],
    renderer_type: "slide_card",
    interaction_context: {
      material_id: currentMaterial.value?.material_id ?? "",
      period_id: activePeriodId.value,
      slide_instance_id: `inline:${payload.imageUrl}`,
      slide_id: fallbackTitle,
      anchor_type: "slide",
    },
  };
}

/**
 * 作用：
 *   打开正文 Markdown PPT 图片的大图预览，并优先复用当前材料中已有的 slide 元数据。
 *
 * 调用场景：
 *   `MarkdownContent` 识别到正文中的 PPT 图片点击或键盘打开事件后调用。
 */
function openInlinePptPreview(payload: InlinePptPreviewPayload): void {
  lastInlinePptPreviewTrigger.value = payload.triggerElement;
  const matchedSlide = findSlideByImageUrl(payload.imageUrl);
  openSlidePreview(matchedSlide ?? buildInlineFallbackSlide(payload));
}

/**
 * 作用：
 *   截取适合随问题一起提交的上下文片段，避免前端发送完整正文。
 *
 * 调用场景：
 *   section 和 cite 提问入口在打开提问面板前调用。
 */
function buildContextExcerpt(source: string): string {
  const normalized = source.replace(/\s+/g, " ").trim();
  if (normalized.length <= 500) {
    return normalized;
  }
  return `${normalized.slice(0, 497).trim()}...`;
}

/**
 * 作用：
 *   获取 section 所属 period 的可读标签，用于提问浮层显示上下文。
 *
 * 调用场景：
 *   任意提问入口构造 question composer 时调用。
 */
function getSectionPeriodLabel(section: ViewerSection): string {
  const periodId = section.interaction_context.period_id ?? section.period_id ?? activePeriodId.value;
  const period = currentMaterial.value?.periods.find((item) => item.period_id === periodId);
  return period?.title || periodId || "当前 period";
}

/**
 * 作用：
 *   获取 section 的可读标签，优先展示内容类型，回退到 section id。
 *
 * 调用场景：
 *   提问浮层顶部展示上下文和构造 targetLabel 时调用。
 */
function getSectionLabel(section: ViewerSection): string {
  return section.content_type || section.section_id;
}

/**
 * 作用：
 *   统一重置提问输入与提示状态，避免各入口重复维护。
 *
 * 调用场景：
 *   section、cite、历史会话和选区提问入口打开 composer 时调用。
 */
function resetQuestionComposerDraft(): void {
  questionStatusMessage.value = "";
}

/**
 * 作用：
 *   刷新课程级问答会话列表，供提问工作区左侧栏展示。
 *
 * 调用场景：
 *   打开工作区、切换材料或发送新问题后调用，保证历史栏与后端状态同步。
 */
async function refreshQuestionWorkspaceConversations(): Promise<void> {
  if (!currentMaterial.value) {
    questionWorkspace.value = {
      conversations: [],
      loading: false,
      errorMessage: "",
    };
    return;
  }
  questionWorkspace.value = {
    ...questionWorkspace.value,
    loading: true,
    errorMessage: "",
  };
  try {
    const result = await fetchMaterialQuestionConversations(currentMaterial.value.material_key);
    questionWorkspace.value = {
      conversations: result.items,
      loading: false,
      errorMessage: "",
    };
  } catch (error) {
    questionWorkspace.value = {
      ...questionWorkspace.value,
      loading: false,
      errorMessage: error instanceof Error ? error.message : "读取历史会话失败。",
    };
  }
}

/**
 * 作用：
 *   生成历史会话条目的主标题，优先展示最新用户问题预览。
 *
 * 调用场景：
 *   提问工作区左侧历史栏渲染每个 conversation 时调用。
 */
function getQuestionConversationTitle(conversation: QuestionConversationSummary): string {
  return conversation.preview_text?.trim() || "未命名会话";
}

/**
 * 作用：
 *   生成历史会话来源说明，帮助用户区分 section、cite 或选区发起的线程。
 *
 * 调用场景：
 *   提问工作区左侧历史栏渲染每个 conversation 时调用。
 */
function getQuestionConversationMeta(conversation: QuestionConversationSummary): string {
  const anchor = conversation.anchor;
  if (anchor.cite_id) {
    return `${anchor.anchor_type} · ${anchor.cite_id}`;
  }
  if (anchor.section_id) {
    return `${anchor.anchor_type} · ${anchor.section_id}`;
  }
  return anchor.anchor_type;
}

/**
 * 作用：
 *   创建或替换当前提问草稿，并同步打开课程级历史工作区。
 *
 * 调用场景：
 *   section、cite 和选区提问入口进入新会话草稿时调用。
 */
function openQuestionDraft(draft: Omit<QuestionComposerState, "conversationId" | "conversationLoading" | "messages">): void {
  questionComposer.value = {
    ...draft,
    conversationId: null,
    conversationLoading: false,
    messages: [],
  };
  resetQuestionComposerDraft();
  void refreshQuestionWorkspaceConversations();
}

/**
 * 作用：
 *   基于当前阅读锚点重新开启一个空白会话草稿。
 *
 * 调用场景：
 *   提问工作区左侧“新会话”按钮点击时调用，避免误复用当前历史线程。
 */
function startNewQuestionFromCurrentContext(): void {
  if (!questionComposer.value) {
    return;
  }
  openQuestionDraft({
    anchor: questionComposer.value.anchor,
    contextExcerpt: questionComposer.value.contextExcerpt,
    selectedText: questionComposer.value.selectedText,
    targetLabel: questionComposer.value.targetLabel,
    periodLabel: questionComposer.value.periodLabel,
    sectionLabel: questionComposer.value.sectionLabel,
  });
}

/**
 * 作用：
 *   读取当前浏览器选中文本，作为可选问题上下文。
 *
 * 调用场景：
 *   用户从 section 或 cite 详情中发起提问时调用。
 */
function getSelectedText(): string | null {
  const selectedText = window.getSelection()?.toString().trim();
  return selectedText || null;
}

/**
 * 作用：
 *   清理浏览器当前选区，防止后续按钮入口误继承旧的选中文本。
 *
 * 调用场景：
 *   选区提问冻结上下文后，以及关闭选区工具栏时调用。
 */
function clearBrowserSelection(): void {
  window.getSelection()?.removeAllRanges();
}

/**
 * 作用：
 *   计算选区工具栏的 fixed 定位，保证工具栏尽量贴近选区且不溢出视口。
 *
 * 关键输入输出：
 *   输入为浏览器 Range 矩形；输出为可直接绑定到工具栏的 style。
 *
 * 调用场景：
 *   `updateSelectionQuestionToolbar()` 解析有效正文选区后调用。
 */
function buildSelectionToolbarStyle(rect: DOMRect): Record<string, string> {
  const toolbarWidth = 92;
  const toolbarHeight = 42;
  const left = Math.min(
    Math.max(12, rect.left + rect.width / 2 - toolbarWidth / 2),
    window.innerWidth - toolbarWidth - 12
  );
  const preferredTop = rect.top - toolbarHeight - 8;
  const top = preferredTop >= 12 ? preferredTop : Math.min(window.innerHeight - toolbarHeight - 12, rect.bottom + 8);
  return {
    left: `${left}px`,
    top: `${Math.max(12, top)}px`,
  };
}

/**
 * 作用：
 *   判断 DOM 节点是否位于当前 section 正文区域内。
 *
 * 调用场景：
 *   校验 selection 起止点没有跨出 section 正文时调用。
 */
function isNodeInsideSectionContent(node: Node, sectionElement: HTMLElement): boolean {
  const element = node instanceof HTMLElement ? node : node.parentElement;
  return Boolean(element?.closest(".markdown-content") && sectionElement.contains(element));
}

/**
 * 作用：
 *   判断 cite 固定详情是否仍真实存在，避免组件间关闭动作留下过期状态。
 *
 * 调用场景：
 *   正文选区变化时用于决定是否允许显示选区工具栏。
 */
function hasActiveCitationPinnedModal(): boolean {
  if (!isCitationPinnedModalOpen.value) {
    return false;
  }
  const isModalPresent = Boolean(document.querySelector(".inline-cite-modal-overlay"));
  if (!isModalPresent) {
    isCitationPinnedModalOpen.value = false;
  }
  return isModalPresent;
}

/**
 * 作用：
 *   从当前浏览器选区解析可提问的 section 与文本，忽略空选区和跨 section 选区。
 *
 * 调用场景：
 *   selectionchange、mouseup 和键盘选择后更新选区工具栏时调用。
 */
function updateSelectionQuestionToolbar(): void {
  if (!currentMaterial.value?.capabilities.question || hasActiveCitationPinnedModal()) {
    closeSelectionQuestionToolbar(false);
    return;
  }
  const selection = window.getSelection();
  const selectedText = selection?.toString().trim() ?? "";
  if (!selection || selection.rangeCount === 0 || selection.isCollapsed || !selectedText) {
    closeSelectionQuestionToolbar(false);
    return;
  }
  const range = selection.getRangeAt(0);
  const commonNode = range.commonAncestorContainer;
  const commonElement = commonNode instanceof HTMLElement ? commonNode : commonNode.parentElement;
  const sectionElement = commonElement?.closest<HTMLElement>("[data-section-id]");
  if (!sectionElement) {
    closeSelectionQuestionToolbar(false);
    return;
  }
  const sectionId = sectionElement.dataset.sectionId;
  if (!sectionId || !isNodeInsideSectionContent(range.startContainer, sectionElement) || !isNodeInsideSectionContent(range.endContainer, sectionElement)) {
    closeSelectionQuestionToolbar(false);
    return;
  }
  const rect = range.getBoundingClientRect();
  if (!Number.isFinite(rect.left) || (!rect.width && !rect.height)) {
    closeSelectionQuestionToolbar(false);
    return;
  }
  selectionQuestionToolbar.value = {
    sectionId,
    selectedText,
    style: buildSelectionToolbarStyle(rect),
  };
}

/**
 * 作用：
 *   关闭选区工具栏，并可选清理浏览器原生选区。
 *
 * 调用场景：
 *   点击外部、Esc、打开提问面板、切换材料或切换 period 时调用。
 */
function closeSelectionQuestionToolbar(shouldClearSelection = true): void {
  selectionQuestionToolbar.value = null;
  if (shouldClearSelection) {
    clearBrowserSelection();
  }
}

/**
 * 作用：
 *   打开 section 级提问面板，并记录 section 交互上下文。
 *
 * 调用场景：
 *   用户点击任意正文 section 的提问按钮时调用。
 */
function openSectionQuestion(section: ViewerSection): void {
  if (!currentMaterial.value) {
    return;
  }
  const selectedText = getSelectedText();
  openQuestionDraft({
    anchor: {
      anchor_type: "section",
      period_id: section.interaction_context.period_id,
      section_id: section.interaction_context.section_id,
    },
    contextExcerpt: buildContextExcerpt(section.content),
    selectedText,
    targetLabel: getSectionLabel(section),
    periodLabel: getSectionPeriodLabel(section),
    sectionLabel: getSectionLabel(section),
  });
}

/**
 * 作用：
 *   判断当前材料是否开放了绘图解释这类手动策略入口。
 *
 * 调用场景：
 *   section 工具栏渲染“绘图解释”按钮前调用。
 */
function canInvokeDrawingExplanation(): boolean {
  return manualStrategyEnabled.value && availableManualStrategies.value.includes("drawing_explanation");
}

/**
 * 作用：
 *   打开某个 section 的绘图解释输入区，并冻结当前锚点和选中文本。
 *
 * 调用场景：
 *   用户点击 section 工具栏里的“绘图解释”按钮时调用。
 */
function openSectionDrawingExplanation(section: ViewerSection): void {
  const selectedText = getSelectedText();
  drawingExplanationComposerBySectionId.value = {
    [section.section_id]: {
      anchor: {
        anchor_type: "section",
        period_id: section.interaction_context.period_id,
        section_id: section.interaction_context.section_id,
      },
      drawingInstructions: "",
      selectedText,
      submitting: false,
      errorMessage: "",
      currentDraftEntryId: null,
    },
  };
}

/**
 * 作用：
 *   关闭某个 section 的绘图解释输入区，不影响已经生成的结果列表。
 *
 * 调用场景：
 *   用户点击收起按钮时调用。
 */
function closeSectionDrawingExplanation(sectionId: string): void {
  drawingExplanationComposerBySectionId.value = {
    ...drawingExplanationComposerBySectionId.value,
    [sectionId]: null,
  };
}

/**
 * 作用：
 *   读取 section 当前的绘图解释输入状态。
 *
 * 调用场景：
 *   section 下方输入区渲染时调用。
 */
function getSectionDrawingExplanationComposer(
  sectionId: string
): DrawingExplanationComposerState | null {
  return drawingExplanationComposerBySectionId.value[sectionId] ?? null;
}

/**
 * 作用：
 *   读取 section 下方已经累积的绘图解释结果列表。
 *
 * 调用场景：
 *   section 下方渲染结果块时调用。
 */
function getSectionDrawingExplanationEntries(sectionId: string): DrawingExplanationEntry[] {
  return drawingExplanationEntriesBySectionId.value[sectionId] ?? [];
}

/**
 * 作用：
 *   在切换材料时清理绘图解释的前端运行时状态。
 *
 * 调用场景：
 *   `loadMaterial()` 成功切换材料后调用。
 */
function resetDrawingExplanationRuntimeState(): void {
  drawingExplanationComposerBySectionId.value = {};
  drawingExplanationEntriesBySectionId.value = {};
}

/**
 * 作用：
 *   把新的绘图解释条目追加到 section 结果列表末尾，保持时间顺序叠加。
 *
 * 调用场景：
 *   首次提交请求时先插入 loading 条目，随后再更新为 success 或 error。
 */
function appendSectionDrawingExplanationEntry(
  sectionId: string,
  entry: DrawingExplanationEntry
): void {
  const currentEntries = drawingExplanationEntriesBySectionId.value[sectionId] ?? [];
  drawingExplanationEntriesBySectionId.value = {
    ...drawingExplanationEntriesBySectionId.value,
    [sectionId]: [...currentEntries, entry],
  };
}

/**
 * 作用：
 *   按 entryId 更新 section 中某条绘图解释结果的状态和内容。
 *
 * 调用场景：
 *   手动策略请求返回成功或失败后调用。
 */
function updateSectionDrawingExplanationEntry(
  sectionId: string,
  entryId: string,
  patch: Partial<DrawingExplanationEntry>
): void {
  drawingExplanationEntriesBySectionId.value = {
    ...drawingExplanationEntriesBySectionId.value,
    [sectionId]: (drawingExplanationEntriesBySectionId.value[sectionId] ?? []).map((entry) =>
      entry.entryId === entryId
        ? {
            ...entry,
            ...patch,
          }
        : entry
    ),
  };
}

/**
 * 作用：
 *   打开 cite/fragment 来源级提问面板，同时保留所属 section 锚点。
 *
 * 调用场景：
 *   MarkdownContent 中的 cite 详情提问按钮触发后调用。
 */
function openCitationQuestion(section: ViewerSection, source: ViewerCitationSource): void {
  isCitationPinnedModalOpen.value = false;
  const selectedText = getSelectedText();
  openQuestionDraft({
    anchor: {
      anchor_type: "fragment",
      period_id: section.interaction_context.period_id,
      section_id: section.interaction_context.section_id,
      cite_id: source.cite_id,
      fragment_source_id: source.cite_id,
    },
    contextExcerpt: buildContextExcerpt(source.full_text || source.preview_text),
    selectedText,
    targetLabel: source.category_label
    ? `${source.category_label} ${source.cite_id}`
      : source.cite_id,
    periodLabel: getSectionPeriodLabel(section),
    sectionLabel: getSectionLabel(section),
  });
}

/**
 * 作用：
 *   从选区工具栏打开 section 提问面板，并冻结用户划线时的选中文本。
 *
 * 调用场景：
 *   用户在正文中划线后点击浮动工具栏的“提问”按钮时调用。
 */
function openSelectionQuestion(): void {
  const toolbarState = selectionQuestionToolbar.value;
  if (!toolbarState) {
    return;
  }
  const section = renderedSections.value.find((item) => item.section_id === toolbarState.sectionId);
  if (!section) {
    closeSelectionQuestionToolbar();
    return;
  }
  const selectedText = toolbarState.selectedText;
  closeSelectionQuestionToolbar();
  openQuestionDraft({
    anchor: {
      anchor_type: "section",
      period_id: section.interaction_context.period_id,
      section_id: section.interaction_context.section_id,
    },
    contextExcerpt: buildContextExcerpt(section.content),
    selectedText,
    targetLabel: getSectionLabel(section),
    periodLabel: getSectionPeriodLabel(section),
    sectionLabel: getSectionLabel(section),
  });
}

/**
 * 作用：
 *   打开某个 section 当前唯一历史会话，并在右侧面板回读完整消息流。
 *
 * 调用场景：
 *   用户点击 section 旁的历史会话入口时调用。
 */
async function openSectionConversation(section: ViewerSection): Promise<void> {
  if (!currentMaterial.value) {
    return;
  }
  questionComposer.value = {
    anchor: {
      anchor_type: "section",
      period_id: section.interaction_context.period_id,
      section_id: section.interaction_context.section_id,
    },
    conversationId: null,
    conversationLoading: true,
    messages: [],
    contextExcerpt: buildContextExcerpt(section.content),
    selectedText: null,
    targetLabel: getSectionLabel(section),
    periodLabel: getSectionPeriodLabel(section),
    sectionLabel: getSectionLabel(section),
  };
  resetQuestionComposerDraft();
  try {
    await refreshQuestionWorkspaceConversations();
    if (!questionComposer.value) {
      return;
    }
    const summary = questionWorkspace.value.conversations.find(
      (item) => item.anchor.section_id === section.section_id
    );
    if (!summary) {
      questionStatusMessage.value = "当前 section 还没有历史会话。";
      return;
    }
    await openQuestionConversation(summary.conversation_id);
  } catch (error) {
    questionStatusMessage.value = error instanceof Error ? error.message : "读取历史会话失败。";
  } finally {
    if (questionComposer.value) {
      questionComposer.value.conversationLoading = false;
    }
  }
}

/**
 * 作用：
 *   从课程级历史栏切换到指定会话，并回读完整消息流。
 *
 * 调用场景：
 *   用户点击工作区左侧栏中的历史 conversation，或兼容入口需要打开最近线程时调用。
 */
async function openQuestionConversation(conversationId: string): Promise<void> {
  if (!currentMaterial.value) {
    return;
  }
  if (questionComposer.value) {
    questionComposer.value.conversationLoading = true;
  }
  questionStatusMessage.value = "";
  try {
    const detail = await fetchQuestionConversationDetail(conversationId);
    hydrateQuestionComposerConversation(detail);
  } catch (error) {
    questionStatusMessage.value = error instanceof Error ? error.message : "读取历史会话失败。";
  } finally {
    if (questionComposer.value) {
      questionComposer.value.conversationLoading = false;
    }
  }
}

/**
 * 作用：
 *   把后端返回的完整会话详情写回当前提问面板状态。
 *
 * 调用场景：
 *   section 历史回读成功后，以及后续可能的刷新会话详情时调用。
 */
function hydrateQuestionComposerConversation(detail: QuestionConversationDetail): void {
  if (!questionComposer.value) {
    return;
  }
  const labels = buildQuestionComposerLabels(detail.anchor);
  questionComposer.value = {
    ...questionComposer.value,
    anchor: detail.anchor,
    conversationId: detail.conversation_id,
    conversationLoading: false,
    messages: [...detail.messages],
    ...labels,
  };
}

/**
 * 作用：
 *   根据历史会话锚点推导工作区顶部上下文标签。
 *
 * 调用场景：
 *   从左侧栏切换历史 conversation 后，需要让右侧线程标题跟随新锚点更新。
 */
function buildQuestionComposerLabels(anchor: SubmitQuestionPayload["anchor"]): Pick<
  QuestionComposerState,
  "targetLabel" | "periodLabel" | "sectionLabel"
> {
  const section = renderedSections.value.find((item) => item.section_id === anchor.section_id);
  if (section) {
    return {
      targetLabel: anchor.cite_id ?? getSectionLabel(section),
      periodLabel: getSectionPeriodLabel(section),
      sectionLabel: getSectionLabel(section),
    };
  }
  return {
    targetLabel: anchor.cite_id ?? anchor.section_id ?? anchor.anchor_type,
    periodLabel: anchor.period_id ?? "当前课程",
    sectionLabel: anchor.section_id ?? "课程级会话",
  };
}

/**
 * 作用：
 *   规范化展示文本，保证 hash 与长度计算在 section / fragment 上使用同一规则。
 *
 * 调用场景：
 *   文本润色请求入队、去重和回退展示前调用。
 */
function normalizeTextPolishingSourceText(sourceText: string): string {
  return sourceText.replace(/\r\n/g, "\n").trim();
}

/**
 * 作用：
 *   用轻量同步 hash 为前端去重和 overlay 状态提供稳定键。
 *
 * 调用场景：
 *   section / fragment 文本润色请求入队前调用。
 */
function buildTextPolishingSourceHash(sourceText: string): string {
  const normalized = normalizeTextPolishingSourceText(sourceText);
  let hash = 2166136261;
  for (let index = 0; index < normalized.length; index += 1) {
    hash ^= normalized.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return `fnv1a-${(hash >>> 0).toString(16)}`;
}

/**
 * 作用：
 *   统计去掉空白后的有效字符数，用于前端隐藏不值得润色的入口。
 *
 * 调用场景：
 *   section / fragment 入口展示和全局模式自动触发前调用。
 */
function countMeaningfulTextLength(sourceText: string): number {
  return normalizeTextPolishingSourceText(sourceText).replace(/\s+/g, "").length;
}

/**
 * 作用：
 *   判断一段文本在当前能力配置下是否值得触发润色。
 *
 * 调用场景：
 *   section / fragment 入口展示、自动调度和局部显示切换前都会调用。
 */
function isTextPolishingEligible(sourceText: string): boolean {
  if (!textPolishingEnabled.value) {
    return false;
  }
  return countMeaningfulTextLength(sourceText) >= textPolishingMinLength.value;
}

/**
 * 作用：
 *   为任意润色目标构造前端去重任务对象。
 *
 * 调用场景：
 *   section / fragment 手动触发和全局模式自动触发都会调用。
 */
function buildTextPolishingTask(
  targetType: TextPolishingTargetType,
  targetId: string,
  sourceText: string
): TextPolishingTask {
  const normalizedSourceText = normalizeTextPolishingSourceText(sourceText);
  const sourceHash = buildTextPolishingSourceHash(normalizedSourceText);
  return {
    key: `${targetType}:${targetId}:${sourceHash}`,
    targetType,
    targetId,
    sourceText: normalizedSourceText,
    sourceHash,
  };
}

/**
 * 作用：
 *   根据 section 生成对应的文本润色任务。
 *
 * 调用场景：
 *   section 按钮点击和全局模式懒加载时调用。
 */
function buildSectionTextPolishingTask(section: ViewerSection): TextPolishingTask {
  return buildTextPolishingTask(
    "section",
    section.section_id,
    section.content_with_cite || section.content
  );
}

/**
 * 作用：
 *   判断某个 section 的可见正文是否达到最小润色阈值。
 *
 * 调用场景：
 *   section 按钮展示和全局模式懒加载触发前调用。
 */
function isSectionTextPolishingEligible(section: ViewerSection): boolean {
  return isTextPolishingEligible(section.content);
}

/**
 * 作用：
 *   根据 cite 来源生成 fragment 文本润色任务。
 *
 * 调用场景：
 *   cite pinned modal 点击润色或全局模式下打开来源时调用。
 */
function buildCitationTextPolishingTask(source: ViewerCitationSource): TextPolishingTask {
  return buildTextPolishingTask(
    "fragment",
    source.cite_id,
    source.full_text || source.preview_text
  );
}

/**
 * 作用：
 *   根据当前 period 生成摘要润色任务，复用统一的去重和 overlay 键规则。
 *
 * 调用场景：
 *   Period Summary 自动润色和局部显示切换都会调用。
 */
function buildPeriodSummaryTextPolishingTask(period: ViewerPeriod): TextPolishingTask {
  return buildTextPolishingTask("period_summary", period.period_id, period.period_summary);
}

/**
 * 作用：
 *   读取某个 section 当前的 overlay 润色状态。
 *
 * 调用场景：
 *   section 正文渲染、按钮文案和错误提示都通过这里读取。
 */
function getSectionTextPolishingState(section: ViewerSection): TextPolishingOverlayState | null {
  const task = buildSectionTextPolishingTask(section);
  return textPolishingStateByKey.value[task.key] ?? null;
}

/**
 * 作用：
 *   读取当前 active period 的摘要润色状态，供右侧摘要卡复用。
 *
 * 调用场景：
 *   Period Summary 卡片渲染文案、按钮和错误提示时调用。
 */
function getActivePeriodSummaryTextPolishingState(): TextPolishingOverlayState | null {
  if (!activePeriod.value?.period_summary) {
    return null;
  }
  const task = buildPeriodSummaryTextPolishingTask(activePeriod.value);
  return textPolishingStateByKey.value[task.key] ?? null;
}

/**
 * 作用：
 *   为一组 cite 来源建立按 `cite_id` 索引的润色状态查找表。
 *
 * 调用场景：
 *   `MarkdownContent` pinned cite modal 读取当前 active source 的润色状态。
 */
function buildCitationTextPolishingStateLookup(
  sources: ViewerCitationSource[]
): Record<string, TextPolishingOverlayState | undefined> {
  return Object.fromEntries(
    sources.map((source) => {
      const task = buildCitationTextPolishingTask(source);
      return [source.cite_id, textPolishingStateByKey.value[task.key]];
    })
  );
}

/**
 * 作用：
 *   返回 section 当前应该展示的正文内容，优先使用已切换到润色版的 overlay 文本。
 *
 * 调用场景：
 *   section 卡片中的 `MarkdownContent` 渲染前调用。
 */
function getSectionDisplayContent(section: ViewerSection): string {
  const polishingState = getSectionTextPolishingState(section);
  if (
    polishingState?.status === "success" &&
    polishingState.showPolished &&
    polishingState.polishedText?.trim()
  ) {
    return polishingState.polishedText;
  }
  return section.content;
}

/**
 * 作用：
 *   返回当前 period 摘要应展示的文本，优先使用已切换到润色版的 overlay 结果。
 *
 * 调用场景：
 *   右侧 Period Summary 卡片正文渲染前调用。
 */
function getActivePeriodSummaryDisplayText(): string {
  if (!activePeriod.value) {
    return "";
  }
  const polishingState = getActivePeriodSummaryTextPolishingState();
  if (
    polishingState?.status === "success" &&
    polishingState.showPolished &&
    polishingState.polishedText?.trim()
  ) {
    return polishingState.polishedText;
  }
  return activePeriod.value.period_summary;
}

/**
 * 作用：
 *   返回 section 当前应该用于 Markdown 渲染的带 cite 文本。
 *
 * 调用场景：
 *   section 卡片中的 `MarkdownContent` 读取内容时调用。
 */
function getSectionDisplayContentWithCite(section: ViewerSection): string | null {
  const polishingState = getSectionTextPolishingState(section);
  if (
    polishingState?.status === "success" &&
    polishingState.showPolished &&
    polishingState.polishedText?.trim()
  ) {
    return polishingState.polishedText;
  }
  return section.content_with_cite ?? null;
}

/**
 * 作用：
 *   判断 section 是否有可展示的原始字幕解释。
 *
 * 调用场景：
 *   section 正文下方来源框渲染前调用，兼容历史 DTO 缺少新字段的情况。
 */
function hasSectionSubtitleSources(section: ViewerSection): boolean {
  return (section.section_subtitles ?? []).length > 0;
}

/**
 * 作用：
 *   生成 section 局部显示切换按钮文案，只在已有润色结果时使用。
 *
 * 调用场景：
 *   section 级原文 / 润色版切换按钮渲染时调用。
 */
function getSectionTextPolishingButtonLabel(section: ViewerSection): string {
  const polishingState = getSectionTextPolishingState(section);
  if (polishingState?.status === "success") {
    return polishingState.showPolished ? "看原文" : "看润色版";
  }
  return "看润色版";
}

/**
 * 作用：
 *   判断某个 section 当前是否已经具备局部显示切换能力。
 *
 * 调用场景：
 *   section 工具条渲染原文 / 润色版切换按钮前调用。
 */
function canToggleSectionTextPolishingDisplay(section: ViewerSection): boolean {
  return getSectionTextPolishingState(section)?.status === "success";
}

/**
 * 作用：
 *   判断当前 active period 的摘要是否已经具备原文 / 润色版切换能力。
 *
 * 调用场景：
 *   Period Summary 卡片渲染切换按钮前调用。
 */
function canToggleActivePeriodSummaryTextPolishingDisplay(): boolean {
  return getActivePeriodSummaryTextPolishingState()?.status === "success";
}

/**
 * 作用：
 *   返回 section 当前可选展示的润色失败提示。
 *
 * 调用场景：
 *   section 卡片在保留原文时显示轻量回退说明。
 */
function getSectionTextPolishingErrorMessage(section: ViewerSection): string {
  const polishingState = getSectionTextPolishingState(section);
  if (polishingState?.status !== "error") {
    return "";
  }
  return polishingState.errorMessage || "润色失败，已保留原文。";
}

/**
 * 作用：
 *   生成当前 active period 摘要的局部显示切换按钮文案。
 *
 * 调用场景：
 *   Period Summary 卡片中的原文 / 润色版按钮渲染时调用。
 */
function getActivePeriodSummaryTextPolishingButtonLabel(): string {
  const polishingState = getActivePeriodSummaryTextPolishingState();
  if (polishingState?.status === "success") {
    return polishingState.showPolished ? "看原文" : "看润色版";
  }
  return "看润色版";
}

/**
 * 作用：
 *   返回当前 active period 摘要可选展示的润色失败提示。
 *
 * 调用场景：
 *   Period Summary 卡片需要在失败时保留原文并提示回退原因时调用。
 */
function getActivePeriodSummaryTextPolishingErrorMessage(): string {
  const polishingState = getActivePeriodSummaryTextPolishingState();
  if (polishingState?.status !== "error") {
    return "";
  }
  return polishingState.errorMessage || "润色失败，已保留原文。";
}

/**
 * 作用：
 *   以不可变方式更新某个 target 的 overlay 润色状态。
 *
 * 调用场景：
 *   任务入队、完成、失败和用户切换原文/润色版时调用。
 */
function setTextPolishingState(
  key: string,
  nextState: TextPolishingOverlayState
): void {
  textPolishingStateByKey.value = {
    ...textPolishingStateByKey.value,
    [key]: nextState,
  };
}

/**
 * 作用：
 *   清理当前材料上下文下的润色队列、可见性和 overlay 状态，避免写回原始 material。
 *
 * 调用场景：
 *   切换材料时调用。
 */
function resetTextPolishingRuntimeState(): void {
  textPolishingStateByKey.value = {};
  visibleSectionIds.value = {};
  textPolishingTaskQueue.splice(0, textPolishingTaskQueue.length);
  queuedTextPolishingKeys.clear();
  inflightTextPolishingKeys.clear();
  activeTextPolishingRequests = 0;
}

/**
 * 作用：
 *   将文本润色任务加入带去重和并发控制的队列。
 *
 * 调用场景：
 *   section 进入视口、cite 详情打开或自动润色重新开启后调用。
 */
function ensureTextPolishingTask(task: TextPolishingTask): void {
  if (!isTextPolishingEligible(task.sourceText)) {
    return;
  }
  const existingState = textPolishingStateByKey.value[task.key];
  if (existingState?.status === "success" || existingState?.status === "error") {
    return;
  }
  if (inflightTextPolishingKeys.has(task.key) || queuedTextPolishingKeys.has(task.key)) {
    return;
  }
  setTextPolishingState(task.key, {
    targetType: task.targetType,
    targetId: task.targetId,
    sourceHash: task.sourceHash,
    status: "loading",
    polishedText: existingState?.polishedText ?? null,
    errorMessage: null,
    cacheHit: existingState?.cacheHit ?? false,
    showPolished: false,
  });
  textPolishingTaskQueue.push(task);
  queuedTextPolishingKeys.add(task.key);
  void processTextPolishingQueue();
}

/**
 * 作用：
 *   在已有成功润色结果时切换当前目标显示原文还是润色版。
 *
 * 调用场景：
 *   用户点击 section 或 cite 来源详情中的局部显示切换按钮时调用。
 */
function toggleTextPolishingDisplay(task: TextPolishingTask): void {
  const existingState = textPolishingStateByKey.value[task.key];
  if (existingState?.status !== "success") {
    return;
  }
  setTextPolishingState(task.key, {
    ...existingState,
    showPolished: !existingState.showPolished,
  });
}

/**
 * 作用：
 *   在达到并发上限前不断消费润色任务队列。
 *
 * 调用场景：
 *   新任务入队或已有任务完成后调用。
 */
async function processTextPolishingQueue(): Promise<void> {
  while (
    activeTextPolishingRequests < maxConcurrentTextPolishingRequests &&
    textPolishingTaskQueue.length > 0
  ) {
    const task = textPolishingTaskQueue.shift();
    if (!task) {
      return;
    }
    queuedTextPolishingKeys.delete(task.key);
    void runTextPolishingTask(task);
  }
}

/**
 * 作用：
 *   执行单条文本润色请求，并把响应映射回本地 overlay 状态。
 *
 * 调用场景：
 *   `processTextPolishingQueue()` 消费队列时调用。
 */
async function runTextPolishingTask(task: TextPolishingTask): Promise<void> {
  activeTextPolishingRequests += 1;
  inflightTextPolishingKeys.add(task.key);
  try {
    const response = await requestTextPolishing({
      target_type: task.targetType,
      target_id: task.targetId,
      source_text: task.sourceText,
      source_hash: task.sourceHash,
    });
    applyTextPolishingResponse(task, response);
  } catch (error) {
    setTextPolishingState(task.key, {
      targetType: task.targetType,
      targetId: task.targetId,
      sourceHash: task.sourceHash,
      status: "error",
      polishedText: null,
      errorMessage: error instanceof Error ? error.message : "润色失败，已保留原文。",
      cacheHit: false,
      showPolished: false,
    });
  } finally {
    activeTextPolishingRequests -= 1;
    inflightTextPolishingKeys.delete(task.key);
    await processTextPolishingQueue();
  }
}

/**
 * 作用：
 *   把后端润色响应转换成前端 overlay 状态，保持原始 material 不可变。
 *
 * 调用场景：
 *   单条请求完成后调用。
 */
function applyTextPolishingResponse(
  task: TextPolishingTask,
  response: ViewerTextPolishingResponse
): void {
  if (response.status === "success" && response.polished_text?.trim()) {
    setTextPolishingState(task.key, {
      targetType: task.targetType,
      targetId: task.targetId,
      sourceHash: task.sourceHash,
      status: "success",
      polishedText: response.polished_text,
      errorMessage: null,
      cacheHit: response.cache_hit,
      showPolished: true,
    });
    return;
  }
  setTextPolishingState(task.key, {
    targetType: task.targetType,
    targetId: task.targetId,
    sourceHash: task.sourceHash,
    status: "error",
    polishedText: null,
    errorMessage: response.error_message || "润色失败，已保留原文。",
    cacheHit: false,
    showPolished: false,
  });
}

/**
 * 作用：
 *   处理用户点击 section 的原文 / 润色版显示切换。
 *
 * 调用场景：
 *   section 卡片中的局部显示切换按钮点击时调用。
 */
function handleSectionTextPolishingAction(section: ViewerSection): void {
  toggleTextPolishingDisplay(buildSectionTextPolishingTask(section));
}

/**
 * 作用：
 *   处理用户点击 Period Summary 的原文 / 润色版显示切换。
 *
 * 调用场景：
 *   右侧摘要卡的局部切换按钮点击时调用。
 */
function handleActivePeriodSummaryTextPolishingAction(): void {
  if (!activePeriod.value) {
    return;
  }
  toggleTextPolishingDisplay(buildPeriodSummaryTextPolishingTask(activePeriod.value));
}

/**
 * 作用：
 *   处理 cite 来源详情中的原文 / 润色版显示切换。
 *
 * 调用场景：
 *   `MarkdownContent` pinned cite modal 中点击局部显示切换按钮时调用。
 */
function handleCitationTextPolishingAction(source: ViewerCitationSource): void {
  toggleTextPolishingDisplay(buildCitationTextPolishingTask(source));
}

/**
 * 作用：
 *   处理 cite 来源详情的自动润色 ensure 请求。
 *
 * 调用场景：
 *   `MarkdownContent` pinned cite modal 打开或重新开启自动润色时调用。
 */
function handleCitationTextPolishingEnsure(source: ViewerCitationSource): void {
  ensureTextPolishingTask(buildCitationTextPolishingTask(source));
}

/**
 * 作用：
 *   在自动润色开启时，对刚打开的 cite 来源按需懒加载润色。
 *
 * 调用场景：
 *   `MarkdownContent` pinned cite modal 首次打开时调用。
 */
function handleCitationOpened(source: ViewerCitationSource): void {
  isCitationPinnedModalOpen.value = true;
  closeSelectionQuestionToolbar(false);
  if (!autoTextPolishingEnabled.value) {
    return;
  }
  handleCitationTextPolishingEnsure(source);
}

/**
 * 作用：
 *   切换当前页面会话级的自动润色开关。
 *
 * 调用场景：
 *   顶部工具条中的自动润色按钮点击时调用。
 */
function toggleGlobalTextPolishingMode(): void {
  autoTextPolishingEnabled.value = !autoTextPolishingEnabled.value;
  if (autoTextPolishingEnabled.value) {
    scheduleVisibleSectionTextPolishing();
  }
}

/**
 * 作用：
 *   为当前视野内的 section 触发懒加载润色请求。
 *
 * 调用场景：
 *   开启自动润色、切换材料或 section 进入视野后调用。
 */
function scheduleVisibleSectionTextPolishing(): void {
  if (!autoTextPolishingEnabled.value) {
    return;
  }
  for (const section of renderedSections.value) {
    if (!visibleSectionIds.value[section.section_id]) {
      continue;
    }
    if (!isSectionTextPolishingEligible(section)) {
      continue;
    }
    ensureTextPolishingTask(buildSectionTextPolishingTask(section));
  }
}

/**
 * 作用：
 *   在自动润色开启时，为当前 active period 的摘要按需触发一次润色检查。
 *
 * 调用场景：
 *   初次载入材料、切换 period 或重新开启自动润色时调用。
 */
function scheduleActivePeriodSummaryTextPolishing(): void {
  if (!autoTextPolishingEnabled.value || !activePeriod.value?.period_summary) {
    return;
  }
  if (!isTextPolishingEligible(activePeriod.value.period_summary)) {
    return;
  }
  ensureTextPolishingTask(buildPeriodSummaryTextPolishingTask(activePeriod.value));
}

/**
 * 作用：
 *   更新单个 section 的可见性状态，并在需要时触发自动润色 ensure。
 *
 * 调用场景：
 *   IntersectionObserver 回调和无观察器环境的回退逻辑都会调用。
 */
function setSectionVisibility(sectionId: string, isVisible: boolean): void {
  if (visibleSectionIds.value[sectionId] === isVisible) {
    return;
  }
  visibleSectionIds.value = {
    ...visibleSectionIds.value,
    [sectionId]: isVisible,
  };
  if (!isVisible || !autoTextPolishingEnabled.value) {
    return;
  }
  const section = renderedSections.value.find((item) => item.section_id === sectionId);
  if (section && isSectionTextPolishingEligible(section)) {
    ensureTextPolishingTask(buildSectionTextPolishingTask(section));
  }
}

/**
 * 作用：
 *   注册每个 section 卡片的 DOM 引用，用于视口可见性观察。
 *
 * 调用场景：
 *   section 模板渲染时通过 `ref` 绑定。
 */
function bindSectionCardElement(sectionId: string, element: Element | null): void {
  const sectionElement = element instanceof HTMLElement ? element : null;
  const previousElement = sectionCardElementMap.get(sectionId);
  if (previousElement === sectionElement) {
    return;
  }
  if (previousElement && sectionVisibilityObserver) {
    sectionVisibilityObserver.unobserve(previousElement);
  }
  if (!sectionElement) {
    sectionCardElementMap.delete(sectionId);
    return;
  }
  sectionCardElementMap.set(sectionId, sectionElement);
  if (sectionVisibilityObserver) {
    sectionVisibilityObserver.observe(sectionElement);
    return;
  }
  setSectionVisibility(sectionId, true);
}

/**
 * 作用：
 *   处理全局鼠标按下事件，负责收起选区工具栏。
 *
 * 调用场景：
 *   组件挂载后注册，用户点击正文其他位置时触发。
 */
function handleGlobalMouseDown(event: MouseEvent): void {
  const target = event.target;
  if (!(target instanceof Node)) {
    return;
  }
  const targetElement = target instanceof HTMLElement ? target : target.parentElement;
  if (targetElement?.closest("[data-selection-question-toolbar='true']")) {
    return;
  }
  if (targetElement?.closest("[data-floating-question-panel='true']")) {
    return;
  }
  isCitationPinnedModalOpen.value = Boolean(document.querySelector(".inline-cite-modal-overlay"));
  if (selectionQuestionToolbar.value) {
    closeSelectionQuestionToolbar(false);
  }
}

/**
 * 作用：
 *   处理全局键盘快捷键，Esc 可关闭当前选区工具栏或提问浮层。
 *
 * 调用场景：
 *   组件挂载后注册为全局 keydown 监听器。
 */
function handleGlobalKeyDown(event: KeyboardEvent): void {
  if (event.key !== "Escape") {
    return;
  }
  if (previewingSlide.value) {
    closeSlidePreview();
    return;
  }
  if (selectionQuestionToolbar.value) {
    closeSelectionQuestionToolbar();
    return;
  }
  if (questionComposer.value) {
    closeQuestionComposer();
  }
}

/**
 * 作用：
 *   关闭轻量提问面板并清理本次状态。
 *
 * 调用场景：
 *   用户取消提问或切换材料时调用。
 */
function closeQuestionComposer(): void {
  questionComposer.value = null;
  questionWorkspace.value = {
    conversations: [],
    loading: false,
    errorMessage: "",
  };
  questionSubmitting.value = false;
  questionStatusMessage.value = "";
}

/**
 * 作用：
 *   提交某个 section 的绘图解释请求，并把状态回写到 section 下方的结果列表。
 *
 * 调用场景：
 *   绘图解释输入区点击提交按钮，或失败结果点击重试按钮时调用。
 */
async function submitSectionDrawingExplanation(section: ViewerSection): Promise<void> {
  if (!currentMaterial.value) {
    return;
  }
  const composer = getSectionDrawingExplanationComposer(section.section_id);
  if (!composer) {
    return;
  }
  const trimmedInstructions = composer.drawingInstructions.trim();
  if (!trimmedInstructions) {
    drawingExplanationComposerBySectionId.value = {
      ...drawingExplanationComposerBySectionId.value,
      [section.section_id]: {
        ...composer,
        errorMessage: "请输入绘制说明。",
      },
    };
    return;
  }
  const entryId = `drawing:${section.section_id}:${Date.now()}:${Math.random().toString(16).slice(2, 8)}`;
  drawingExplanationComposerBySectionId.value = {
    ...drawingExplanationComposerBySectionId.value,
    [section.section_id]: {
      ...composer,
      drawingInstructions: trimmedInstructions,
      submitting: true,
      errorMessage: "",
      currentDraftEntryId: entryId,
    },
  };
  appendSectionDrawingExplanationEntry(section.section_id, {
    entryId,
    status: "loading",
    drawingInstructions: trimmedInstructions,
    selectedText: composer.selectedText,
    cacheHit: false,
    result: null,
    errorMessage: null,
    createdAt: new Date().toISOString(),
  });
  try {
    const response = await invokeManualStrategy({
      material_key: currentMaterial.value.material_key,
      material_fingerprint: currentMaterial.value.material_fingerprint,
      strategy_name: "drawing_explanation",
      anchor: composer.anchor,
      selected_text: composer.selectedText,
      drawing_instructions: trimmedInstructions,
    });
    updateSectionDrawingExplanationEntry(section.section_id, entryId, {
      status: "success",
      cacheHit: response.cache_hit,
      result: response.result ?? null,
      errorMessage: null,
    });
    drawingExplanationComposerBySectionId.value = {
      ...drawingExplanationComposerBySectionId.value,
      [section.section_id]: {
        ...composer,
        drawingInstructions: "",
        submitting: false,
        errorMessage: "",
        currentDraftEntryId: null,
      },
    };
  } catch (error) {
    const message = error instanceof Error ? error.message : "绘图解释失败。";
    updateSectionDrawingExplanationEntry(section.section_id, entryId, {
      status: "error",
      cacheHit: false,
      result: null,
      errorMessage: message,
    });
    drawingExplanationComposerBySectionId.value = {
      ...drawingExplanationComposerBySectionId.value,
      [section.section_id]: {
        ...composer,
        drawingInstructions: trimmedInstructions,
        submitting: false,
        errorMessage: message,
        currentDraftEntryId: null,
      },
    };
  }
}

/**
 * 作用：
 *   复用失败条目的参数重新发起一次绘图解释请求。
 *
 * 调用场景：
 *   section 下方某条 error 结果点击“重试”时调用。
 */
async function retrySectionDrawingExplanation(
  section: ViewerSection,
  entry: DrawingExplanationEntry
): Promise<void> {
  drawingExplanationComposerBySectionId.value = {
    ...drawingExplanationComposerBySectionId.value,
    [section.section_id]: {
      anchor: {
        anchor_type: "section",
        period_id: section.interaction_context.period_id,
        section_id: section.interaction_context.section_id,
      },
      drawingInstructions: entry.drawingInstructions,
      selectedText: entry.selectedText,
      submitting: false,
      errorMessage: "",
      currentDraftEntryId: null,
    },
  };
  await submitSectionDrawingExplanation(section);
}

/**
 * 作用：
 *   使用项目统一 Markdown 渲染链生成 deep-chat 可接收的 HTML 消息。
 *
 * 关键输入输出：
 *   输入为 assistant Markdown 文本；输出为包裹了聊天专用 class 的安全 HTML 字符串。
 *
 * 调用场景：
 *   deep-chat 历史消息和流式 assistant 响应都通过这里绕开 deep-chat 内置 Markdown 渲染。
 */
function renderQuestionAnswerHtml(content: string): string {
  return `<div class="question-chat-markdown">${renderMarkdownWithProtectedMath(content)}</div>`;
}

/**
 * 作用：
 *   在 deep-chat shadow DOM 中寻找我们注入的 Markdown HTML，并触发 MathJax 排版。
 *
 * 调用场景：
 *   assistant HTML 流式更新、历史会话切换和最终 done 事件后调用。
 */
async function typesetQuestionDeepChatMessages(): Promise<void> {
  await nextTick();
  const shadowRoot = questionDeepChatElement.value?.shadowRoot;
  if (!shadowRoot) {
    return;
  }
  const markdownElements = Array.from(
    shadowRoot.querySelectorAll<HTMLElement>(".question-chat-markdown")
  );
  await Promise.all(markdownElements.map((element) => typesetElement(element)));
}

/**
 * 作用：
 *   合并高频流式增量中的 MathJax 排版请求，避免每个 token 都触发完整重排。
 *
 * 调用场景：
 *   deep-chat 收到 assistant HTML 增量，或历史消息数组切换后调用。
 */
function scheduleQuestionDeepChatTypeset(): void {
  if (questionDeepChatTypesetTimer) {
    window.clearTimeout(questionDeepChatTypesetTimer);
  }
  questionDeepChatTypesetTimer = window.setTimeout(() => {
    questionDeepChatTypesetTimer = null;
    void typesetQuestionDeepChatMessages();
  }, 120);
}

/**
 * 作用：
 *   立即执行并清理挂起的聊天公式排版任务。
 *
 * 调用场景：
 *   deep-chat 收到 done 事件后调用，确保最终回答中的公式完成渲染。
 */
async function flushQuestionDeepChatTypeset(): Promise<void> {
  if (questionDeepChatTypesetTimer) {
    window.clearTimeout(questionDeepChatTypesetTimer);
    questionDeepChatTypesetTimer = null;
  }
  await typesetQuestionDeepChatMessages();
}

/**
 * 作用：
 *   从 deep-chat handler 入参中提取用户输入文本。
 *
 * 关键输入输出：
 *   输入为 deep-chat 的原始 body；输出为去空白后的问题文本。
 *
 * 调用场景：
 *   自定义 connect.handler 接收 deep-chat 提交事件时调用。
 */
function extractDeepChatQuestionText(body: unknown): string {
  if (body && typeof body === "object" && "messages" in body && Array.isArray(body.messages)) {
    const lastUserMessage = [...body.messages]
      .reverse()
      .find(
        (message) =>
          message &&
          typeof message === "object" &&
          "role" in message &&
          message.role === "user" &&
          "text" in message &&
          typeof message.text === "string"
      );
    if (
      lastUserMessage &&
      typeof lastUserMessage === "object" &&
      "text" in lastUserMessage &&
      typeof lastUserMessage.text === "string"
    ) {
      return lastUserMessage.text.trim();
    }
  }
  if (body && typeof body === "object" && "text" in body && typeof body.text === "string") {
    return body.text.trim();
  }
  const candidate =
    body &&
    typeof body === "object" &&
    "body" in body &&
    body.body &&
    typeof body.body === "object" &&
    "text" in body.body
      ? body.body.text
      : null;
  return typeof candidate === "string" ? candidate.trim() : "";
}

/**
 * 作用：
 *   把 deep-chat 提交转成后端流式提问请求，并把增量回复推回聊天壳。
 *
 * 调用场景：
 *   deep-chat `connect.handler` 在用户发送消息后调用。
 */
async function handleDeepChatQuestion(body: unknown, signals: DeepChatSignals): Promise<void> {
  if (!currentMaterial.value || !questionComposer.value) {
    return;
  }
  const trimmedQuestion = extractDeepChatQuestionText(body);
  if (!trimmedQuestion) {
    await signals.onResponse({ error: "请输入问题。" });
    return;
  }
  questionSubmitting.value = true;
  questionStatusMessage.value = "";
  let finalEvent: Extract<QuestionChatStreamEvent, { type: "done" }> | null = null;
  let receivedAnswerText = "";
  try {
    for await (const event of streamQuestionChat({
      material_key: currentMaterial.value.material_key,
      question_text: trimmedQuestion,
      conversation_id: questionComposer.value.conversationId,
      anchor: questionComposer.value.anchor,
      selected_text: questionComposer.value.selectedText,
      context_excerpt: questionComposer.value.contextExcerpt,
    })) {
      if (event.type === "delta") {
        receivedAnswerText += event.text;
        await signals.onResponse({
          html: renderQuestionAnswerHtml(receivedAnswerText),
          overwrite: true,
        });
        scheduleQuestionDeepChatTypeset();
      } else if (event.type === "done") {
        finalEvent = event;
        questionStatusMessage.value = "已提交";
        appendDeepChatQuestionMessages(trimmedQuestion, event);
        await flushQuestionDeepChatTypeset();
      } else if (event.type === "error") {
        questionStatusMessage.value = event.error_message || "解答失败。";
        await signals.onResponse({ error: questionStatusMessage.value });
      }
    }
    if (!finalEvent && !receivedAnswerText) {
      questionStatusMessage.value = "未收到回答。";
    }
  } catch (error) {
    questionStatusMessage.value = error instanceof Error ? error.message : "提交失败。";
    await signals.onResponse({ error: questionStatusMessage.value });
  } finally {
    questionSubmitting.value = false;
  }
}

/**
 * 作用：
 *   在流式回答完成后，用后端最终元数据更新本地消息流。
 *
 * 调用场景：
 *   deep-chat handler 收到 done 事件后调用，便于历史入口和测试环境立即看到定稿消息。
 */
function appendDeepChatQuestionMessages(
  submittedQuestion: string,
  event: Extract<QuestionChatStreamEvent, { type: "done" }>
): void {
  if (!questionComposer.value) {
    return;
  }
  const now = new Date().toISOString();
  const nextUserMessageOrder = questionComposer.value.messages.length + 1;
  questionComposer.value = {
    ...questionComposer.value,
    conversationId: event.conversation_id,
    messages: [
      ...questionComposer.value.messages,
      {
        message_id: `local-user:${event.question_id}`,
        question_id: event.question_id,
        role: "user",
        message_order: nextUserMessageOrder,
        content: submittedQuestion,
        created_at: now,
      },
      {
        message_id: `local-assistant:${event.question_id}`,
        question_id: event.question_id,
        answer_id: null,
        role: "assistant",
        message_order: nextUserMessageOrder + 1,
        content: event.content,
        answer_status: event.answer_status,
        created_at: now,
      },
    ],
  };
  void refreshQuestionWorkspaceConversations();
}

/**
 * 作用：
 *   关闭当前 slide 预览层，恢复普通阅读视图。
 *
 * 调用场景：
 *   用户点击遮罩、关闭按钮或按下 Escape 时调用。
 */
function closeSlidePreview(): void {
  previewingSlide.value = null;
  lastInlinePptPreviewTrigger.value?.focus();
  lastInlinePptPreviewTrigger.value = null;
}

/**
 * 作用：
 *   按统一优先级解析 slide 应展示的正文，避免侧栏与预览弹层出现不同的文本来源。
 *
 * 关键输入输出：
 *   输入为单个 `ViewerSlide`；输出为优先使用 `vlm_summary`、回退到 `extracted_text` 的展示文本。
 *
 * 调用场景：
 *   Slides 侧栏卡片和 slide 预览弹层都通过这里选择最终显示内容。
 */
function getSlideDisplayText(slide: ViewerSlide): string {
  return slide.vlm_summary || slide.extracted_text || "暂无摘要";
}

/**
 * 作用：
 *   切换左侧 Materials 面板的折叠状态，给正文区域腾出更多宽度。
 *
 * 调用场景：
 *   用户点击左上角面板开关时调用。
 */
function toggleMaterialsPanel(): void {
  isMaterialsPanelCollapsed.value = !isMaterialsPanelCollapsed.value;
}

/**
 * 作用：
 *   切换单个课程组的折叠状态。
 *
 * 关键输入输出：
 *   输入为课程分组 id；输出为更新后的课程组折叠状态。
 *
 * 调用场景：
 *   用户在 Materials 区点击课程组标题时调用。
 */
function toggleMaterialCourseGroup(courseId: string): void {
  collapsedMaterialCourseIds.value = {
    ...collapsedMaterialCourseIds.value,
    [courseId]: !collapsedMaterialCourseIds.value[courseId],
  };
}

/**
 * 作用：
 *   判断指定课程组是否处于折叠状态。
 *
 * 调用场景：
 *   Materials 区渲染课程组内材料入口前调用。
 */
function isMaterialCourseCollapsed(courseId: string): boolean {
  return Boolean(collapsedMaterialCourseIds.value[courseId]);
}

/**
 * 作用：
 *   展开指定材料所属课程组，确保当前 active 材料始终可见。
 *
 * 关键输入输出：
 *   输入为材料 key；输出为必要时更新后的课程组折叠状态。
 *
 * 调用场景：
 *   页面首次加载材料或用户切换材料后调用。
 */
function expandMaterialCourseForKey(materialKey: string): void {
  const matchedMaterial = materials.value.find((material) => material.key === materialKey);
  if (!matchedMaterial || !collapsedMaterialCourseIds.value[matchedMaterial.course_id]) {
    return;
  }
  const nextState = { ...collapsedMaterialCourseIds.value };
  delete nextState[matchedMaterial.course_id];
  collapsedMaterialCourseIds.value = nextState;
}

/**
 * 作用：
 *   生成用于测试定位的稳定 id 片段，兼容 material key 中的斜杠等字符。
 *
 * 调用场景：
 *   Materials 区给课程组和材料按钮写入 `data-testid` 时调用。
 */
function toTestIdSegment(value: string): string {
  return value.replace(/[^A-Za-z0-9_-]+/g, "_");
}

/**
 * 作用：
 *   把课次 order 格式化为短标签；缺失 order 时保持为空。
 *
 * 调用场景：
 *   材料按钮需要显示课次序号时调用，避免空 order 显示“未排序”。
 */
function formatLessonOrder(material: ViewerMaterialSummary): string | null {
  if (material.lesson_order === null || material.lesson_order === undefined) {
    return null;
  }
  return String(material.lesson_order).padStart(2, "0");
}

/**
 * 作用：
 *   把后端返回的字符串列表整理成紧凑的调试展示文本。
 *
 * 关键输入输出：
 *   输入为来源标签或策略名列表；输出为适合界面显示的单行文本。
 *
 * 调用场景：
 *   section 调试标签需要展示聚合 provenance 时调用。
 */
function joinDebugValues(values: string[]): string {
  return values.length > 0 ? values.join(", ") : "none";
}

/**
 * 作用：
 *   把字幕秒级时间戳格式化为短时间范围。
 *
 * 关键输入输出：
 *   输入为开始和结束秒数；输出为 `mm:ss - mm:ss` 文案。
 *
 * 调用场景：
 *   section 级字幕来源框逐条展示字幕时调用。
 */
function formatSubtitleTimeRange(startTs: number, endTs: number): string {
  return `${formatSubtitleTimestamp(startTs)} - ${formatSubtitleTimestamp(endTs)}`;
}

/**
 * 作用：
 *   把单个秒级时间戳格式化为分钟秒。
 *
 * 调用场景：
 *   `formatSubtitleTimeRange()` 需要稳定处理异常时间值时调用。
 */
function formatSubtitleTimestamp(value: number): string {
  if (!Number.isFinite(value)) {
    return "00:00";
  }
  const totalSeconds = Math.max(0, Math.round(value));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes.toString().padStart(2, "0")}:${seconds.toString().padStart(2, "0")}`;
}

/**
 * 作用：
 *   把秒数格式化成便于阅读的中文时长文本，兼顾分钟和秒的展示。
 *
 * 关键输入输出：
 *   输入为可能为空的秒数；输出为适合 metadata 卡片展示的短文本。
 *
 * 调用场景：
 *   右侧课程级 Period Metadata 卡片展示真实时长和预测用时时调用。
 */
function formatDurationSeconds(value?: number | null): string {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "暂无";
  }
  const roundedSeconds = Math.max(0, Math.round(value));
  const hours = Math.floor(roundedSeconds / 3600);
  const minutes = Math.floor((roundedSeconds % 3600) / 60);
  const seconds = roundedSeconds % 60;
  if (hours > 0) {
    return `${hours}小时${minutes}分${seconds}秒`;
  }
  if (minutes > 0) {
    return `${minutes}分${seconds.toString().padStart(2, "0")}秒`;
  }
  return `${seconds}秒`;
}

/**
 * 作用：
 *   把当前 period 的输出文本单位数转换成对用户友好的展示文本。
 *
 * 关键输入输出：
 *   输入为可能为空的文本单位数；输出为 metadata 卡片中的展示字符串。
 *
 * 调用场景：
 *   右侧 Period Metadata 卡片展示“输出字数”时调用。
 */
function formatTextUnitCount(value?: number | null): string {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "暂无";
  }
  return `${Math.max(0, Math.round(value))}`;
}

/**
 * 作用：
 *   规范化用户输入的正文字号，避免输入为空、非数字或极端值时破坏阅读布局。
 *
 * 关键输入输出：
 *   输入为任意来源的字号值；输出为限制在 12 到 28 之间的整数像素值。
 *
 * 调用场景：
 *   初始化读取 localStorage、表单输入更新和持久化前都会调用。
 */
function normalizeReaderFontSize(value: unknown): number {
  if (value === "small") {
    return 15;
  }
  if (value === "medium") {
    return 16;
  }
  if (value === "large") {
    return 18;
  }
  const numericValue = Number(value);
  if (!Number.isFinite(numericValue)) {
    return 16;
  }
  return Math.min(28, Math.max(12, Math.round(numericValue)));
}

/**
 * 作用：
 *   统一设置当前生效的正文字号，并同步输入框展示与本地持久化数据。
 *
 * 关键输入输出：
 *   输入为任意来源的字号值；输出通过响应式状态更新当前字号及输入框文本。
 *
 * 调用场景：
 *   初始化恢复字号、用户确认输入以及其他需要程序化修改字号时调用。
 */
function applyReaderFontSize(value: unknown): void {
  const normalizedValue = normalizeReaderFontSize(value);
  readerFontSizePx.value = normalizedValue;
  readerFontSizeInput.value = String(normalizedValue);
  window.localStorage.setItem("viewer-reader-font-size", String(normalizedValue));
}

/**
 * 作用：
 *   仅更新字号输入框中的草稿文本，允许移动端保留尚未完成的中间输入态。
 *
 * 关键输入输出：
 *   输入为 input 事件对象；输出为更新后的输入框字符串状态。
 *
 * 调用场景：
 *   用户在字号输入框中逐字输入时调用。
 */
function handleReaderFontSizeInput(event: Event): void {
  readerFontSizeInput.value = (event.target as HTMLInputElement).value;
}

/**
 * 作用：
 *   在用户完成输入后提交字号配置，对非法或空值回退到当前已生效字号。
 *
 * 关键输入输出：
 *   输入为输入框当前草稿文本；输出为经过归一化后真正生效的字号值。
 *
 * 调用场景：
 *   输入框失焦、触发 change 或按下 Enter 时调用。
 */
function commitReaderFontSizeInput(): void {
  const trimmedValue = readerFontSizeInput.value.trim();
  if (trimmedValue === "") {
    readerFontSizeInput.value = String(readerFontSizePx.value);
    return;
  }
  const numericValue = Number(trimmedValue);
  if (!Number.isFinite(numericValue)) {
    readerFontSizeInput.value = String(readerFontSizePx.value);
    return;
  }
  applyReaderFontSize(numericValue);
}

onMounted(() => {
  const savedReaderFontSize = window.localStorage.getItem("viewer-reader-font-size");
  applyReaderFontSize(savedReaderFontSize);
  syncReaderTypographyVariablesToDocument(readerTypographyVariables.value);
  document.addEventListener("selectionchange", updateSelectionQuestionToolbar);
  document.addEventListener("mousedown", handleGlobalMouseDown);
  document.addEventListener("keydown", handleGlobalKeyDown);
  window.addEventListener("scroll", updateSelectionQuestionToolbar, true);
  window.addEventListener("resize", updateSelectionQuestionToolbar);
  if ("IntersectionObserver" in window) {
    sectionVisibilityObserver = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const sectionId = (entry.target as HTMLElement).dataset.sectionId;
          if (!sectionId) {
            continue;
          }
          setSectionVisibility(sectionId, entry.isIntersecting);
        }
      },
      {
        root: null,
        threshold: 0.01,
      }
    );
    for (const element of sectionCardElementMap.values()) {
      sectionVisibilityObserver.observe(element);
    }
  }
  void loadMaterials();
});

onUnmounted(() => {
  if (questionDeepChatTypesetTimer) {
    window.clearTimeout(questionDeepChatTypesetTimer);
    questionDeepChatTypesetTimer = null;
  }
  sectionVisibilityObserver?.disconnect();
  sectionVisibilityObserver = null;
  document.removeEventListener("selectionchange", updateSelectionQuestionToolbar);
  document.removeEventListener("mousedown", handleGlobalMouseDown);
  document.removeEventListener("keydown", handleGlobalKeyDown);
  window.removeEventListener("scroll", updateSelectionQuestionToolbar, true);
  window.removeEventListener("resize", updateSelectionQuestionToolbar);
  syncReaderTypographyVariablesToDocument(null);
});

watch(
  [() => renderedSections.value.map((section) => section.section_id).join("|"), autoTextPolishingEnabled],
  async () => {
    await nextTick();
    scheduleVisibleSectionTextPolishing();
  },
  { immediate: true }
);

watch(
  [activePeriodId, autoTextPolishingEnabled],
  () => {
    scheduleActivePeriodSummaryTextPolishing();
  },
  { immediate: true }
);

watch(
  readerTypographyVariables,
  (variables) => {
    syncReaderTypographyVariablesToDocument(variables);
  },
  { immediate: true }
);

watch(questionDeepChatHistory, () => {
  scheduleQuestionDeepChatTypeset();
});
</script>

<template>
  <div class="app-shell" :style="readerTypographyVariables">
    <aside class="left-panel">
      <div class="panel-block">
        <div class="panel-header">
          <p class="panel-label">Materials</p>
          <button class="panel-toggle" @click="toggleMaterialsPanel">
            {{ isMaterialsPanelCollapsed ? "展开" : "收起" }}
          </button>
        </div>
        <div v-if="!isMaterialsPanelCollapsed" class="material-course-list">
          <div
            v-for="group in groupedMaterials"
            :key="group.courseId"
            class="material-course-group"
            data-testid="material-course-group"
          >
            <button
              type="button"
              class="material-course-toggle"
              :data-testid="`material-course-toggle-${toTestIdSegment(group.courseId)}`"
              @click="toggleMaterialCourseGroup(group.courseId)"
            >
              <span class="material-course-title">
                <strong>{{ group.courseName }}</strong>
                <small>{{ group.courseId }}</small>
              </span>
              <span class="material-course-meta">
                {{ group.materials.length }} 个材料
                <span aria-hidden="true">
                  {{ isMaterialCourseCollapsed(group.courseId) ? "▸" : "▾" }}
                </span>
              </span>
            </button>
            <div
              v-if="!isMaterialCourseCollapsed(group.courseId)"
              class="material-course-items"
            >
              <button
                v-for="material in group.materials"
                :key="material.key"
                class="nav-button material-nav-button"
                :class="{ active: material.key === selectedMaterialKey }"
                :data-testid="`material-button-${toTestIdSegment(material.key)}`"
                @click="loadMaterial(material.key)"
              >
                <span class="material-nav-title">
                  <span v-if="formatLessonOrder(material)" class="material-order">
                    {{ formatLessonOrder(material) }}
                  </span>
                  <span>{{ material.path_label }}</span>
                </span>
                <small>{{ material.period_count }} periods</small>
              </button>
            </div>
          </div>
        </div>
      </div>

      <div v-if="currentMaterial" class="panel-block">
        <p class="panel-label">Periods</p>
        <button
          v-for="period in currentMaterial.periods"
          :key="period.period_id"
          class="nav-button"
          :class="{ active: period.period_id === activePeriodId }"
          @click="selectPeriod(period.period_id)"
        >
          <span>{{ period.title }}</span>
          <small>{{ period.topic_tags.join(" / ") || "untagged" }}</small>
        </button>
      </div>

      <div v-if="currentMaterial" class="panel-block">
        <p class="panel-label">{{ auxiliarySidebar?.label ?? "附加内容" }}</p>
        <p v-if="(auxiliarySidebar?.entries ?? []).length === 0" class="meta-note">
          暂无附加内容。
        </p>
        <button
          v-for="entry in auxiliarySidebar?.entries ?? []"
          :key="entry.entry_id"
          class="nav-button auxiliary-nav-button"
          :class="{ active: entry.entry_id === activeAuxiliaryEntryId }"
          @click="selectAuxiliaryEntry(entry.entry_id)"
        >
          <span>{{ entry.title }}</span>
          <small>{{ entry.items.length > 0 ? `${entry.items.length} 条字幕` : "空状态" }}</small>
        </button>
      </div>
    </aside>

    <main class="content-panel">
      <header class="hero">
        <div class="hero-topbar">
          <p class="eyebrow">Study Content Opt Viewer</p>
          <button
            v-if="textPolishingEnabled"
            type="button"
            class="panel-toggle"
            data-testid="global-polish-toggle"
            @click="toggleGlobalTextPolishingMode"
          >
            {{
              autoTextPolishingEnabled ? "自动润色已开启" : "自动润色已暂停"
            }}
          </button>
          <label class="viewer-config">
            <span>正文字号</span>
            <input
              :value="readerFontSizeInput"
              class="viewer-config-input"
              type="number"
              inputmode="numeric"
              min="12"
              max="28"
              step="1"
              @input="handleReaderFontSizeInput"
              @change="commitReaderFontSizeInput"
              @blur="commitReaderFontSizeInput"
              @keydown.enter="commitReaderFontSizeInput"
            />
            <span class="viewer-config-unit">px</span>
          </label>
        </div>
        <h1>{{ currentMaterial?.title ?? "Loading..." }}</h1>
        <p v-if="activeAuxiliaryEntry" class="hero-subtitle">
          {{ auxiliarySidebar?.label ?? "附加内容" }} · {{ activeAuxiliaryEntry.title }}
        </p>
        <p v-else-if="activePeriod" class="hero-subtitle">{{ activePeriod.teaching_goal }}</p>
      </header>

      <p v-if="loading" class="status-text">正在加载 viewer 数据…</p>
      <p v-else-if="errorMessage" class="status-text error">{{ errorMessage }}</p>

      <template v-else-if="currentMaterial && activePeriod">
        <template v-if="activeAuxiliaryEntry">
          <section class="section-group">
            <h2>{{ activeAuxiliaryEntry.title }}</h2>
            <div class="section-card auxiliary-entry-card">
              <p class="meta-note">
                {{ auxiliarySidebar?.label ?? "附加内容" }} · 入口内容按字幕逐条展示。
              </p>
              <div v-if="activeAuxiliaryEntry.items.length > 0" class="auxiliary-entry-list">
                <article
                  v-for="item in activeAuxiliaryEntry.items"
                  :key="item.subtitle_id"
                  class="auxiliary-entry-item"
                >
                  <div class="auxiliary-entry-meta">
                    <span class="section-chip">{{ item.period_title }}</span>
                    <span class="section-chip strategy-chip">{{ item.marker }}</span>
                    <span class="section-chip strategy-chip">{{ item.subtitle_id }}</span>
                    <span class="section-chip strategy-chip">{{ item.source_chunk_id }}</span>
                  </div>
                  <p class="auxiliary-entry-time reader-explanation-content">
                    {{ formatSubtitleTimeRange(item.start_ts, item.end_ts) }}
                  </p>
                  <p class="auxiliary-entry-text reader-body-content">{{ item.text }}</p>
                  <p
                    v-if="item.source_chunk_summary"
                    class="auxiliary-entry-summary reader-explanation-content"
                  >
                    {{ item.source_chunk_summary }}
                  </p>
                </article>
              </div>
              <p v-else class="meta-note">当前没有可展示的行政字幕。</p>
            </div>
          </section>
        </template>
        <template v-else>
        <section v-if="currentMaterial.before_all_sections.length > 0" class="section-group">
          <h2>课程前置段落</h2>
          <div
            v-for="section in currentMaterial.before_all_sections"
            :key="section.section_id"
            class="section-card"
            :data-section-id="section.section_id"
            :ref="(element) => bindSectionCardElement(section.section_id, element as Element | null)"
          >
            <div class="section-meta-row">
              <span class="section-chip">{{ section.content_type || "未分类内容" }}</span>
              <span class="section-chip strategy-chip">
                source_tag: {{ section.source_tag || "none" }}
              </span>
              <span class="section-chip strategy-chip">
                renderer_type: {{ section.renderer_type }}
              </span>
              <span class="section-chip strategy-chip">
                source_tags: {{ joinDebugValues(section.source_tags) }}
              </span>
              <span class="section-chip strategy-chip">
                source_strategies: {{ joinDebugValues(section.source_strategies) }}
              </span>
              <button
                v-if="canToggleSectionTextPolishingDisplay(section)"
                type="button"
                class="section-question-button"
                data-testid="section-polish-button"
                @click="handleSectionTextPolishingAction(section)"
              >
                {{ getSectionTextPolishingButtonLabel(section) }}
              </button>
              <button
                type="button"
                class="section-question-button"
                data-testid="section-conversation-button"
                @click="openSectionConversation(section)"
              >
                历史会话
              </button>
              <button
                v-if="canInvokeDrawingExplanation()"
                type="button"
                class="section-question-button"
                data-testid="section-drawing-button"
                @click="openSectionDrawingExplanation(section)"
              >
                绘图解释
              </button>
              <button
                v-if="currentMaterial.capabilities.question"
                type="button"
                class="section-question-button"
                data-testid="section-question-button"
                @click="openSectionQuestion(section)"
              >
                提问
              </button>
            </div>
            <MarkdownContent
              :content="getSectionDisplayContent(section)"
              :content-with-cite="getSectionDisplayContentWithCite(section)"
              :citation-sources="section.citation_sources"
              :text-polishing-enabled="currentMaterial.capabilities.text_polishing"
              :text-polishing-min-length="currentMaterial.capabilities.text_polishing_min_length"
              :auto-text-polishing-enabled="autoTextPolishingEnabled"
              :citation-polishing-states="
                buildCitationTextPolishingStateLookup(section.citation_sources)
              "
              @open-citation-slide-preview="openCitationSlidePreview"
              @open-inline-ppt-preview="openInlinePptPreview"
              @ask-citation-question="openCitationQuestion(section, $event)"
              @citation-opened="handleCitationOpened"
              @citation-polish-ensure="handleCitationTextPolishingEnsure"
              @citation-polish-action="handleCitationTextPolishingAction"
            />
            <details
              v-if="hasSectionSubtitleSources(section)"
              class="section-source-box"
              data-testid="section-source-box"
            >
              <summary class="section-source-summary">
                字幕与解释
                <span class="section-source-count">
                  {{ section.section_subtitles?.length ?? 0 }}
                </span>
              </summary>
              <article
                v-for="subtitle in section.section_subtitles"
                :key="subtitle.subtitle_id"
                class="section-source-item"
              >
                <div class="section-source-meta">
                  <span>{{ subtitle.subtitle_id }}</span>
                  <span>{{ formatSubtitleTimeRange(subtitle.start_ts, subtitle.end_ts) }}</span>
                </div>
                <p class="section-source-text reader-body-content">{{ subtitle.text }}</p>
                <p
                  v-if="subtitle.explanation"
                  class="section-source-explanation reader-explanation-content"
                >
                  {{ subtitle.explanation }}
                </p>
                <p
                  v-else-if="subtitle.omission_reason"
                  class="section-source-explanation reader-explanation-content"
                >
                  {{ subtitle.omission_reason }}
                </p>
              </article>
            </details>
            <p
              v-if="getSectionTextPolishingErrorMessage(section)"
              class="meta-note"
            >
              {{ getSectionTextPolishingErrorMessage(section) }}
            </p>
            <div
              v-if="
                getSectionDrawingExplanationComposer(section.section_id) ||
                getSectionDrawingExplanationEntries(section.section_id).length > 0
              "
              class="drawing-explanation-stack"
            >
              <div
                v-if="getSectionDrawingExplanationComposer(section.section_id)"
                class="drawing-explanation-composer"
              >
                <textarea
                  :value="getSectionDrawingExplanationComposer(section.section_id)?.drawingInstructions"
                  class="question-textarea drawing-explanation-textarea"
                  data-testid="drawing-instructions-input"
                  rows="3"
                  @input="
                    drawingExplanationComposerBySectionId[section.section_id] &&
                      (drawingExplanationComposerBySectionId[section.section_id] = {
                        ...getSectionDrawingExplanationComposer(section.section_id)!,
                        drawingInstructions: ($event.target as HTMLTextAreaElement).value,
                        errorMessage: '',
                      })
                  "
                ></textarea>
                <div class="drawing-explanation-actions">
                  <button
                    type="button"
                    class="section-question-button"
                    data-testid="drawing-submit-button"
                    :disabled="getSectionDrawingExplanationComposer(section.section_id)?.submitting"
                    @click="submitSectionDrawingExplanation(section)"
                  >
                    {{
                      getSectionDrawingExplanationComposer(section.section_id)?.submitting
                        ? "生成中"
                        : "生成解释图"
                    }}
                  </button>
                  <button
                    type="button"
                    class="section-question-button"
                    @click="closeSectionDrawingExplanation(section.section_id)"
                  >
                    收起
                  </button>
                </div>
                <p
                  v-if="getSectionDrawingExplanationComposer(section.section_id)?.errorMessage"
                  class="meta-note"
                >
                  {{ getSectionDrawingExplanationComposer(section.section_id)?.errorMessage }}
                </p>
              </div>
              <article
                v-for="entry in getSectionDrawingExplanationEntries(section.section_id)"
                :key="entry.entryId"
                class="drawing-explanation-card"
                :data-testid="`drawing-result-${section.section_id}`"
              >
                <p class="drawing-explanation-title">绘图解释</p>
                <p v-if="entry.drawingInstructions" class="drawing-explanation-caption">
                  {{ entry.drawingInstructions }}
                </p>
                <p v-if="entry.status === 'loading'" class="meta-note">正在生成解释图…</p>
                <template v-else-if="entry.status === 'success' && entry.result">
                  <img
                    :src="entry.result.image_url"
                    :alt="entry.result.title"
                    class="drawing-explanation-image"
                  />
                  <p v-if="entry.cacheHit" class="meta-note">已复用缓存</p>
                </template>
                <template v-else>
                  <p class="meta-note">{{ entry.errorMessage || "绘图解释失败。" }}</p>
                  <button
                    type="button"
                    class="section-question-button"
                    data-testid="drawing-retry-button"
                    @click="retrySectionDrawingExplanation(section, entry)"
                  >
                    重试
                  </button>
                </template>
              </article>
            </div>
          </div>
        </section>

        <section class="section-group">
          <h2>{{ activePeriod.title }}</h2>
          <div
            v-if="activePeriod.companion_block"
            class="section-card companion-card"
          >
            <details :open="!activePeriod.companion_block.default_collapsed">
              <summary class="section-summary">
                <span class="section-summary-row">
                  <span class="section-chip">{{ activePeriod.companion_block.title }}</span>
                  <span class="section-chip strategy-chip">
                    renderer_type: {{ activePeriod.companion_block.renderer_type }}
                  </span>
                </span>
              </summary>
              <MarkdownContent
                :content="activePeriod.companion_block.content"
                :content-with-cite="activePeriod.companion_block.content"
                :citation-sources="[]"
                @open-citation-slide-preview="openCitationSlidePreview"
                @open-inline-ppt-preview="openInlinePptPreview"
              />
            </details>
          </div>
          <template v-for="section in activePeriod.sections" :key="section.section_id">
          <div
            class="section-card"
            :data-section-id="section.section_id"
            :ref="(element) => bindSectionCardElement(section.section_id, element as Element | null)"
          >
            <details :open="!section.default_collapsed">
              <summary class="section-summary">
                <span class="section-summary-row">
                  <span class="section-chip">{{ section.content_type || "未分类内容" }}</span>
                  <span class="section-chip strategy-chip">
                    source_tag: {{ section.source_tag || "none" }}
                  </span>
                  <span class="section-chip strategy-chip">
                    renderer_type: {{ section.renderer_type }}
                  </span>
                  <span class="section-chip strategy-chip">
                    source_tags: {{ joinDebugValues(section.source_tags) }}
                  </span>
                  <span class="section-chip strategy-chip">
                    source_strategies: {{ joinDebugValues(section.source_strategies) }}
                  </span>
                  <button
                    v-if="canToggleSectionTextPolishingDisplay(section)"
                    type="button"
                    class="section-question-button"
                    data-testid="section-polish-button"
                    @click.prevent="handleSectionTextPolishingAction(section)"
                  >
                    {{ getSectionTextPolishingButtonLabel(section) }}
                  </button>
                  <button
                    type="button"
                    class="section-question-button"
                    data-testid="section-conversation-button"
                    @click.prevent="openSectionConversation(section)"
                  >
                    历史会话
                  </button>
                  <button
                    v-if="canInvokeDrawingExplanation()"
                    type="button"
                    class="section-question-button"
                    data-testid="section-drawing-button"
                    @click.prevent="openSectionDrawingExplanation(section)"
                  >
                    绘图解释
                  </button>
                  <button
                    v-if="currentMaterial.capabilities.question"
                    type="button"
                    class="section-question-button"
                    data-testid="section-question-button"
                    @click.prevent="openSectionQuestion(section)"
                  >
                    提问
                  </button>
                </span>
              </summary>
              <MarkdownContent
                :content="getSectionDisplayContent(section)"
                :content-with-cite="getSectionDisplayContentWithCite(section)"
                :citation-sources="section.citation_sources"
                :text-polishing-enabled="currentMaterial.capabilities.text_polishing"
                :text-polishing-min-length="currentMaterial.capabilities.text_polishing_min_length"
                :auto-text-polishing-enabled="autoTextPolishingEnabled"
                :citation-polishing-states="
                  buildCitationTextPolishingStateLookup(section.citation_sources)
                "
                @open-citation-slide-preview="openCitationSlidePreview"
                @open-inline-ppt-preview="openInlinePptPreview"
                @ask-citation-question="openCitationQuestion(section, $event)"
                @citation-opened="handleCitationOpened"
                @citation-polish-ensure="handleCitationTextPolishingEnsure"
                @citation-polish-action="handleCitationTextPolishingAction"
              />
              <details
                v-if="hasSectionSubtitleSources(section)"
                class="section-source-box"
                data-testid="section-source-box"
              >
                <summary class="section-source-summary">
                  字幕与解释
                  <span class="section-source-count">
                    {{ section.section_subtitles?.length ?? 0 }}
                  </span>
                </summary>
                <article
                  v-for="subtitle in section.section_subtitles"
                  :key="subtitle.subtitle_id"
                  class="section-source-item"
                >
                  <div class="section-source-meta">
                    <span>{{ subtitle.subtitle_id }}</span>
                    <span>{{ formatSubtitleTimeRange(subtitle.start_ts, subtitle.end_ts) }}</span>
                  </div>
                  <p class="section-source-text reader-body-content">{{ subtitle.text }}</p>
                  <p
                    v-if="subtitle.explanation"
                    class="section-source-explanation reader-explanation-content"
                  >
                    {{ subtitle.explanation }}
                  </p>
                  <p
                    v-else-if="subtitle.omission_reason"
                    class="section-source-explanation reader-explanation-content"
                  >
                    {{ subtitle.omission_reason }}
                  </p>
                </article>
              </details>
              <div
                v-for="block in getAdaptiveBlocksForSection(section.section_id, 'inside_section')"
                :key="block.block_id"
                class="adaptive-block"
                :data-adaptive-block-id="block.block_id"
              >
                <div class="section-summary-row adaptive-block-header">
                  <span class="section-chip">{{ block.interaction_type || block.purpose }}</span>
                  <span class="section-chip strategy-chip">{{ block.placement }}</span>
                </div>
                <MarkdownContent
                  :content="block.content"
                  :content-with-cite="block.content"
                  :citation-sources="[]"
                  @open-citation-slide-preview="openCitationSlidePreview"
                  @open-inline-ppt-preview="openInlinePptPreview"
                />
              </div>
              <p
                v-if="getSectionTextPolishingErrorMessage(section)"
                class="meta-note"
              >
                {{ getSectionTextPolishingErrorMessage(section) }}
              </p>
              <div
                v-if="
                  getSectionDrawingExplanationComposer(section.section_id) ||
                  getSectionDrawingExplanationEntries(section.section_id).length > 0
                "
                class="drawing-explanation-stack"
              >
                <div
                  v-if="getSectionDrawingExplanationComposer(section.section_id)"
                  class="drawing-explanation-composer"
                >
                  <textarea
                    :value="getSectionDrawingExplanationComposer(section.section_id)?.drawingInstructions"
                    class="question-textarea drawing-explanation-textarea"
                    data-testid="drawing-instructions-input"
                    rows="3"
                    @input="
                      drawingExplanationComposerBySectionId[section.section_id] &&
                        (drawingExplanationComposerBySectionId[section.section_id] = {
                          ...getSectionDrawingExplanationComposer(section.section_id)!,
                          drawingInstructions: ($event.target as HTMLTextAreaElement).value,
                          errorMessage: '',
                        })
                    "
                  ></textarea>
                  <div class="drawing-explanation-actions">
                    <button
                      type="button"
                      class="section-question-button"
                      data-testid="drawing-submit-button"
                      :disabled="getSectionDrawingExplanationComposer(section.section_id)?.submitting"
                      @click="submitSectionDrawingExplanation(section)"
                    >
                      {{
                        getSectionDrawingExplanationComposer(section.section_id)?.submitting
                          ? "生成中"
                          : "生成解释图"
                      }}
                    </button>
                    <button
                      type="button"
                      class="section-question-button"
                      @click="closeSectionDrawingExplanation(section.section_id)"
                    >
                      收起
                    </button>
                  </div>
                  <p
                    v-if="getSectionDrawingExplanationComposer(section.section_id)?.errorMessage"
                    class="meta-note"
                  >
                    {{ getSectionDrawingExplanationComposer(section.section_id)?.errorMessage }}
                  </p>
                </div>
                <article
                  v-for="entry in getSectionDrawingExplanationEntries(section.section_id)"
                  :key="entry.entryId"
                  class="drawing-explanation-card"
                  :data-testid="`drawing-result-${section.section_id}`"
                >
                  <p class="drawing-explanation-title">绘图解释</p>
                  <p v-if="entry.drawingInstructions" class="drawing-explanation-caption">
                    {{ entry.drawingInstructions }}
                  </p>
                  <p v-if="entry.status === 'loading'" class="meta-note">正在生成解释图…</p>
                  <template v-else-if="entry.status === 'success' && entry.result">
                    <img
                      :src="entry.result.image_url"
                      :alt="entry.result.title"
                      class="drawing-explanation-image"
                    />
                    <p v-if="entry.cacheHit" class="meta-note">已复用缓存</p>
                  </template>
                  <template v-else>
                    <p class="meta-note">{{ entry.errorMessage || "绘图解释失败。" }}</p>
                    <button
                      type="button"
                      class="section-question-button"
                      data-testid="drawing-retry-button"
                      @click="retrySectionDrawingExplanation(section, entry)"
                    >
                      重试
                    </button>
                  </template>
                </article>
              </div>
            </details>
          </div>
          <div
            v-for="block in getAdaptiveBlocksAfterSection(section.section_id)"
            :key="block.block_id"
            class="section-card adaptive-derived-card"
            :data-adaptive-block-id="block.block_id"
          >
            <div class="section-summary-row adaptive-block-header">
              <span class="section-chip">derived</span>
              <span class="section-chip strategy-chip">{{ block.purpose }}</span>
            </div>
            <MarkdownContent
              :content="block.content"
              :content-with-cite="block.content"
              :citation-sources="[]"
              @open-citation-slide-preview="openCitationSlidePreview"
              @open-inline-ppt-preview="openInlinePptPreview"
            />
          </div>
          </template>
          <div
            v-for="block in getPeriodSupplementBlocks()"
            :key="block.block_id"
            class="section-card adaptive-block"
            :data-adaptive-block-id="block.block_id"
          >
            <div class="section-summary-row adaptive-block-header">
              <span class="section-chip">{{ block.interaction_type || block.purpose }}</span>
              <span class="section-chip strategy-chip">{{ block.placement }}</span>
            </div>
            <MarkdownContent
              :content="block.content"
              :content-with-cite="block.content"
              :citation-sources="[]"
              @open-citation-slide-preview="openCitationSlidePreview"
              @open-inline-ppt-preview="openInlinePptPreview"
            />
          </div>
          <QuizInteractiveBlock
            v-for="block in activePeriod.interactive_blocks ?? []"
            :key="block.block_id"
            :block="block"
          />
        </section>

        <section v-if="currentMaterial.after_all_sections.length > 0" class="section-group">
          <h2>课程后置段落</h2>
          <div
            v-for="section in currentMaterial.after_all_sections"
            :key="section.section_id"
            class="section-card"
            :data-section-id="section.section_id"
            :ref="(element) => bindSectionCardElement(section.section_id, element as Element | null)"
          >
            <div class="section-meta-row">
              <span class="section-chip">{{ section.content_type || "未分类内容" }}</span>
              <span class="section-chip strategy-chip">
                source_tag: {{ section.source_tag || "none" }}
              </span>
              <span class="section-chip strategy-chip">
                renderer_type: {{ section.renderer_type }}
              </span>
              <span class="section-chip strategy-chip">
                source_tags: {{ joinDebugValues(section.source_tags) }}
              </span>
              <span class="section-chip strategy-chip">
                source_strategies: {{ joinDebugValues(section.source_strategies) }}
              </span>
              <button
                v-if="canToggleSectionTextPolishingDisplay(section)"
                type="button"
                class="section-question-button"
                data-testid="section-polish-button"
                @click="handleSectionTextPolishingAction(section)"
              >
                {{ getSectionTextPolishingButtonLabel(section) }}
              </button>
              <button
                type="button"
                class="section-question-button"
                data-testid="section-conversation-button"
                @click="openSectionConversation(section)"
              >
                历史会话
              </button>
              <button
                v-if="canInvokeDrawingExplanation()"
                type="button"
                class="section-question-button"
                data-testid="section-drawing-button"
                @click="openSectionDrawingExplanation(section)"
              >
                绘图解释
              </button>
              <button
                v-if="currentMaterial.capabilities.question"
                type="button"
                class="section-question-button"
                data-testid="section-question-button"
                @click="openSectionQuestion(section)"
              >
                提问
              </button>
            </div>
            <MarkdownContent
              :content="getSectionDisplayContent(section)"
              :content-with-cite="getSectionDisplayContentWithCite(section)"
              :citation-sources="section.citation_sources"
              :text-polishing-enabled="currentMaterial.capabilities.text_polishing"
              :text-polishing-min-length="currentMaterial.capabilities.text_polishing_min_length"
              :auto-text-polishing-enabled="autoTextPolishingEnabled"
              :citation-polishing-states="
                buildCitationTextPolishingStateLookup(section.citation_sources)
              "
              @open-citation-slide-preview="openCitationSlidePreview"
              @open-inline-ppt-preview="openInlinePptPreview"
              @ask-citation-question="openCitationQuestion(section, $event)"
              @citation-opened="handleCitationOpened"
              @citation-polish-ensure="handleCitationTextPolishingEnsure"
              @citation-polish-action="handleCitationTextPolishingAction"
            />
            <p
              v-if="getSectionTextPolishingErrorMessage(section)"
              class="meta-note"
            >
              {{ getSectionTextPolishingErrorMessage(section) }}
            </p>
            <div
              v-if="
                getSectionDrawingExplanationComposer(section.section_id) ||
                getSectionDrawingExplanationEntries(section.section_id).length > 0
              "
              class="drawing-explanation-stack"
            >
              <div
                v-if="getSectionDrawingExplanationComposer(section.section_id)"
                class="drawing-explanation-composer"
              >
                <textarea
                  :value="getSectionDrawingExplanationComposer(section.section_id)?.drawingInstructions"
                  class="question-textarea drawing-explanation-textarea"
                  data-testid="drawing-instructions-input"
                  rows="3"
                  @input="
                    drawingExplanationComposerBySectionId[section.section_id] &&
                      (drawingExplanationComposerBySectionId[section.section_id] = {
                        ...getSectionDrawingExplanationComposer(section.section_id)!,
                        drawingInstructions: ($event.target as HTMLTextAreaElement).value,
                        errorMessage: '',
                      })
                  "
                ></textarea>
                <div class="drawing-explanation-actions">
                  <button
                    type="button"
                    class="section-question-button"
                    data-testid="drawing-submit-button"
                    :disabled="getSectionDrawingExplanationComposer(section.section_id)?.submitting"
                    @click="submitSectionDrawingExplanation(section)"
                  >
                    {{
                      getSectionDrawingExplanationComposer(section.section_id)?.submitting
                        ? "生成中"
                        : "生成解释图"
                    }}
                  </button>
                  <button
                    type="button"
                    class="section-question-button"
                    @click="closeSectionDrawingExplanation(section.section_id)"
                  >
                    收起
                  </button>
                </div>
                <p
                  v-if="getSectionDrawingExplanationComposer(section.section_id)?.errorMessage"
                  class="meta-note"
                >
                  {{ getSectionDrawingExplanationComposer(section.section_id)?.errorMessage }}
                </p>
              </div>
              <article
                v-for="entry in getSectionDrawingExplanationEntries(section.section_id)"
                :key="entry.entryId"
                class="drawing-explanation-card"
                :data-testid="`drawing-result-${section.section_id}`"
              >
                <p class="drawing-explanation-title">绘图解释</p>
                <p v-if="entry.drawingInstructions" class="drawing-explanation-caption">
                  {{ entry.drawingInstructions }}
                </p>
                <p v-if="entry.status === 'loading'" class="meta-note">正在生成解释图…</p>
                <template v-else-if="entry.status === 'success' && entry.result">
                  <img
                    :src="entry.result.image_url"
                    :alt="entry.result.title"
                    class="drawing-explanation-image"
                  />
                  <p v-if="entry.cacheHit" class="meta-note">已复用缓存</p>
                </template>
                <template v-else>
                  <p class="meta-note">{{ entry.errorMessage || "绘图解释失败。" }}</p>
                  <button
                    type="button"
                    class="section-question-button"
                    data-testid="drawing-retry-button"
                    @click="retrySectionDrawingExplanation(section, entry)"
                  >
                    重试
                  </button>
                </template>
              </article>
            </div>
          </div>
        </section>
      </template>
      </template>
    </main>

    <aside class="right-panel">
      <div v-if="activePeriod" class="panel-block">
        <p class="panel-label">Period Summary</p>
        <div class="period-summary-block">
          <p
            v-if="activePeriod.period_summary"
            class="period-summary-text reader-summary-content"
          >
            {{ getActivePeriodSummaryDisplayText() }}
          </p>
          <p v-else class="meta-note">当前产物尚未提供 period 摘要。</p>
          <button
            v-if="canToggleActivePeriodSummaryTextPolishingDisplay()"
            type="button"
            class="section-question-button"
            data-testid="period-summary-polish-button"
            @click="handleActivePeriodSummaryTextPolishingAction"
          >
            {{ getActivePeriodSummaryTextPolishingButtonLabel() }}
          </button>
          <p
            v-if="getActivePeriodSummaryTextPolishingErrorMessage()"
            class="meta-note"
          >
            {{ getActivePeriodSummaryTextPolishingErrorMessage() }}
          </p>
        </div>
      </div>

      <div v-if="activePeriod" class="panel-block">
        <p class="panel-label">Period Metadata</p>
        <dl class="meta-list">
          <div>
            <dt>课程用时</dt>
            <dd>{{ formatDurationSeconds(activePeriod.metadata?.actual_duration_seconds) }}</dd>
          </div>
          <div>
            <dt>输出字数</dt>
            <dd>{{ formatTextUnitCount(activePeriod.metadata?.output_text_unit_count) }}</dd>
          </div>
          <div>
            <dt>预测用时</dt>
            <dd>{{ formatDurationSeconds(activePeriod.metadata?.estimated_duration_seconds) }}</dd>
          </div>
        </dl>
        <p v-if="activePeriod.metadata" class="meta-note">
          统计口径：{{ activePeriod.metadata.text_count_method }} / 估算方法：
          {{ activePeriod.metadata.duration_estimation_method }}
        </p>
        <p v-else class="meta-note">当前产物尚未提供 period metadata。</p>
      </div>

      <div v-if="activePeriod" class="panel-block">
        <p class="panel-label">Slides</p>
        <button
          v-for="slide in activePeriod.slides"
          :key="slide.slide_instance_id"
          class="slide-card"
          :class="{ active: slide.slide_instance_id === selectedSlideInstanceId }"
          @click="selectedSlideInstanceId = slide.slide_instance_id"
        >
          <img
            v-if="slide.image_url"
            :src="slide.image_url"
            :alt="`slide ${slide.page_index}`"
            class="slide-thumb"
            loading="lazy"
            @click.stop="openSlidePreview(slide)"
          />
          <div class="slide-body">
            <strong>第 {{ slide.page_index }} 页</strong>
            <span class="slide-meta">{{ slide.slide_type }} / {{ slide.visual_content_type }}</span>
            <SlideTextContent :content="getSlideDisplayText(slide)" />
          </div>
        </button>
      </div>

      <div v-if="currentMaterial" class="panel-block">
        <p class="panel-label">Metadata</p>
        <dl class="meta-list">
          <div v-for="(value, key) in currentMaterial.source_coverage" :key="key">
            <dt>{{ key }}</dt>
            <dd>{{ value }}</dd>
          </div>
        </dl>
      </div>
    </aside>

    <div
      v-if="previewingSlide"
      class="preview-overlay"
      role="dialog"
      aria-modal="true"
      @click.self="closeSlidePreview"
    >
      <div class="preview-shell">
        <div class="preview-header">
          <div>
            <strong>
              {{
                previewingSlide.page_index > 0
                  ? `第 ${previewingSlide.page_index} 页`
                  : "PPT 图片预览"
              }}
            </strong>
            <p class="preview-meta">
              {{ previewingSlide.slide_type }} / {{ previewingSlide.visual_content_type }}
            </p>
          </div>
          <button class="panel-toggle" @click="closeSlidePreview">关闭</button>
        </div>
        <img
          v-if="previewingSlide.image_url"
          :src="previewingSlide.image_url"
          :alt="`slide ${previewingSlide.page_index}`"
          class="preview-image"
        />
        <div class="preview-summary">
          <SlideTextContent :content="getSlideDisplayText(previewingSlide)" />
        </div>
      </div>
    </div>
  </div>
  <Teleport to="body">
    <div
      v-if="selectionQuestionToolbar"
      class="selection-question-toolbar"
      data-selection-question-toolbar="true"
      :style="selectionQuestionToolbar.style"
    >
      <button
        type="button"
        class="selection-question-button"
        data-testid="selection-question-button"
        @click="openSelectionQuestion"
      >
        提问
      </button>
    </div>
    <div
      v-if="questionComposer"
      class="floating-question-panel question-panel"
      data-floating-question-panel="true"
      data-testid="floating-question-panel"
      role="dialog"
      aria-modal="false"
    >
      <div class="panel-header">
        <p class="panel-label">课程问答</p>
        <button class="panel-toggle" @click="closeQuestionComposer">关闭</button>
      </div>
      <div class="question-workspace">
        <aside class="question-sidebar" data-testid="question-history-sidebar">
          <button
            type="button"
            class="question-new-button"
            data-testid="question-new-conversation-button"
            @click="startNewQuestionFromCurrentContext"
          >
            新会话
          </button>
          <p v-if="questionWorkspace.loading" class="question-sidebar-status">正在读取历史…</p>
          <p v-else-if="questionWorkspace.errorMessage" class="question-sidebar-status">
            {{ questionWorkspace.errorMessage }}
          </p>
          <p v-else-if="questionWorkspace.conversations.length === 0" class="question-sidebar-status">
            当前课程还没有历史会话
          </p>
          <button
            v-for="conversation in questionWorkspace.conversations"
            :key="conversation.conversation_id"
            type="button"
            class="question-history-item"
            :class="{ active: conversation.conversation_id === activeQuestionConversationId }"
            data-testid="question-history-item"
            @click="openQuestionConversation(conversation.conversation_id)"
          >
            <span class="question-history-title">
              {{ getQuestionConversationTitle(conversation) }}
            </span>
            <span class="question-history-meta">
              {{ getQuestionConversationMeta(conversation) }} · {{ conversation.message_count }} 条
            </span>
          </button>
        </aside>
        <div class="question-main">
          <div class="question-context">
            <p class="question-target">{{ questionComposer.targetLabel }}</p>
            <p class="question-context-line">
              <span>{{ questionComposer.periodLabel }}</span>
              <span>{{ questionComposer.sectionLabel }}</span>
            </p>
            <p v-if="questionComposer.selectedText" class="question-selected-text">
              {{ questionComposer.selectedText }}
            </p>
          </div>
          <p
            v-if="questionComposer.conversationLoading"
            class="question-status"
          >
            正在读取历史会话…
          </p>
          <deep-chat
            v-else
            ref="questionDeepChatElement"
            class="question-deep-chat"
            data-testid="question-deep-chat"
            :connect.prop="questionDeepChatConnect"
            :history.prop="questionDeepChatHistory"
            :auxiliaryStyle.prop="questionDeepChatAuxiliaryStyle"
            :textInput.prop="{ placeholder: { text: '输入你的问题...' } }"
            :displayLoadingBubble.prop="true"
            :style="{ width: '100%', height: '420px' }"
          ></deep-chat>
          <p v-if="questionStatusMessage" class="question-status">{{ questionStatusMessage }}</p>
        </div>
      </div>
    </div>
  </Teleport>
</template>
