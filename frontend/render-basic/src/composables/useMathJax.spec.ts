/**
 * 作用：
 *   验证 MathJax 封装会兼容普通 DOM 与 shadow DOM 中的公式重排。
 *
 * 调用场景：
 *   调整 `useMathJax.ts` 的加载、typeset 或样式注入逻辑后，通过本文件做回归验证。
 */

import { afterEach, describe, expect, it, vi } from "vitest";

import { typesetElement } from "./useMathJax";

function resolvePendingMathJaxLoad(overrides: Partial<Window["MathJax"]> = {}): void {
  const script = document.querySelector<HTMLScriptElement>(
    "script[data-mathjax-runtime='true']"
  );
  if (!script) {
    throw new Error("测试未观察到 MathJax runtime script。");
  }
  window.MathJax = {
    startup: {
      promise: Promise.resolve(),
    },
    typesetClear: vi.fn(),
    typesetPromise: vi.fn(async () => undefined),
    ...overrides,
  };
  script.dispatchEvent(new Event("load"));
}

describe("typesetElement", () => {
  afterEach(() => {
    document.body.innerHTML = "";
    document.head.innerHTML = "";
    delete window.MathJax;
    vi.restoreAllMocks();
  });

  it("会把 MathJax CHTML 样式复制到 shadow root，避免聊天气泡内公式布局散开", async () => {
    const host = document.createElement("div");
    const shadowRoot = host.attachShadow({ mode: "open" });
    const element = document.createElement("div");
    element.textContent = String.raw`\[\underbrace{x[n-1]}_{\text{过去的输入}}\]`;
    shadowRoot.appendChild(element);
    document.body.appendChild(host);

    const stylesheet = document.createElement("style");
    stylesheet.textContent = "mjx-container{display:inline-block}";
    const typesetPromise = typesetElement(element);

    resolvePendingMathJaxLoad({
      chtmlStylesheet: () => stylesheet,
    });
    await typesetPromise;

    const injectedStyle = shadowRoot.querySelector<HTMLStyleElement>(
      "style[data-mathjax-shadow-stylesheet='true']"
    );
    expect(injectedStyle?.textContent).toContain("mjx-container");
    expect(window.MathJax?.typesetClear).toHaveBeenCalledWith([element]);
    expect(window.MathJax?.typesetPromise).toHaveBeenCalledWith([element]);
  });
});
