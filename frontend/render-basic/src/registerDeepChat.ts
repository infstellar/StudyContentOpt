/**
 * 作用：
 *   在浏览器中按环境注册 `deep-chat` 自定义元素，
 *   测试环境则提供一个轻量 stub，避免 jsdom 执行第三方组件内部渲染逻辑。
 *
 * 调用场景：
 *   `App.vue` 启动时导入，确保模板里的 `<deep-chat>` 始终可用。
 */

import type { DeepChat } from "deep-chat/dist/deepChat";

interface DeepChatHandlerSignals {
  onResponse: (response: {
    text?: string;
    html?: string;
    error?: string;
    overwrite?: boolean;
  }) => Promise<void>;
  onOpen: () => void;
  onClose: () => void;
  stopClicked: {
    listener: () => void;
  };
  newUserMessage: {
    listener: (body: unknown) => void;
  };
}

interface DeepChatConnectConfig {
  handler: (body: unknown, signals: DeepChatHandlerSignals) => Promise<void>;
  stream?: {
    simulation?: boolean;
    partialRender?: boolean;
  };
}

interface DeepChatStubElement extends HTMLElement {
  connect?: DeepChatConnectConfig;
  history?: Array<{ role?: string; text?: string; html?: string }>;
  auxiliaryStyle?: string;
}

/**
 * 作用：
 *   在测试环境注册无副作用的 deep-chat stub，保留 handler/history 等属性形状。
 *
 * 调用场景：
 *   Vitest/jsdom 启动时调用，避免真实 deep-chat 在测试环境执行内部渲染。
 */
function registerDeepChatStub(): void {
  if (customElements.get("deep-chat")) {
    return;
  }
  class DeepChatStub extends HTMLElement implements DeepChatStubElement {}
  customElements.define("deep-chat", DeepChatStub);
}

if (import.meta.env.VITEST) {
  registerDeepChatStub();
} else {
  void import("deep-chat");
}
