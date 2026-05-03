import type {
  SubmitQuestionPayload,
  SubmitQuestionResponse,
  ViewerMaterial,
  ViewerMaterialSummary,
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
