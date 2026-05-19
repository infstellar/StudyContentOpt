/**
 * 作用：
 *   提供 Markdown 渲染前的数学公式兼容清洗工具，是正文、cite 证据和 slide 文本的共享入口。
 *
 * 调用场景：
 *   `MarkdownContent.vue` 与 `SlideTextContent.vue` 在交给 MarkdownIt 解析前调用。
 */

/**
 * 作用：
 *   修复后端或模型输出中残留的 JSON 风格转义，避免页面直接展示 `\n` 与 `\uXXXX`。
 *
 * 关键输入输出：
 *   输入为原始 Markdown 文本；输出为已恢复常见换行和 Unicode 字符的文本。
 *
 * 调用场景：
 *   `normalizeMarkdownForMathRendering()` 在 MarkdownIt 解析前调用。
 */
function normalizeEscapedTextArtifacts(source: string): string {
  return source
    .replace(/\\r\\n|\\n|\\r(?![A-Za-z])/g, "\n")
    .replace(/\\u([0-9a-fA-F]{4})/g, (_matched, codePoint: string) =>
      String.fromCharCode(Number.parseInt(codePoint, 16))
    );
}

/**
 * 作用：
 *   判断字符偏移是否位于已有数学定界符或代码块内，避免兼容逻辑重复改写。
 *
 * 关键输入输出：
 *   输入为字符偏移和受保护范围；输出为是否应跳过该位置。
 *
 * 调用场景：
 *   `wrapBareTexFragments()` 扫描裸 TeX 候选片段前调用。
 */
function isOffsetInsideRanges(
  offset: number,
  ranges: Array<{ start: number; end: number }>
): boolean {
  return ranges.some((range) => offset >= range.start && offset < range.end);
}

/**
 * 作用：
 *   判断候选文本区间是否与受保护 Markdown 区间相交，避免前导空格让公式保护失效。
 *
 * 关键输入输出：
 *   输入为候选区间起止偏移和受保护范围；输出为是否存在重叠。
 *
 * 调用场景：
 *   `wrapBareTexFragments()` 判断裸 TeX 候选片段是否应跳过时调用。
 */
function doesRangeOverlapProtectedRanges(
  start: number,
  end: number,
  ranges: Array<{ start: number; end: number }>
): boolean {
  return ranges.some((range) => start < range.end && end > range.start);
}

/**
 * 作用：
 *   收集不应被裸 TeX 兼容逻辑改写的 Markdown 范围。
 *
 * 关键输入输出：
 *   输入为待渲染 Markdown；输出为代码块和已定界公式的起止偏移。
 *
 * 调用场景：
 *   `wrapBareTexFragments()` 保护已有 Markdown 语义时调用。
 */
function collectProtectedMarkdownRanges(source: string): Array<{ start: number; end: number }> {
  const ranges: Array<{ start: number; end: number }> = [];
  source.replace(
    /```[\s\S]*?```|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$\$[\s\S]*?\$\$|\$(?:\\.|[^$\n\\])+\$/g,
    (matched: string, offset: number) => {
      ranges.push({ start: offset, end: offset + matched.length });
      return matched;
    }
  );
  return ranges;
}

/**
 * 作用：
 *   将裸露在普通文本中的明显 TeX 片段补上行内数学定界符。
 *
 * 关键输入输出：
 *   输入为基础清洗后的 Markdown；输出为可被后续公式保护逻辑识别的 Markdown。
 *
 * 调用场景：
 *   兼容 PPT 摘要、fragment 解释中漏写 `\(...\)` 的历史数据。
 */
function wrapBareTexFragments(source: string): string {
  const protectedRanges = collectProtectedMarkdownRanges(source);
  return source.replace(
    /[A-Za-z0-9\\{}_^=+\-*/().,|<>\[\]&;'% \tΑ-Ωα-ω]+/g,
    (matched: string, offset: number) => {
      if (
        doesRangeOverlapProtectedRanges(offset, offset + matched.length, protectedRanges) ||
        !looksLikeBareTexFragment(matched)
      ) {
        return matched;
      }
      return `\\(${normalizeGreekLettersForTex(matched.trim())}\\)`;
    }
  );
}

/**
 * 作用：
 *   修复只有 `\(` 起始、用普通右括号收尾的历史行内公式。
 *
 * 关键输入输出：
 *   输入为可能含半截数学定界符的 Markdown；输出为标准 `\(...\)` 行内公式。
 *
 * 调用场景：
 *   `normalizeMarkdownForMathRendering()` 在裸 TeX 包裹前调用，避免把 `\(` 当成公式内容。
 */
function normalizeHalfOpenInlineMath(source: string): string {
  const protectedRanges = collectCodeAndDisplayMathRanges(source);
  let normalizedSource = "";
  let index = 0;

  while (index < source.length) {
    if (source.startsWith("\\(", index) && !isOffsetInsideRanges(index, protectedRanges)) {
      const parsedFormula = parseHalfOpenInlineMath(source, index + 2);
      if (parsedFormula && looksLikeHalfOpenMathBody(parsedFormula.body)) {
        normalizedSource += `\\(${normalizeGreekLettersForTex(parsedFormula.body.trim())}\\)`;
        index = parsedFormula.endIndex + 1;
        continue;
      }
    }

    normalizedSource += source[index];
    index += 1;
  }

  return normalizedSource;
}

/**
 * 作用：
 *   收集半截行内公式修复时仍应保护的范围，不把 `\(... )` 误判为已闭合公式。
 *
 * 关键输入输出：
 *   输入为待渲染 Markdown；输出为代码块、展示公式和美元公式的起止偏移。
 *
 * 调用场景：
 *   `normalizeHalfOpenInlineMath()` 修复 `\(` 历史产物前调用。
 */
function collectCodeAndDisplayMathRanges(source: string): Array<{ start: number; end: number }> {
  const ranges: Array<{ start: number; end: number }> = [];
  source.replace(
    /```[\s\S]*?```|\\\[[\s\S]*?\\\]|\$\$[\s\S]*?\$\$|\$(?:\\.|[^$\n\\])+\$/g,
    (matched: string, offset: number) => {
      ranges.push({ start: offset, end: offset + matched.length });
      return matched;
    }
  );
  source.replace(/\\\([\s\S]*?\\\)/g, (matched: string, offset: number) => {
    ranges.push({ start: offset, end: offset + matched.length });
    return matched;
  });
  return ranges;
}

/**
 * 作用：
 *   从半截行内公式起点向后找到普通右括号结尾，并保留公式内部成对括号。
 *
 * 关键输入输出：
 *   输入为完整文本和 `\(` 后的起始偏移；输出为公式正文与结束右括号位置。
 *
 * 调用场景：
 *   `normalizeHalfOpenInlineMath()` 解析 `\(H(e^{j\omega}))` 这类历史产物时调用。
 */
function parseHalfOpenInlineMath(
  source: string,
  bodyStartIndex: number
): { body: string; endIndex: number } | null {
  let depth = 0;

  for (let index = bodyStartIndex; index < source.length; index += 1) {
    const character = source[index];

    if (character === "\n" || "。；，、,;".includes(character)) {
      return null;
    }
    if (source.startsWith("\\)", index)) {
      return null;
    }
    if (character === "(") {
      depth += 1;
      continue;
    }
    if (character !== ")") {
      continue;
    }
    if (depth === 0) {
      return {
        body: source.slice(bodyStartIndex, index),
        endIndex: index,
      };
    }
    depth -= 1;
  }

  return null;
}

/**
 * 作用：
 *   判断半截定界符中的正文是否足够像公式，避免普通转义括号被误修。
 *
 * 关键输入输出：
 *   输入为 `\(` 后到普通 `)` 前的正文；输出为是否应转换成标准行内公式。
 *
 * 调用场景：
 *   `normalizeHalfOpenInlineMath()` 决定是否接受扫描结果时调用。
 */
function looksLikeHalfOpenMathBody(body: string): boolean {
  const trimmedBody = body.trim();
  if (!trimmedBody || trimmedBody.length > 180 || /[\u4e00-\u9fff]/u.test(trimmedBody)) {
    return false;
  }
  return /\\[A-Za-z]+|[Α-Ωα-ω]|[\u{1D400}-\u{1D7FF}]|[=^_{}+\-*/]|[0-9]/u.test(
    trimmedBody
  );
}

/**
 * 作用：
 *   保守识别未加定界符但高度疑似数学公式的文本片段。
 *
 * 关键输入输出：
 *   输入为不含中文标点边界的候选片段；输出为是否需要补行内数学定界符。
 *
 * 调用场景：
 *   `wrapBareTexFragments()` 逐段扫描 Markdown 文本时调用。
 */
function looksLikeBareTexFragment(candidate: string): boolean {
  const trimmedCandidate = candidate.trim();
  if (!trimmedCandidate || !/(\\[A-Za-z]+|[Α-Ωα-ω])/.test(trimmedCandidate)) {
    return false;
  }
  if (/^(?:\\[nr]|[A-Za-z ]+)$/.test(trimmedCandidate)) {
    return false;
  }
  return (
    /[=_^]/.test(trimmedCandidate) ||
    /\\(?:frac|operatorname|left|right|omega|pi|tau|theta|alpha|beta|gamma|delta|infty|to|dot|mathbf|sin|cos|sum|int|sqrt|cdot|times)\b/.test(
      trimmedCandidate
    ) ||
    /[Α-Ωα-ω]/.test(trimmedCandidate)
  );
}

/**
 * 作用：
 *   将数学候选片段中的希腊字母统一转成 TeX 命令，避免 Unicode 残留影响 MathJax。
 *
 * 关键输入输出：
 *   输入为待包裹的数学片段；输出为优先使用 TeX 命令的公式源码。
 *
 * 调用场景：
 *   `wrapBareTexFragments()` 在补齐行内公式定界符时调用。
 */
function normalizeGreekLettersForTex(source: string): string {
  const greekLetterLookup: Record<string, string> = {
    α: "\\alpha",
    β: "\\beta",
    γ: "\\gamma",
    δ: "\\delta",
    ε: "\\epsilon",
    θ: "\\theta",
    λ: "\\lambda",
    μ: "\\mu",
    π: "\\pi",
    ρ: "\\rho",
    σ: "\\sigma",
    τ: "\\tau",
    φ: "\\phi",
    ω: "\\omega",
    Ω: "\\Omega",
  };
  return source.replace(/[Α-Ωα-ω]/g, (letter) => greekLetterLookup[letter] ?? letter);
}

/**
 * 作用：
 *   在前端渲染前做一层保守清洗，兼容历史产物中的控制字符、转义残留和纯公式 code fence。
 *
 * 关键输入输出：
 *   输入为原始 Markdown；输出为更接近 MathJax 预期定界格式的 Markdown。
 *
 * 调用场景：
 *   各 Markdown 渲染组件在提取数学占位符前调用。
 */
export function normalizeMarkdownForMathRendering(source: string): string {
  const sanitizedSource = normalizeEscapedTextArtifacts(
    source.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, "")
  );
  const sourceWithFormulaFences = sanitizedSource.replace(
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
  return wrapBareTexFragments(normalizeHalfOpenInlineMath(sourceWithFormulaFences));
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
