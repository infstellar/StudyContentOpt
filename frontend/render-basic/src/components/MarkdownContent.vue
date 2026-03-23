<script setup lang="ts">
/**
 * 作用：
 *   把 section Markdown 正文渲染为 HTML，并在内容更新后触发 MathJax typeset。
 *
 * 调用场景：
 *   主阅读区展示 section.content 时调用。
 */

import MarkdownIt from "markdown-it";
import { computed, nextTick, ref, watch } from "vue";

import { typesetElement } from "../composables/useMathJax";

const props = defineProps<{
  content: string;
}>();

const containerRef = ref<HTMLElement | null>(null);
const markdown = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
});

const renderedHtml = computed(() => markdown.render(props.content ?? ""));

watch(
  renderedHtml,
  async () => {
    await nextTick();
    await typesetElement(containerRef.value);
  },
  { immediate: true }
);
</script>

<template>
  <article ref="containerRef" class="markdown-content" v-html="renderedHtml"></article>
</template>
