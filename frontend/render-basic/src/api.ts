import type { ViewerMaterial, ViewerMaterialSummary } from "./types";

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
