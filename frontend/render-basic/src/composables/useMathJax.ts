/**
 * 作用：
 *   统一封装 MathJax 的加载与重排能力，避免业务组件直接操作全局对象。
 *
 * 调用场景：
 *   Markdown 渲染块和未来的结构化公式组件都会通过这里触发 typeset。
 */

/**
 * 作用：
 *   使用官方 CDN 组件地址加载 MathJax，避免 Vite dev server 改写本地组件内部的
 *   worker / 动态依赖路径，导致启动阶段无法完成。
 *
 * 调用场景：
 *   `ensureMathJaxLoaded()` 在创建脚本标签时使用。
 */
const mathJaxBundleUrl = "https://cdn.jsdelivr.net/npm/mathjax@4.1.1/tex-mml-chtml.js";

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
          // `autoload` 自身会按需触发扩展加载，这里不再显式重复声明 `require`，
          // 否则会在当前组件包里重复配置前缀，导致启动阶段卡住。
          packages: { "[+]": ["ams", "newcommand", "autoload", "noundefined"] },
        },
        options: {
          skipHtmlTags: ["script", "noscript", "style", "textarea", "pre", "code"],
        },
      };
      await new Promise<void>((resolve, reject) => {
        const existingScript = document.querySelector<HTMLScriptElement>(
          "script[data-mathjax-runtime='true']"
        );
        if (existingScript) {
          if (existingScript.dataset.loaded === "true") {
            resolve();
            return;
          }
          existingScript.addEventListener("load", () => resolve(), { once: true });
          existingScript.addEventListener(
            "error",
            () => reject(new Error("MathJax 脚本加载失败。")),
            { once: true }
          );
          return;
        }

        const script = document.createElement("script");
        script.src = mathJaxBundleUrl;
        script.async = true;
        script.dataset.mathjaxRuntime = "true";
        script.addEventListener(
          "load",
          () => {
            script.dataset.loaded = "true";
            resolve();
          },
          { once: true }
        );
        script.addEventListener(
          "error",
          () => reject(new Error("MathJax 脚本加载失败。")),
          { once: true }
        );
        document.head.appendChild(script);
      });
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
