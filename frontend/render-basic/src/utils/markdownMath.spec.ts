/**
 * 作用：
 *   验证 Markdown 数学公式兼容清洗工具不会破坏既有公式定界符，并能修复历史格式残留。
 *
 * 调用场景：
 *   调整 `markdownMath.ts` 的启发式规则后，通过 vitest 直接回归共享清洗逻辑。
 */

import { describe, expect, it } from "vitest";

import { normalizeMarkdownForMathRendering } from "./markdownMath";

describe("normalizeMarkdownForMathRendering", () => {
  it("不会把已定界行内公式再次包裹成嵌套公式", () => {
    const normalized = normalizeMarkdownForMathRendering(
      String.raw`频率响应 \(H(e^{j\omega})\) 对 \(\omega\) 是以 \(2\pi\) 为周期。`
    );

    expect(normalized).toContain(String.raw`\(H(e^{j\omega})\)`);
    expect(normalized).toContain(String.raw`\(\omega\)`);
    expect(normalized).toContain(String.raw`\(2\pi\)`);
    expect(normalized).not.toContain(String.raw`\(\(`);
    expect(normalized).not.toContain(String.raw`\)\)`);
  });

  it("不会把 LaTeX 命令中的反斜杠字母误当作转义换行", () => {
    const normalized = normalizeMarkdownForMathRendering(
      String.raw`公式线索：x[n]=\sum_{k\in\langle N\rangle} a_k e^{j k \omega_0 n}`
    );

    expect(normalized).toContain(String.raw`\langle N\rangle`);
    expect(normalized).not.toContain(String.raw`\langle N\)`);
    expect(normalized).not.toContain(String.raw`\(angle`);
  });
});
