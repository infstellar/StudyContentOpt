<script setup lang="ts">
/**
 * 作用：
 *   在 cite companion 中渲染结构化 FAQ，支持“先看问题，再展开答案”的最小交互流程。
 *
 * 调用场景：
 *   `MarkdownContent.vue` 在用户点击 FAQ 类型的 cite token 后调用。
 */

import { ref } from "vue";

import SlideTextContent from "./SlideTextContent.vue";
import type { ViewerFaqStructuredPayload } from "../types";

const props = defineProps<{
  payload: ViewerFaqStructuredPayload;
}>();

const isAnswerExpanded = ref(false);

/**
 * 作用：
 *   切换 FAQ 答案的展开状态，让用户先思考问题再决定是否查看答案。
 *
 * 调用场景：
 *   用户点击“显示答案”或“收起答案”按钮时调用。
 */
function toggleAnswer(): void {
  isAnswerExpanded.value = !isAnswerExpanded.value;
}
</script>

<template>
  <section class="citation-faq-content">
    <div class="citation-faq-block">
      <span class="citation-faq-label">问题</span>
      <p class="citation-faq-question">{{ props.payload.question }}</p>
    </div>

    <button type="button" class="citation-faq-toggle" @click="toggleAnswer">
      {{ isAnswerExpanded ? "收起答案" : "显示答案" }}
    </button>

    <div v-if="isAnswerExpanded" class="citation-faq-answer">
      <span class="citation-faq-label">答案</span>
      <SlideTextContent :content="props.payload.answer" />
    </div>
  </section>
</template>
