<script setup lang="ts">
/**
 * 作用：
 *   把 section Markdown 正文渲染为 HTML，并在内容更新后触发 MathJax typeset。
 *   如果后端提供了 `content_with_cite`，则额外把 `[cite:...]` 渲染成正文内的 inline cite，
 *   并支持 hover 预览与点击固定打开的来源面板。
 *
 * 调用场景：
 *   主阅读区展示 section.content 时调用。
 */

import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";

import { typesetElement } from "../composables/useMathJax";
import { escapeHtml, renderMarkdownWithProtectedMath } from "../utils/renderMarkdown";
import CitationFaqContent from "./CitationFaqContent.vue";
import type { ViewerCitationSlideSource, ViewerCitationSource } from "../types";

interface CitationTextPolishingState {
  status: "idle" | "loading" | "success" | "error";
  showPolished: boolean;
  polishedText?: string | null;
  errorMessage?: string | null;
}

/**
 * 作用：
 *   表达正文 Markdown 图片触发预览时所需的最小信息。
 *
 * 调用场景：
 *   `MarkdownContent` 把 inline PPT 图片点击或键盘打开事件上抛给根组件时使用。
 */
export interface InlinePptPreviewPayload {
  imageUrl: string;
  altText: string;
  captionText: string;
  triggerElement: HTMLElement | null;
}

const props = defineProps<{
  content: string;
  contentWithCite?: string | null;
  citationSources?: ViewerCitationSource[];
  textPolishingEnabled?: boolean;
  textPolishingMinLength?: number;
  autoTextPolishingEnabled?: boolean;
  citationPolishingStates?: Record<string, CitationTextPolishingState | undefined>;
}>();
const emit = defineEmits<{
  openCitationSlidePreview: [slide: ViewerCitationSlideSource];
  "open-inline-ppt-preview": [payload: InlinePptPreviewPayload];
  "ask-citation-question": [source: ViewerCitationSource];
  "citation-opened": [source: ViewerCitationSource];
  "citation-polish-ensure": [source: ViewerCitationSource];
  "citation-polish-action": [source: ViewerCitationSource];
}>();

const containerRef = ref<HTMLElement | null>(null);
const panelRef = ref<HTMLElement | null>(null);

interface InlineCiteToken {
  placeholder: string;
  citeIds: string[];
}

/**
 * 作用：
 *   记录当前浮动面板绑定的 cite 状态，区分临时 hover 预览与点击固定打开。
 *
 * 调用场景：
 *   cite token 鼠标交互和浮动面板定位逻辑都会读写该状态。
 */
type CitePanelMode = "preview" | "pinned";

/**
 * 作用：
 *   把字幕秒数格式化为紧凑时间戳，便于在 cite provenance 中展示。
 *
 * 调用场景：
 *   cite 弹窗展示字幕来源明细时调用。
 */
function formatCitationTimestamp(seconds: number): string {
  const totalSeconds = Math.max(Math.floor(seconds), 0);
  const minutes = Math.floor(totalSeconds / 60);
  const remainSeconds = totalSeconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(remainSeconds).padStart(2, "0")}`;
}

/**
 * 作用：
 *   生成渲染阶段使用的安全占位符，避免 Markdown 解析时把 cite 当成普通文本输出。
 *
 * 关键输入输出：
 *   输入为顺序索引；输出为仅包含大写字母和数字的占位符字符串。
 *
 * 调用场景：
 *   `renderedHtml` 在把 cite 语法替换成可回填节点前调用。
 */
function buildCitePlaceholder(index: number): string {
  // 这里使用纯字母数字且带显式边界的占位符，既避免 `CITETOKEN1`
  // 误命中 `CITETOKEN10`，也避免下划线被 Markdown 解析成强调语法。
  return `CITETOKENX${index}X`;
}

/**
 * 作用：
 *   为正文 inline cite 生成展示文本，优先组合后端提供的短类别和原始 cite id。
 *
 * 关键输入输出：
 *   输入为原始 cite id；输出为正文按钮内展示的短标签文本。
 *
 * 调用场景：
 *   `renderInlineCiteHtml()` 渲染每个 cite token 时调用。
 */
function buildInlineCiteDisplayLabel(citeId: string): string {
  const categoryLabel = citationSourceLookup.value[citeId]?.category_label?.trim();
  return categoryLabel ? `${categoryLabel} ${citeId}` : citeId;
}

/**
 * 作用：
 *   把 cite id 列表渲染成正文里的独立 token 组 HTML。
 *
 * 关键输入输出：
 *   输入为 cite id 数组；输出为可插入 `v-html` 的 HTML 片段。
 *
 * 调用场景：
 *   Markdown 渲染完成后，把临时占位符回填成真正的 inline cite 时调用。
 */
function renderInlineCiteHtml(citeIds: string[]): string {
  const citeTokens = citeIds
    .map((citeId) => {
      const displayLabel = buildInlineCiteDisplayLabel(citeId);
      return (
        `<button type="button" class="inline-cite-token" data-cite-token="true" data-cite-id="${escapeHtml(citeId)}">` +
        `${escapeHtml(displayLabel)}` +
        `</button>`
      );
    })
    .join(`<span class="inline-cite-separator">, </span>`);
  const ariaLabels = citeIds.map((citeId) => buildInlineCiteDisplayLabel(citeId));

  return (
    `<sup class="inline-cite" aria-label="引用来源 ${escapeHtml(ariaLabels.join(", "))}">` +
    `<span class="inline-cite-bracket">[</span>` +
    citeTokens +
    `<span class="inline-cite-bracket">]</span>` +
    `</sup>`
  );
}

const citationSourceLookup = computed<Record<string, ViewerCitationSource>>(() => {
  const lookup: Record<string, ViewerCitationSource> = {};
  for (const source of props.citationSources ?? []) {
    lookup[source.cite_id] = source;
  }
  return lookup;
});

const renderedHtml = computed(() => {
  const markdownSource = props.contentWithCite?.trim() || props.content || "";
  const citeTokens: InlineCiteToken[] = [];
  const sourceWithCitePlaceholders = markdownSource.replace(
    /\[cite:([A-Z]\d+(?:,[A-Z]\d+)*)\]/g,
    (_matched, rawIds: string) => {
      const placeholder = buildCitePlaceholder(citeTokens.length);
      citeTokens.push({
        placeholder,
        citeIds: rawIds.split(",").map((item) => item.trim()),
      });
      return placeholder;
    }
  );
  let html = renderMarkdownWithProtectedMath(sourceWithCitePlaceholders);
  for (const token of citeTokens) {
    html = html.replaceAll(token.placeholder, renderInlineCiteHtml(token.citeIds));
  }
  return html;
});

const hoveredCiteId = ref<string | null>(null);
const pinnedCiteId = ref<string | null>(null);
const panelMode = ref<CitePanelMode | null>(null);
const activeAnchorElement = ref<HTMLElement | null>(null);
const panelStyle = ref<Record<string, string>>({});

const activeCiteId = computed(() => pinnedCiteId.value ?? hoveredCiteId.value);
const isPreviewOpen = computed(() => Boolean(activeCiteId.value && panelMode.value === "preview"));
const isPinnedOpen = computed(() => Boolean(activeCiteId.value && panelMode.value === "pinned"));
const activeCitationSource = computed<ViewerCitationSource | null>(() => {
  const citeId = activeCiteId.value;
  if (!citeId) {
    return null;
  }
  return citationSourceLookup.value[citeId] ?? null;
});
const activeFaqPayload = computed(() => {
  const payload = activeCitationSource.value?.structured_payload;
  if (!payload || payload.kind !== "faq") {
    return null;
  }
  return payload;
});
const activeCitationPolishing = computed<CitationTextPolishingState | null>(() => {
  const citeId = activeCitationSource.value?.cite_id;
  if (!citeId) {
    return null;
  }
  return props.citationPolishingStates?.[citeId] ?? null;
});
const activeCitationDisplayMarkdown = computed(() => {
  const polishingState = activeCitationPolishing.value;
  if (
    polishingState?.status === "success" &&
    polishingState.showPolished &&
    polishingState.polishedText?.trim()
  ) {
    return polishingState.polishedText;
  }
  return (
    activeCitationSource.value?.full_text?.trim() ||
    activeCitationSource.value?.preview_text ||
    "未找到该 cite 的来源详情。"
  );
});
const activeCitationSourceHtml = computed(() => {
  return renderMarkdownWithProtectedMath(activeCitationDisplayMarkdown.value);
});
/**
 * 作用：
 *   为 cite 弹窗提供向后兼容的字幕 provenance 列表。
 *
 * 调用场景：
 *   历史产物或 FAQ cite 未携带 provenance 字段时，模板层通过该计算属性安全回退为空数组。
 */
const activeCitationSubtitles = computed(
  () => activeCitationSource.value?.source_subtitles ?? []
);

/**
 * 作用：
 *   为 cite 弹窗提供向后兼容的 PPT provenance 列表。
 *
 * 调用场景：
 *   历史产物或 FAQ cite 未携带 provenance 字段时，模板层通过该计算属性安全回退为空数组。
 */
const activeCitationSlides = computed(() => activeCitationSource.value?.source_slides ?? []);

/**
 * 作用：
 *   将当前 cite 的 PPT provenance 转成面向学习者的页号摘要。
 *
 * 关键输入输出：
 *   输入为 `source_slides` 中的 `page_index`；输出为形如 `PPT 第 1、3 页` 的短文本。
 *
 * 调用场景：
 *   hover 来源预览只需要说明关联到哪些 PPT 页，不提前渲染完整证据卡。
 */
const activeCitationSlidePageSummary = computed(() => {
  const pageIndexes = Array.from(
    new Set(
      activeCitationSlides.value
        .map((slide) => slide.page_index)
        .filter((pageIndex) => Number.isFinite(pageIndex))
    )
  ).sort((left, right) => left - right);

  if (pageIndexes.length === 0) {
    return "";
  }

  return `PPT 第 ${pageIndexes.join("、")} 页`;
});

const hasActiveProvenance = computed(
  () =>
    activeCitationSubtitles.value.length > 0 || activeCitationSlides.value.length > 0
);

/**
 * 作用：
 *   把 cite 证据卡中的正文统一走 Markdown + MathJax 渲染链，
 *   让原始锚点、解释文本和公式线索共享一致的兼容行为。
 *
 * 关键输入输出：
 *   输入为可能为空的 Markdown 文本；输出为可直接插入 `v-html` 的 HTML 片段。
 *
 * 调用场景：
 *   pinned cite modal 渲染字幕与 PPT 证据卡时调用。
 */
function renderEvidenceMarkdown(source: string | null | undefined): string {
  if (!source?.trim()) {
    return "";
  }
  return renderMarkdownWithProtectedMath(source);
}

/**
 * 作用：
 *   为 omission 场景生成统一的回退说明文本，继续复用证据卡渲染链。
 *
 * 调用场景：
 *   字幕证据卡在没有 explanation、只有 omission_reason 时调用。
 */
function buildOmissionMarkdown(omissionReason: string | null | undefined): string {
  if (!omissionReason?.trim()) {
    return "";
  }
  return `未展开原因：${omissionReason}`;
}

/**
 * 作用：
 *   把 cite 里的 PPT 图片点击事件上抛给外层页面，
 *   以便复用与右侧栏一致的 slide 预览弹层。
 *
 * 调用场景：
 *   用户在 pinned cite modal 中点击 PPT 证据图时调用。
 */
function openCitationSlidePreview(slide: ViewerCitationSlideSource): void {
  emit("openCitationSlidePreview", slide);
}

/**
 * 作用：
 *   判断正文图片是否属于 PPT/slide 预览候选，避免把普通装饰图片强制变成可交互元素。
 *
 * 关键输入输出：
 *   输入为 Markdown 渲染出的图片元素；输出为是否启用 inline PPT 预览。
 *
 * 调用场景：
 *   正文 HTML 更新后增强图片可访问性，以及 click/keydown 事件委托命中图片时调用。
 */
function isInlinePptImage(imageElement: HTMLImageElement): boolean {
  const source = imageElement.getAttribute("src") ?? "";
  const altText = imageElement.getAttribute("alt") ?? "";
  const marker = `${source} ${altText}`.toLowerCase();
  return (
    marker.includes("ppt") ||
    marker.includes("slide") ||
    marker.includes("/api/assets") ||
    marker.includes("slides/")
  );
}

/**
 * 作用：
 *   从 Markdown 图片后的斜体说明或普通段落中提取轻量 caption。
 *
 * 关键输入输出：
 *   输入为图片元素；输出为邻近说明文本，找不到时为空字符串。
 *
 * 调用场景：
 *   inline PPT 图片预览 payload 构造时调用。
 */
function extractInlinePptCaption(imageElement: HTMLImageElement): string {
  const paragraph = imageElement.closest("p");
  const nextElement = paragraph?.nextElementSibling;
  if (!nextElement) {
    return "";
  }
  if (nextElement.matches("p, em, figcaption")) {
    return nextElement.textContent?.trim() ?? "";
  }
  return "";
}

/**
 * 作用：
 *   把 Markdown 渲染出的 PPT 图片增强为可点击、可聚焦的预览入口。
 *
 * 调用场景：
 *   正文 HTML 每次更新后调用，因为 `v-html` 节点不会自动拥有 Vue 事件绑定。
 */
function enhanceInlinePptImages(): void {
  const images = containerRef.value?.querySelectorAll<HTMLImageElement>("img") ?? [];
  for (const image of images) {
    if (!isInlinePptImage(image)) {
      continue;
    }
    image.classList.add("inline-ppt-image");
    image.tabIndex = 0;
    image.setAttribute("role", "button");
    image.setAttribute(
      "aria-label",
      `${image.getAttribute("alt") || "PPT 图片"}，打开大图预览`
    );
  }
}

function buildInlinePptPreviewPayload(
  imageElement: HTMLImageElement
): InlinePptPreviewPayload {
  return {
    imageUrl: imageElement.getAttribute("src") || imageElement.currentSrc || "",
    altText: imageElement.getAttribute("alt") ?? "",
    captionText: extractInlinePptCaption(imageElement),
    triggerElement: imageElement,
  };
}

function openInlinePptPreview(imageElement: HTMLImageElement): void {
  if (!isInlinePptImage(imageElement)) {
    return;
  }
  emit("open-inline-ppt-preview", buildInlinePptPreviewPayload(imageElement));
}

/**
 * 作用：
 *   将当前固定打开的 cite 来源作为提问上下文上抛给外层阅读页。
 *
 * 调用场景：
 *   用户在 cite 详情面板中点击提问按钮时调用。
 */
function askAboutActiveCitation(): void {
  if (!activeCitationSource.value) {
    return;
  }
  emit("ask-citation-question", activeCitationSource.value);
}

/**
 * 作用：
 *   判断当前固定打开的 cite 来源是否值得提供润色入口。
 *
 * 调用场景：
 *   pinned cite modal 渲染润色按钮和自动触发全局模式时调用。
 */
const canPolishActiveCitation = computed(() => {
  if (!props.textPolishingEnabled || !activeCitationSource.value) {
    return false;
  }
  const minLength = props.textPolishingMinLength ?? 0;
  return countMeaningfulTextLength(activeCitationSource.value.full_text) >= minLength;
});

/**
 * 作用：
 *   统一生成 cite 来源局部显示切换按钮文案，避免模板层散落判断逻辑。
 *
 * 调用场景：
 *   pinned cite modal 的原文 / 润色版切换按钮使用。
 */
const activeCitationPolishButtonLabel = computed(() => {
  const polishingState = activeCitationPolishing.value;
  if (polishingState?.status === "success") {
    return polishingState.showPolished ? "看原文" : "看润色版";
  }
  return "看润色版";
});

/**
 * 作用：
 *   判断当前固定打开的 cite 来源是否已经具备局部显示切换能力。
 *
 * 调用场景：
 *   pinned cite modal 渲染原文 / 润色版切换按钮前调用。
 */
const canToggleActiveCitationPolishingDisplay = computed(() => {
  return activeCitationPolishing.value?.status === "success";
});

/**
 * 作用：
 *   返回 cite 来源润色失败时可直接展示的错误文本。
 *
 * 调用场景：
 *   pinned cite modal 在请求失败后显示轻量回退提示。
 */
const activeCitationPolishErrorMessage = computed(() => {
  if (activeCitationPolishing.value?.status !== "error") {
    return "";
  }
  return activeCitationPolishing.value.errorMessage || "润色失败，已保留原文。";
});

/**
 * 作用：
 *   判断某个事件目标是否仍位于 cite token 或面板内部，用于避免无意抖动关闭。
 *
 * 关键输入输出：
 *   输入为事件 relatedTarget；输出为布尔值，表示是否仍处于引用交互域中。
 *
 * 调用场景：
 *   鼠标离开 cite token 或面板时调用。
 */
function isInsideCiteInteractionArea(target: EventTarget | null): boolean {
  if (!(target instanceof Node)) {
    return false;
  }
  const tokenElement = target instanceof HTMLElement ? target.closest("[data-cite-token='true']") : null;
  return Boolean(tokenElement || panelRef.value?.contains(target));
}

/**
 * 作用：
 *   根据当前 token 的屏幕位置计算浮动面板坐标，保证正文附近可读且不遮挡太多内容。
 *
 * 关键输入输出：
 *   输入为触发交互的 cite token 元素；输出通过 `panelStyle` 更新浮动面板定位样式。
 *
 * 调用场景：
 *   hover、click、滚动与窗口尺寸变化后都会调用。
 */
function updatePanelPosition(anchorElement: HTMLElement | null): void {
  activeAnchorElement.value = anchorElement;
  if (!anchorElement) {
    panelStyle.value = {};
    return;
  }

  const rect = anchorElement.getBoundingClientRect();
  const panelWidth = Math.min(420, window.innerWidth - 32);
  const estimatedPanelHeight = 320;
  const left = Math.min(
    Math.max(16, rect.left + rect.width / 2 - panelWidth / 2),
    window.innerWidth - panelWidth - 16
  );
  const preferTop = rect.bottom + 12;
  const top =
    preferTop + estimatedPanelHeight <= window.innerHeight - 16
      ? preferTop
      : Math.max(16, rect.top - estimatedPanelHeight - 12);

  panelStyle.value = {
    left: `${left}px`,
    top: `${top}px`,
    width: `${panelWidth}px`,
  };
}

/**
 * 作用：
 *   以 hover 方式预览单个 cite 来源；如果当前已有固定面板，则不打断用户阅读。
 *
 * 调用场景：
 *   正文内的 cite token 鼠标移入时调用。
 */
function openPreview(citeId: string, anchorElement: HTMLElement): void {
  if (pinnedCiteId.value) {
    return;
  }
  hoveredCiteId.value = citeId;
  panelMode.value = "preview";
  updatePanelPosition(anchorElement);
}

/**
 * 作用：
 *   以固定面板方式打开单个 cite 来源，供用户慢慢阅读并在正文外移动鼠标。
 *
 * 调用场景：
 *   正文内的 cite token 被点击时调用。
 */
function pinCitationSource(citeId: string, anchorElement: HTMLElement): void {
  pinnedCiteId.value = citeId;
  hoveredCiteId.value = null;
  panelMode.value = "pinned";
  updatePanelPosition(anchorElement);
  const source = citationSourceLookup.value[citeId];
  if (source) {
    emit("citation-opened", source);
  }
}

/**
 * 作用：
 *   关闭当前 cite 面板，并清空 hover / pinned 状态。
 *
 * 调用场景：
 *   点击关闭按钮、按下 Esc 或点击外部区域时调用。
 */
function closeCitationPanel(): void {
  hoveredCiteId.value = null;
  pinnedCiteId.value = null;
  panelMode.value = null;
  updatePanelPosition(null);
}

/**
 * 作用：
 *   通过事件代理识别正文中的 cite token hover 行为，避免在 `v-html` DOM 上绑定零散监听器。
 *
 * 调用场景：
 *   Markdown 正文根节点的 `mouseover` 事件触发时调用。
 */
function handleArticleMouseOver(event: MouseEvent): void {
  const tokenElement =
    event.target instanceof HTMLElement
      ? event.target.closest<HTMLElement>("[data-cite-token='true']")
      : null;
  if (!tokenElement) {
    return;
  }
  const citeId = tokenElement.dataset.citeId;
  if (!citeId) {
    return;
  }
  openPreview(citeId, tokenElement);
}

/**
 * 作用：
 *   当鼠标离开 cite token 且没有进入浮动面板时，关闭临时 hover 预览。
 *
 * 调用场景：
 *   Markdown 正文根节点的 `mouseout` 事件触发时调用。
 */
function handleArticleMouseOut(event: MouseEvent): void {
  if (pinnedCiteId.value) {
    return;
  }
  const tokenElement =
    event.target instanceof HTMLElement
      ? event.target.closest<HTMLElement>("[data-cite-token='true']")
      : null;
  if (!tokenElement) {
    return;
  }
  if (isInsideCiteInteractionArea(event.relatedTarget)) {
    return;
  }
  closeCitationPanel();
}

/**
 * 作用：
 *   通过事件代理处理 cite token 点击，将临时 hover 预览升级为固定浮动面板。
 *
 * 调用场景：
 *   Markdown 正文根节点的 `click` 事件触发时调用。
 */
function handleArticleClick(event: MouseEvent): void {
  const imageElement =
    event.target instanceof HTMLElement
      ? event.target.closest<HTMLImageElement>("img.inline-ppt-image")
      : null;
  if (imageElement) {
    event.preventDefault();
    openInlinePptPreview(imageElement);
    return;
  }

  const tokenElement =
    event.target instanceof HTMLElement
      ? event.target.closest<HTMLElement>("[data-cite-token='true']")
      : null;
  if (!tokenElement) {
    return;
  }
  event.preventDefault();
  const citeId = tokenElement.dataset.citeId;
  if (!citeId) {
    return;
  }
  if (pinnedCiteId.value === citeId) {
    closeCitationPanel();
    return;
  }
  pinCitationSource(citeId, tokenElement);
}

/**
 * 作用：
 *   通过事件代理支持键盘打开正文 PPT 图片预览。
 *
 * 调用场景：
 *   Markdown 正文根节点的 `keydown` 事件触发时调用。
 */
function handleArticleKeyDown(event: KeyboardEvent): void {
  if (event.key !== "Enter" && event.key !== " ") {
    return;
  }
  const imageElement =
    event.target instanceof HTMLElement
      ? event.target.closest<HTMLImageElement>("img.inline-ppt-image")
      : null;
  if (!imageElement) {
    return;
  }
  event.preventDefault();
  openInlinePptPreview(imageElement);
}

/**
 * 作用：
 *   处理点击外部区域和 Esc 键关闭固定面板，保证面板能像常规 popover 一样可控收起。
 *
 * 调用场景：
 *   组件挂载后注册为全局事件监听器。
 */
function handleGlobalPointerDown(event: MouseEvent): void {
  if (!pinnedCiteId.value) {
    return;
  }
  const target = event.target;
  if (isInsideCiteInteractionArea(target)) {
    return;
  }
  closeCitationPanel();
}

function handleGlobalKeyDown(event: KeyboardEvent): void {
  if (event.key === "Escape" && (pinnedCiteId.value || hoveredCiteId.value)) {
    closeCitationPanel();
  }
}

function handlePanelMouseLeave(event: MouseEvent): void {
  if (pinnedCiteId.value) {
    return;
  }
  if (isInsideCiteInteractionArea(event.relatedTarget)) {
    return;
  }
  closeCitationPanel();
}

function handleViewportChange(): void {
  if (pinnedCiteId.value) {
    return;
  }
  if (activeAnchorElement.value && hoveredCiteId.value) {
    updatePanelPosition(activeAnchorElement.value);
  }
}

/**
 * 作用：
 *   统计去掉空白后的有效字符数，用于前端最小长度阈值判断。
 *
 * 调用场景：
 *   cite 来源润色入口和全局模式自动触发前调用。
 */
function countMeaningfulTextLength(sourceText: string): number {
  return sourceText.replace(/\s+/g, "").length;
}

/**
 * 作用：
 *   将当前固定打开的 cite 来源显示切换动作上抛给外层页面。
 *
 * 调用场景：
 *   用户点击 pinned cite modal 的原文 / 润色版切换按钮时调用。
 */
function requestActiveCitationPolishing(): void {
  if (!activeCitationSource.value) {
    return;
  }
  emit("citation-polish-action", activeCitationSource.value);
}

/**
 * 作用：
 *   在自动润色开启且 cite 详情处于固定打开状态时，请求外层 ensure 当前来源已润色。
 *
 * 调用场景：
 *   cite 详情首次打开，或用户重新开启自动润色时调用。
 */
function ensureActiveCitationPolishing(): void {
  if (!activeCitationSource.value || !canPolishActiveCitation.value) {
    return;
  }
  emit("citation-polish-ensure", activeCitationSource.value);
}

watch(
  [renderedHtml, activeCitationSourceHtml, panelMode],
  async () => {
    await nextTick();
    enhanceInlinePptImages();
    await typesetElement(containerRef.value);
    await typesetElement(panelRef.value);
  },
  { immediate: true }
);

watch(
  () => props.contentWithCite,
  () => {
    closeCitationPanel();
  }
);

watch(
  [() => props.autoTextPolishingEnabled, activeCitationSource, panelMode],
  ([isEnabled, source, currentPanelMode]) => {
    if (!isEnabled || currentPanelMode !== "pinned" || !source || !canPolishActiveCitation.value) {
      return;
    }
    ensureActiveCitationPolishing();
  }
);

onMounted(() => {
  window.addEventListener("resize", handleViewportChange);
  window.addEventListener("scroll", handleViewportChange, true);
  document.addEventListener("mousedown", handleGlobalPointerDown);
  document.addEventListener("keydown", handleGlobalKeyDown);
});

onUnmounted(() => {
  window.removeEventListener("resize", handleViewportChange);
  window.removeEventListener("scroll", handleViewportChange, true);
  document.removeEventListener("mousedown", handleGlobalPointerDown);
  document.removeEventListener("keydown", handleGlobalKeyDown);
});
</script>

<template>
  <article
    ref="containerRef"
    class="markdown-content reader-body-content"
    v-html="renderedHtml"
    @mouseover="handleArticleMouseOver"
    @mouseout="handleArticleMouseOut"
    @click="handleArticleClick"
    @keydown="handleArticleKeyDown"
  ></article>
  <Teleport to="body">
    <div
      v-if="isPreviewOpen"
      ref="panelRef"
      class="inline-cite-panel"
      :style="panelStyle"
      @mouseleave="handlePanelMouseLeave"
    >
      <div class="inline-cite-panel-header">
        <div class="inline-cite-panel-title-group">
          <span class="inline-cite-panel-eyebrow">
            {{ panelMode === "pinned" ? "引用来源" : "来源预览" }}
          </span>
          <h4>{{ activeCitationSource?.cite_id || activeCiteId }}</h4>
        </div>
        <button
          type="button"
          class="inline-cite-panel-close"
          aria-label="关闭引用来源面板"
          @click="closeCitationPanel"
        >
          关闭
        </button>
      </div>
      <div class="inline-cite-panel-body">
        <div class="inline-cite-panel-meta">
          <span>{{ activeCitationSource?.strategy_name || "unknown" }}</span>
          <span>source_tag: {{ activeCitationSource?.source_tag || "none" }}</span>
          <span>content_type: {{ activeCitationSource?.content_type || "none" }}</span>
        </div>
        <template v-if="activeFaqPayload">
          <div class="inline-cite-panel-preview faq-preview">
            <span class="inline-cite-panel-preview-label">FAQ 问题</span>
            <p>{{ activeFaqPayload.question }}</p>
            <small>点击固定打开后可展开答案。</small>
          </div>
        </template>
        <p v-else class="inline-cite-panel-preview">
          {{ activeCitationSource?.preview_text || "未找到该 cite 的来源详情。" }}
        </p>
        <div v-if="hasActiveProvenance" class="inline-cite-provenance-summary">
          <span v-if="activeCitationSubtitles.length">
            字幕 {{ activeCitationSubtitles.length }} 条
          </span>
          <span v-if="activeCitationSlidePageSummary">
            {{ activeCitationSlidePageSummary }}
          </span>
        </div>
      </div>
    </div>
    <div
      v-else-if="isPinnedOpen"
      class="inline-cite-modal-overlay"
      @click="closeCitationPanel"
    >
      <div
        ref="panelRef"
        class="inline-cite-modal"
        role="dialog"
        aria-modal="true"
        aria-label="引用来源详情"
        @click.stop
      >
        <div class="inline-cite-modal-header">
          <div class="inline-cite-panel-title-group">
            <span class="inline-cite-panel-eyebrow">引用来源</span>
            <h4>{{ activeCitationSource?.cite_id || activeCiteId }}</h4>
          </div>
          <div class="inline-cite-modal-actions">
            <button
              v-if="canToggleActiveCitationPolishingDisplay"
              type="button"
              class="inline-cite-panel-close"
              data-testid="citation-polish-button"
              @click="requestActiveCitationPolishing"
            >
              {{ activeCitationPolishButtonLabel }}
            </button>
            <button
              v-if="activeCitationSource"
              type="button"
              class="inline-cite-panel-close"
              data-testid="citation-question-button"
              @click="askAboutActiveCitation"
            >
              提问
            </button>
            <button
              type="button"
              class="inline-cite-panel-close"
              aria-label="关闭引用来源面板"
              @click="closeCitationPanel"
            >
              关闭
            </button>
          </div>
        </div>
        <div class="inline-cite-modal-body">
          <div class="inline-cite-panel-meta">
            <span>{{ activeCitationSource?.strategy_name || "unknown" }}</span>
            <span>source_tag: {{ activeCitationSource?.source_tag || "none" }}</span>
            <span>content_type: {{ activeCitationSource?.content_type || "none" }}</span>
          </div>
          <div class="inline-cite-modal-content">
            <div class="inline-cite-evidence-layout">
              <section class="inline-cite-source-block">
                <span class="inline-cite-evidence-section-label">来源正文</span>
                <p
                  v-if="activeCitationPolishErrorMessage"
                  class="inline-cite-evidence-note"
                >
                  {{ activeCitationPolishErrorMessage }}
                </p>
                <CitationFaqContent v-if="activeFaqPayload" :payload="activeFaqPayload" />
                <article
                  v-else
                  class="markdown-content reader-body-content inline-cite-modal-markdown"
                  v-html="activeCitationSourceHtml"
                ></article>
              </section>
              <section v-if="hasActiveProvenance" class="inline-cite-evidence-section">
                <span class="inline-cite-evidence-section-label">引用依据</span>
                <div class="inline-cite-evidence-list">
                  <article
                    v-for="subtitle in activeCitationSubtitles"
                    :key="subtitle.subtitle_id"
                    class="inline-cite-evidence-card inline-cite-evidence-card--subtitle"
                  >
                    <header class="inline-cite-evidence-card-header">
                      <div>
                        <span class="inline-cite-evidence-kind">字幕</span>
                        <h5>{{ subtitle.subtitle_id }}</h5>
                      </div>
                      <span class="inline-cite-evidence-meta">
                        {{ formatCitationTimestamp(subtitle.start_ts) }}-{{
                          formatCitationTimestamp(subtitle.end_ts)
                        }}
                      </span>
                    </header>
                    <div class="inline-cite-evidence-card-body">
                      <section class="inline-cite-evidence-group">
                        <span class="inline-cite-evidence-group-label">原始</span>
                        <div
                          class="markdown-content reader-body-content inline-cite-evidence-markdown"
                          v-html="renderEvidenceMarkdown(subtitle.text)"
                        ></div>
                      </section>
                      <section
                        v-if="subtitle.explanation || subtitle.omission_reason"
                        class="inline-cite-evidence-group"
                      >
                        <span class="inline-cite-evidence-group-label">解释</span>
                        <div
                          class="markdown-content reader-explanation-content inline-cite-evidence-markdown"
                          v-html="
                            renderEvidenceMarkdown(
                              subtitle.explanation ||
                                buildOmissionMarkdown(subtitle.omission_reason)
                            )
                          "
                        ></div>
                      </section>
                    </div>
                  </article>
                  <article
                    v-for="slide in activeCitationSlides"
                    :key="slide.slide_id"
                    class="inline-cite-evidence-card inline-cite-evidence-card--slide"
                  >
                    <header class="inline-cite-evidence-card-header">
                      <div>
                        <span class="inline-cite-evidence-kind">PPT</span>
                        <h5>{{ slide.slide_id }}</h5>
                      </div>
                      <span class="inline-cite-evidence-meta">第 {{ slide.page_index }} 页</span>
                    </header>
                    <div class="inline-cite-evidence-card-body">
                      <button
                        v-if="slide.image_url"
                        type="button"
                        class="inline-cite-evidence-image-button"
                        @click="openCitationSlidePreview(slide)"
                      >
                        <img
                          class="inline-cite-evidence-image"
                          :src="slide.image_url"
                          :alt="`${slide.slide_id} 第 ${slide.page_index} 页`"
                        />
                      </button>
                      <section v-if="slide.extracted_text" class="inline-cite-evidence-group">
                        <span class="inline-cite-evidence-group-label">原始</span>
                        <div
                          class="markdown-content reader-body-content inline-cite-evidence-markdown"
                          v-html="renderEvidenceMarkdown(slide.extracted_text)"
                        ></div>
                      </section>
                      <section
                        v-if="
                          slide.vlm_summary ||
                          slide.visual_entities.length > 0 ||
                          slide.formula_notes.length > 0
                        "
                        class="inline-cite-evidence-group"
                      >
                        <span class="inline-cite-evidence-group-label">解释</span>
                        <div
                          v-if="slide.vlm_summary"
                          class="markdown-content reader-explanation-content inline-cite-evidence-markdown"
                          v-html="renderEvidenceMarkdown(slide.vlm_summary)"
                        ></div>
                        <p
                          v-if="slide.visual_entities.length > 0"
                          class="inline-cite-evidence-note"
                        >
                          关键实体：{{ slide.visual_entities.join("、") }}
                        </p>
                        <div
                          v-for="(formulaNote, index) in slide.formula_notes"
                          :key="`${slide.slide_id}-formula-${index}`"
                          class="markdown-content reader-explanation-content inline-cite-evidence-markdown"
                          v-html="renderEvidenceMarkdown(formulaNote)"
                        ></div>
                      </section>
                    </div>
                  </article>
                </div>
              </section>
            </div>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>
