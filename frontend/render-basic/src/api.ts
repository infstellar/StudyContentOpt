import type {
  QuestionConversationDetail,
  QuestionConversationListResponse,
  QuestionConversationSummary,
  QuestionChatStreamEvent,
  ManualStrategyInvocationRequest,
  ManualStrategyInvocationResponse,
  SubmitQuestionPayload,
  SubmitQuestionResponse,
  ViewerMaterial,
  ViewerMaterialSummary,
  ViewerTextPolishingRequest,
  ViewerTextPolishingResponse,
} from "./types";

/**
 * 作用：
 *   封装 viewer API 请求，避免页面组件直接拼接接口地址和解析细节。
 *
 * 调用场景：
 *   主页面初始化材料列表、切换材料详情时调用。
 */
async function requestJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status} ${response.statusText}`);
  }
  return (await response.json()) as T;
}

/**
 * 作用：
 *   发起带 JSON body 的 viewer API 请求。
 *
 * 调用场景：
 *   提交用户主动提问等写接口调用。
 */
async function postJson<T>(path: string, payload: unknown): Promise<T> {
  const response = await fetch(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    let errorMessage = `${response.status} ${response.statusText}`;
    if (detail && typeof detail === "object" && "detail" in detail) {
      if (typeof detail.detail === "string") {
        errorMessage = detail.detail;
      } else if (
        detail.detail &&
        typeof detail.detail === "object" &&
        "error_message" in detail.detail &&
        typeof detail.detail.error_message === "string"
      ) {
        errorMessage = detail.detail.error_message;
      } else {
        errorMessage = JSON.stringify(detail.detail);
      }
    }
    throw new Error(errorMessage);
  }
  return (await response.json()) as T;
}

/**
 * 作用：
 *   读取后端返回的学习材料摘要列表。
 *
 * 调用场景：
 *   页面首次加载时调用。
 */
export function fetchMaterialSummaries(): Promise<ViewerMaterialSummary[]> {
  return requestJson<ViewerMaterialSummary[]>("/api/materials");
}

/**
 * 作用：
 *   读取某个材料的 viewer 详情。
 *
 * 调用场景：
 *   用户选择材料后调用。
 */
export function fetchViewerMaterial(materialKey: string): Promise<ViewerMaterial> {
  return requestJson<ViewerMaterial>(`/api/materials/${materialKey}`);
}

/**
 * 作用：
 *   提交阅读流中的单次用户提问。
 *
 * 调用场景：
 *   section 或 cite 详情中的提问面板提交时调用。
 */
export function submitQuestion(
  payload: SubmitQuestionPayload
): Promise<SubmitQuestionResponse> {
  return postJson<SubmitQuestionResponse>("/api/questions", payload);
}

/**
 * 作用：
 *   调用流式提问接口，并把 SSE 事件解析成前端可逐步消费的异步序列。
 *
 * 调用场景：
 *   deep-chat 自定义 handler 提交问题时调用，用增量事件驱动消息流更新。
 */
export async function* streamQuestionChat(
  payload: SubmitQuestionPayload
): AsyncGenerator<QuestionChatStreamEvent> {
  const response = await fetch("/api/question-chat/stream", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(
      detail && typeof detail === "object" && "detail" in detail
        ? String(detail.detail)
        : `${response.status} ${response.statusText}`
    );
  }
  if (!response.body) {
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() ?? "";
      for (const part of parts) {
        const event = parseQuestionChatSseEvent(part);
        if (event) {
          yield event;
        }
      }
      if (done) {
        break;
      }
    }
    const finalEvent = parseQuestionChatSseEvent(buffer);
    if (finalEvent) {
      yield finalEvent;
    }
  } finally {
    reader.releaseLock();
  }
}

/**
 * 作用：
 *   从单个 SSE event block 中提取 JSON data。
 *
 * 调用场景：
 *   `streamQuestionChat()` 读取网络流后解析服务端事件时调用。
 */
function parseQuestionChatSseEvent(rawEvent: string): QuestionChatStreamEvent | null {
  const dataLines = rawEvent
    .split(/\r?\n/)
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice("data:".length).trimStart());
  if (dataLines.length === 0) {
    return null;
  }
  return JSON.parse(dataLines.join("\n")) as QuestionChatStreamEvent;
}

/**
 * 作用：
 *   读取某个 section 当前唯一历史会话摘要。
 *
 * 调用场景：
 *   section 旁的历史会话入口打开前调用。
 */
export function fetchSectionQuestionConversation(
  materialKey: string,
  sectionId: string
): Promise<QuestionConversationSummary | null> {
  return requestJson<QuestionConversationSummary | null>(
    `/api/materials/${materialKey}/sections/${sectionId}/question-conversation`
  );
}

/**
 * 作用：
 *   读取当前课程材料版本下的全部问答会话摘要。
 *
 * 调用场景：
 *   提问工作区打开、发送消息后刷新左侧历史栏，或页面刷新恢复历史列表时调用。
 */
export function fetchMaterialQuestionConversations(
  materialKey: string
): Promise<QuestionConversationListResponse> {
  return requestJson<QuestionConversationListResponse>(
    `/api/materials/${materialKey}/question-conversations`
  );
}

/**
 * 作用：
 *   读取单个会话的完整消息流。
 *
 * 调用场景：
 *   前端需要在右侧面板回读历史消息并继续追问时调用。
 */
export function fetchQuestionConversationDetail(
  conversationId: string
): Promise<QuestionConversationDetail> {
  return requestJson<QuestionConversationDetail>(
    `/api/question-conversations/${conversationId}`
  );
}

/**
 * 作用：
 *   请求后端对当前 viewer 可见文本执行一次按需润色。
 *
 * 调用场景：
 *   section / cite 来源的单目标润色和全局润色阅读模式都会调用。
 */
export function requestTextPolishing(
  payload: ViewerTextPolishingRequest
): Promise<ViewerTextPolishingResponse> {
  return postJson<ViewerTextPolishingResponse>("/api/text-polish", payload);
}

/**
 * 作用：
 *   主动调用一次手动策略，目前第一版只支持绘图解释。
 *
 * 调用场景：
 *   section 工具栏中的“主动调用策略”入口提交时调用。
 */
export function invokeManualStrategy(
  payload: ManualStrategyInvocationRequest
): Promise<ManualStrategyInvocationResponse> {
  return postJson<ManualStrategyInvocationResponse>("/api/manual-strategy-invocations", payload);
}
