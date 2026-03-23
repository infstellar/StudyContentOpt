/**
 * 作用：
 *   挂载最小 Vue3 viewer 应用，并加载全局样式。
 *
 * 调用场景：
 *   Vite 入口文件在浏览器打开页面时自动执行。
 */

import { createApp } from "vue";

import App from "./App.vue";
import "./style.css";

createApp(App).mount("#app");
