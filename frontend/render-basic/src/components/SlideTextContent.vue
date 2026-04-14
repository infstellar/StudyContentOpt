<script setup lang="ts">
/**
 * 作用：
 *   为 Slides 面板和 slide 预览弹层提供轻量 Markdown + MathJax 渲染块，
 *   仅处理紧凑展示所需的最小文本语义，不承载正文 cite 交互。
 *
 * 调用场景：
 *   `App.vue` 在右侧 slide 卡片和预览弹层展示摘要文本时调用。
 */

import MarkdownIt from "markdown-it";
import { computed, nextTick, onMounted, ref, watch } from "vue";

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

interface MathToken {
  placeholder: string;
  source: string;
}

/**
 * 作用：
 *   对动态回填到 HTML 字符串中的内容做最小转义，避免数学表达式里的符号破坏 DOM。
 *
 * 关键输入输出：
 *   输入为原始数学源码；输出为可安全嵌入 HTML 的转义文本。
 *
 * 调用场景：
 *   `renderMarkdownWithProtectedMath()` 在把公式占位符还原成源码时调用。
 */
function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

/**
 * 作用：
 *   为公式源码生成稳定占位符，避免 Markdown 渲染阶段吞掉数学定界符。
 *
 * 关键输入输出：
 *   输入为当前公式索引；输出为仅包含字母和数字的占位符。
 *
 * 调用场景：
 *   `renderMarkdownWithProtectedMath()` 在进入 MarkdownIt 前调用。
 */
function buildMathPlaceholder(index: number): string {
  return `SLIDEMATHTOKENX${index}X`;
}

/**
 * 作用：
 *   对 slide 文本做保守清洗，兼容历史数据中的控制字符和纯公式 code fence。
 *
 * 关键输入输出：
 *   输入为原始 slide Markdown；输出为更接近 MathJax 期望定界格式的文本。
 *
 * 调用场景：
 *   `renderMarkdownWithProtectedMath()` 在正式渲染前调用。
 */
function normalizeMarkdownForMathRendering(source: string): string {
  const sanitizedSource = source.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, "");
  return sanitizedSource.replace(
    /(^|\n)```([A-Za-z0-9_-]*)[ \t]*\n([\s\S]*?)\n```(?=\n|$)/g,
    (matched: string, prefix: string, rawLanguage: string, body: string) => {
      const language = rawLanguage.trim().toLowerCase();
      if (!["", "markdown", "tex", "latex"].includes(language)) {
        return matched;
      }
      if (!looksLikePureFormulaBlock(body)) {
        return matched;
      }
      return `${prefix}\\[\n${body.trim()}\n\\]`;
    }
  );
}

/**
 * 作用：
 *   用保守启发式判断 fenced block 是否几乎可以肯定是纯公式展示块。
 *
 * 关键输入输出：
 *   输入为 fenced block 内部正文；输出为布尔值，表示是否应转换为展示公式。
 *
 * 调用场景：
 *   `normalizeMarkdownForMathRendering()` 在执行兼容改写前调用。
 */
function looksLikePureFormulaBlock(body: string): boolean {
  const lines = body
    .trim()
    .split(/\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (lines.length === 0) {
    return false;
  }
  if (!lines.some((line) => /\\[A-Za-z]+/.test(line))) {
    return false;
  }
  return lines.every(
    (line) =>
      !line.includes("[cite:") &&
      !line.includes("```") &&
      !/[\u4e00-\u9fff]/u.test(line) &&
      /^[A-Za-z0-9\\{}_^=+\-*/().,|<>\[\]&:;'%\s]+$/.test(line)
  );
}

/**
 * 作用：
 *   在交给 MarkdownIt 前保护数学定界符，并在渲染后恢复源码。
 *
 * 关键输入输出：
 *   输入为原始 Markdown；输出为保留公式源码后的 HTML 字符串。
 *
 * 调用场景：
 *   slide 侧栏和预览弹层都通过这里获取最终渲染 HTML。
 */
function renderMarkdownWithProtectedMath(source: string): string {
  const mathTokens: MathToken[] = [];
  const normalizedSource = normalizeMarkdownForMathRendering(source);
  const protectedSource = normalizedSource.replace(
    /\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$\$[\s\S]*?\$\$|\$(?:\\.|[^$\n\\])+\$/g,
    (matched: string) => {
      const placeholder = buildMathPlaceholder(mathTokens.length);
      mathTokens.push({
        placeholder,
        source: matched,
      });
      return placeholder;
    }
  );
  let html = markdown.render(protectedSource);
  for (const token of mathTokens) {
    html = html.replaceAll(token.placeholder, escapeHtml(token.source));
  }
  return html;
}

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
