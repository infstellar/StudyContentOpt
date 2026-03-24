<script setup lang="ts">
/**
 * 作用：
 *   组织最小 viewer 页面，把材料列表、period 导航、正文和 slide 侧栏组合到一起。
 *
 * 调用场景：
 *   前端应用启动后作为根组件挂载。
 */

import { computed, onMounted, ref } from "vue";

import { fetchMaterialSummaries, fetchViewerMaterial } from "./api";
import MarkdownContent from "./components/MarkdownContent.vue";
import type { ViewerMaterial, ViewerMaterialSummary, ViewerSlide } from "./types";

const materials = ref<ViewerMaterialSummary[]>([]);
const currentMaterial = ref<ViewerMaterial | null>(null);
const selectedMaterialKey = ref<string>("");
const activePeriodId = ref<string>("");
const selectedSlideInstanceId = ref<string>("");
const isMaterialsPanelCollapsed = ref(false);
const previewingSlide = ref<ViewerSlide | null>(null);
const loading = ref(false);
const errorMessage = ref("");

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

onMounted(() => {
  void loadMaterials();
});
</script>

<template>
  <div class="app-shell">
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
            <span>{{ material.title }}</span>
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
            </div>
            <MarkdownContent
              :content="section.content"
              :content-with-cite="section.content_with_cite"
              :citation-sources="section.citation_sources"
            />
          </div>
        </section>

        <section class="section-group">
          <h2>{{ activePeriod.title }}</h2>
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
                </span>
              </summary>
              <MarkdownContent
                :content="section.content"
                :content-with-cite="section.content_with_cite"
                :citation-sources="section.citation_sources"
              />
            </details>
          </div>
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
            </div>
            <MarkdownContent
              :content="section.content"
              :content-with-cite="section.content_with_cite"
              :citation-sources="section.citation_sources"
            />
          </div>
        </section>
      </template>
    </main>

    <aside class="right-panel">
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
            <p>{{ slide.vlm_summary || slide.extracted_text || "暂无摘要" }}</p>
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
        <p class="preview-summary">
          {{ previewingSlide.vlm_summary || previewingSlide.extracted_text || "暂无摘要" }}
        </p>
      </div>
    </div>
  </div>
</template>
