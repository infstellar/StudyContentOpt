/**
 * 作用：
 *   统一封装 MathJax 的加载与重排能力，避免业务组件直接操作全局对象。
 *
 * 调用场景：
 *   Markdown 渲染块和未来的结构化公式组件都会通过这里触发 typeset。
 */

interface MathJaxGlobal {
  startup?: {
    promise?: Promise<void>;
  };
  typesetClear?: (elements?: HTMLElement[]) => void;
  typesetPromise?: (elements?: HTMLElement[]) => Promise<void>;
  tex?: Record<string, unknown>;
  options?: Record<string, unknown>;
}

declare global {
  interface Window {
    MathJax?: MathJaxGlobal;
  }
}

let loadPromise: Promise<void> | null = null;

/**
 * 作用：
 *   懒加载 MathJax 运行时，并等待其启动完成。
 *
 * 调用场景：
 *   第一次对正文或公式块执行 typeset 前调用。
 */
export async function ensureMathJaxLoaded(): Promise<void> {
  if (!loadPromise) {
    loadPromise = (async () => {
      window.MathJax = {
        tex: {
          inlineMath: [
            ["$", "$"],
            ["\\(", "\\)"],
          ],
          displayMath: [
            ["$$", "$$"],
            ["\\[", "\\]"],
          ],
          packages: { "[+]": ["ams", "newcommand", "require", "autoload", "noundefined"] },
        },
        options: {
          skipHtmlTags: ["script", "noscript", "style", "textarea", "pre", "code"],
        },
      };
      await import("mathjax/es5/tex-mml-chtml.js");
      await window.MathJax?.startup?.promise;
    })();
  }
  await loadPromise;
}

/**
 * 作用：
 *   对指定容器执行 MathJax 重新排版。
 *
 * 调用场景：
 *   Markdown HTML 更新后调用。
 */
export async function typesetElement(element: HTMLElement | null): Promise<void> {
  if (!element) {
    return;
  }
  await ensureMathJaxLoaded();
  window.MathJax?.typesetClear?.([element]);
  await window.MathJax?.typesetPromise?.([element]);
}
