/**
 * 作用：
 *   为 MathJax 打包产物补充最小模块声明，避免 TypeScript 在动态导入时丢失类型。
 *
 * 调用场景：
 *   `useMathJax.ts` 通过动态导入加载 `tex-mml-chtml` 组件时使用。
 */

declare module "mathjax/es5/tex-mml-chtml.js";
