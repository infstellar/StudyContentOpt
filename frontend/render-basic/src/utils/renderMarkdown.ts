/**
 * 作用：
 *   提供项目统一的 Markdown + 数学公式保护渲染函数，
 *   让正文、slide 文本和提问聊天区共享同一套公式兼容逻辑。
 *
 * 调用场景：
 *   Vue 组件在把 Markdown 插入 `v-html` 或 deep-chat `html` 响应前调用。
 */

import MarkdownIt from "markdown-it";

import { normalizeMarkdownForMathRendering } from "./markdownMath";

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
export function escapeHtml(value: string): string {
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
  return `MATHTOKENX${index}X`;
}

/**
 * 作用：
 *   在交给 MarkdownIt 前保护数学定界符，并在渲染后恢复源码。
 *
 * 关键输入输出：
 *   输入为原始 Markdown；输出为保留公式源码后的 HTML 字符串。
 *
 * 调用场景：
 *   正文、slide 侧栏和提问聊天区都通过这里获取最终渲染 HTML。
 */
export function renderMarkdownWithProtectedMath(source: string): string {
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
