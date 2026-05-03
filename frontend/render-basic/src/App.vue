<script setup lang="ts">
/**
 * 作用：
 *   组织最小 viewer 页面，把材料列表、period 导航、正文和 slide 侧栏组合到一起。
 *
 * 调用场景：
 *   前端应用启动后作为根组件挂载。
 */

import { computed, onMounted, ref } from "vue";

import { fetchMaterialSummaries, fetchViewerMaterial, submitQuestion } from "./api";
import MarkdownContent from "./components/MarkdownContent.vue";
import QuizInteractiveBlock from "./components/QuizInteractiveBlock.vue";
import SlideTextContent from "./components/SlideTextContent.vue";
import type {
  SubmitQuestionPayload,
  ViewerCitationSlideSource,
  ViewerCitationSource,
  ViewerMaterial,
  ViewerMaterialSummary,
  ViewerSection,
  ViewerSlide,
} from "./types";

const materials = ref<ViewerMaterialSummary[]>([]);
const currentMaterial = ref<ViewerMaterial | null>(null);
const selectedMaterialKey = ref<string>("");
const activePeriodId = ref<string>("");
const selectedSlideInstanceId = ref<string>("");
const isMaterialsPanelCollapsed = ref(false);
const previewingSlide = ref<ViewerSlide | null>(null);
const loading = ref(false);
const errorMessage = ref("");
const readerFontSizePx = ref(16);
const readerFontSizeInput = ref("16");
const questionComposer = ref<{
  anchor: SubmitQuestionPayload["anchor"];
  contextExcerpt: string | null;
  selectedText: string | null;
  targetLabel: string;
} | null>(null);
const questionText = ref("");
const questionSubmitting = ref(false);
const questionStatusMessage = ref("");
const questionAnswer = ref("");

const readerFontSizeValue = computed(() => `${readerFontSizePx.value}px`);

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
    closeQuestionComposer();
    selectedMaterialKey.value = materialKey;
    activePeriodId.value = material.periods[0]?.period_id ?? "";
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
  activePeriodId.value = periodId;
  selectedSlideInstanceId.value =
    currentMaterial.value?.periods.find((period) => period.period_id === periodId)?.slides[0]
      ?.slide_instance_id ?? "";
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
 *   打开 section 级提问面板，并记录 section 交互上下文。
 *
 * 调用场景：
 *   用户点击任意正文 section 的提问按钮时调用。
 */
function openSectionQuestion(section: ViewerSection): void {
  questionComposer.value = {
    anchor: {
      anchor_type: "section",
      period_id: section.interaction_context.period_id,
      section_id: section.interaction_context.section_id,
    },
    contextExcerpt: buildContextExcerpt(section.content),
    selectedText: getSelectedText(),
    targetLabel: section.content_type || section.section_id,
  };
  questionText.value = "";
  questionStatusMessage.value = "";
  questionAnswer.value = "";
}

/**
 * 作用：
 *   打开 cite/fragment 来源级提问面板，同时保留所属 section 锚点。
 *
 * 调用场景：
 *   MarkdownContent 中的 cite 详情提问按钮触发后调用。
 */
function openCitationQuestion(section: ViewerSection, source: ViewerCitationSource): void {
  questionComposer.value = {
    anchor: {
      anchor_type: "fragment",
      period_id: section.interaction_context.period_id,
      section_id: section.interaction_context.section_id,
      cite_id: source.cite_id,
      fragment_source_id: source.cite_id,
    },
    contextExcerpt: buildContextExcerpt(source.full_text || source.preview_text),
    selectedText: getSelectedText(),
    targetLabel: source.category_label
      ? `${source.category_label} ${source.cite_id}`
      : source.cite_id,
  };
  questionText.value = "";
  questionStatusMessage.value = "";
  questionAnswer.value = "";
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
  questionText.value = "";
  questionSubmitting.value = false;
  questionStatusMessage.value = "";
  questionAnswer.value = "";
}

/**
 * 作用：
 *   提交当前提问面板中的问题，并显示本次同步解答状态。
 *
 * 调用场景：
 *   用户在提问面板点击提交时调用。
 */
async function submitActiveQuestion(): Promise<void> {
  if (!currentMaterial.value || !questionComposer.value) {
    return;
  }
  const trimmedQuestion = questionText.value.trim();
  if (!trimmedQuestion) {
    questionStatusMessage.value = "请输入问题。";
    return;
  }
  questionSubmitting.value = true;
  questionStatusMessage.value = "";
  questionAnswer.value = "";
  try {
    const response = await submitQuestion({
      material_key: currentMaterial.value.material_key,
      question_text: trimmedQuestion,
      anchor: questionComposer.value.anchor,
      selected_text: questionComposer.value.selectedText,
      context_excerpt: questionComposer.value.contextExcerpt,
    });
    if (response.answer.status === "answered") {
      questionStatusMessage.value = "已提交";
      questionAnswer.value = response.answer.content;
    } else {
      questionStatusMessage.value = response.answer.error_message || "解答失败。";
    }
  } catch (error) {
    questionStatusMessage.value = error instanceof Error ? error.message : "提交失败。";
  } finally {
    questionSubmitting.value = false;
  }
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
  void loadMaterials();
});
</script>

<template>
  <div class="app-shell" :style="{ '--reader-font-size': readerFontSizeValue }">
    <aside class="left-panel">
      <div class="panel-block">
        <div class="panel-header">
          <p class="panel-label">Materials</p>
          <button class="panel-toggle" @click="toggleMaterialsPanel">
            {{ isMaterialsPanelCollapsed ? "展开" : "收起" }}
          </button>
        </div>
        <div v-if="!isMaterialsPanelCollapsed">
          <button
            v-for="material in materials"
            :key="material.key"
            class="nav-button"
            :class="{ active: material.key === selectedMaterialKey }"
            @click="loadMaterial(material.key)"
          >
            <span>{{ material.path_label }}</span>
            <small>{{ material.period_count }} periods</small>
          </button>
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
    </aside>

    <main class="content-panel">
      <header class="hero">
        <div class="hero-topbar">
          <p class="eyebrow">Study Content Opt Viewer</p>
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
        <p v-if="activePeriod" class="hero-subtitle">{{ activePeriod.teaching_goal }}</p>
      </header>

      <p v-if="loading" class="status-text">正在加载 viewer 数据…</p>
      <p v-else-if="errorMessage" class="status-text error">{{ errorMessage }}</p>

      <template v-else-if="currentMaterial && activePeriod">
        <section v-if="currentMaterial.before_all_sections.length > 0" class="section-group">
          <h2>课程前置段落</h2>
          <div
            v-for="section in currentMaterial.before_all_sections"
            :key="section.section_id"
            class="section-card"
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
              :content="section.content"
              :content-with-cite="section.content_with_cite"
              :citation-sources="section.citation_sources"
              @open-citation-slide-preview="openCitationSlidePreview"
              @ask-citation-question="openCitationQuestion(section, $event)"
            />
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
              />
            </details>
          </div>
          <div
            v-for="section in activePeriod.sections"
            :key="section.section_id"
            class="section-card"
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
                :content="section.content"
                :content-with-cite="section.content_with_cite"
                :citation-sources="section.citation_sources"
                @open-citation-slide-preview="openCitationSlidePreview"
                @ask-citation-question="openCitationQuestion(section, $event)"
              />
            </details>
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
              :content="section.content"
              :content-with-cite="section.content_with_cite"
              :citation-sources="section.citation_sources"
              @open-citation-slide-preview="openCitationSlidePreview"
              @ask-citation-question="openCitationQuestion(section, $event)"
            />
          </div>
        </section>
      </template>
    </main>

    <aside class="right-panel">
      <div v-if="questionComposer" class="panel-block question-panel">
        <div class="panel-header">
          <p class="panel-label">Question</p>
          <button class="panel-toggle" @click="closeQuestionComposer">关闭</button>
        </div>
        <p class="question-target">{{ questionComposer.targetLabel }}</p>
        <textarea
          v-model="questionText"
          class="question-textarea"
          data-testid="question-textarea"
          rows="4"
        ></textarea>
        <button
          type="button"
          class="question-submit-button"
          data-testid="question-submit-button"
          :disabled="questionSubmitting"
          @click="submitActiveQuestion"
        >
          {{ questionSubmitting ? "提交中" : "提交" }}
        </button>
        <p v-if="questionStatusMessage" class="question-status">{{ questionStatusMessage }}</p>
        <p v-if="questionAnswer" class="question-answer">{{ questionAnswer }}</p>
      </div>

      <div v-if="activePeriod" class="panel-block">
        <p class="panel-label">Period Summary</p>
        <div class="period-summary-block">
          <p v-if="activePeriod.period_summary" class="period-summary-text">
            {{ activePeriod.period_summary }}
          </p>
          <p v-else class="meta-note">当前产物尚未提供 period 摘要。</p>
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
            <strong>第 {{ previewingSlide.page_index }} 页</strong>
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
</template>
