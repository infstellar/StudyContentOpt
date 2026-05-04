import type {
  QuestionConversationDetail,
  QuestionConversationSummary,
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
    throw new Error(`Request failed: ${response.status} ${response.statusText}`);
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
