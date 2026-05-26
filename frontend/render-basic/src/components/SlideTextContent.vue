<script setup lang="ts">
/**
 * 作用：
 *   为 Slides 面板和 slide 预览弹层提供轻量 Markdown + MathJax 渲染块，
 *   仅处理紧凑展示所需的最小文本语义，不承载正文 cite 交互。
 *
 * 调用场景：
 *   `App.vue` 在右侧 slide 卡片和预览弹层展示摘要文本时调用。
 */

import { computed, nextTick, onMounted, ref, watch } from "vue";

import { typesetElement } from "../composables/useMathJax";
import { renderMarkdownWithProtectedMath } from "../utils/renderMarkdown";

const props = defineProps<{
  content: string;
}>();

const containerRef = ref<HTMLElement | null>(null);
const renderedHtml = computed(() => renderMarkdownWithProtectedMath(props.content || ""));

/**
 * 作用：
 *   在 HTML 更新后请求 MathJax 重新排版，确保 slide 文本中的公式能被正确 typeset。
 *
 * 关键输入输出：
 *   无显式输入输出；副作用为对当前容器执行 MathJax 重新排版。
 *
 * 调用场景：
 *   组件首次挂载和 `content` 更新后调用。
 */
async function refreshMathTypesetting(): Promise<void> {
  await nextTick();
  await typesetElement(containerRef.value);
}

watch(renderedHtml, () => {
  void refreshMathTypesetting();
});

onMounted(() => {
  void refreshMathTypesetting();
});
</script>

<template>
  <div ref="containerRef" class="slide-text-content markdown-content" v-html="renderedHtml"></div>
</template>
