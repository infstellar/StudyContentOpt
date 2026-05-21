import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

/**
 * 作用：
 *   为最小 viewer 前端提供 Vue SFC 支持和本地 API 代理。
 *
 * 调用场景：
 *   `npm run dev` 与 `npm run build` 都会读取该配置。
 */
export default defineConfig({
  plugins: [
    vue({
      template: {
        compilerOptions: {
          // deep-chat 是 Web Component，需交给浏览器自定义元素运行时处理。
          isCustomElement: (tag) => tag === "deep-chat",
        },
      },
    }),
  ],
  server: {
    port: 5174,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8174",
        changeOrigin: true,
      },
      "/healthz": {
        target: "http://127.0.0.1:8174",
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: "jsdom",
  },
});
