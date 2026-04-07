/**
 * 作用：
 *   挂载最小 Vue3 viewer 应用，并加载全局样式。
 *
 * 调用场景：
 *   Vite 入口文件在浏览器打开页面时自动执行。
 */

import { createApp } from "vue";

import App from "./App.vue";
import { ensureMathJaxLoaded } from "./composables/useMathJax";
import "./style.css";

/**
 * 作用：
 *   在应用启动阶段尽早加载 MathJax，避免在正文首次渲染完成后才注入脚本，
 *   导致 MathJax 默认启动流程错过页面时机而无法正确暴露 typeset 方法。
 *
 * 调用场景：
 *   Vite 入口在浏览器启动应用时执行。
 */
async function bootstrap(): Promise<void> {
  await ensureMathJaxLoaded();
  createApp(App).mount("#app");
}

void bootstrap();
