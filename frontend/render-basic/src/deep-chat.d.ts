/**
 * 作用：
 *   为 Vue 模板中的 deep-chat 自定义元素补充最小 DOM 类型。
 *
 * 调用场景：
 *   App 组件把 connect、history 等对象直接绑定到 deep-chat 元素时使用。
 */

import type { DeepChat } from "deep-chat/dist/deepChat";

declare module "vue" {
  export interface GlobalComponents {
    "deep-chat": DeepChat;
  }
}

