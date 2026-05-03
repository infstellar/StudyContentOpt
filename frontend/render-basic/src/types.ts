/**
 * 作用：
 *   定义前端读取 viewer API 时使用的最小类型，
 *   让页面渲染逻辑保持简单且类型清晰。
 *
 * 调用场景：
 *   API 请求封装、主页面状态和 Markdown/slide 渲染都会复用这里的类型。
 */

export interface ViewerMaterialSummary {
  key: string;
  title: string;
  path_label: string;
  period_count: number;
  section_count: number;
}

export interface InteractionContext {
  material_id: string;
  period_id?: string | null;
  section_id?: string | null;
  slide_instance_id?: string | null;
  slide_id?: string | null;
  anchor_type: "section" | "slide" | "material";
}

export interface ViewerCitationSpan {
  start: number;
  end: number;
  cite_ids: string[];
}

export interface ViewerFaqStructuredPayload {
  kind: "faq";
  question: string;
  answer: string;
}

export interface ViewerQuizOptionPayload {
  option_id: string;
  text: string;
}

export interface ViewerQuizQuestionPayload {
  question_id: string;
  question_type: "single_choice";
  prompt: string;
  options: ViewerQuizOptionPayload[];
  correct_option_id: string;
  hint?: string | null;
  explanation: string;
}

export interface ViewerQuizStructuredPayload {
  kind: "quiz";
  title: string;
  purpose?: string | null;
  questions: ViewerQuizQuestionPayload[];
}

export type ViewerStructuredPayload = ViewerFaqStructuredPayload | ViewerQuizStructuredPayload;

export interface ViewerCitationSubtitleSource {
  subtitle_id: string;
  start_ts: number;
  end_ts: number;
  text: string;
  explanation?: string | null;
  omission_reason?: string | null;
}

export interface ViewerCitationSlideSource {
  slide_id: string;
  page_index: number;
  image_url?: string | null;
  vlm_summary: string;
  extracted_text: string;
  visual_entities: string[];
  formula_notes: string[];
}

export interface ViewerCompanionBlock {
  period_id: string;
  title: string;
  content: string;
  renderer_type: string;
  default_collapsed: boolean;
}

export interface ViewerCourseOverview {
  content: string;
  source_period_ids: string[];
  generated_at?: string | null;
}

export interface ViewerCitationSource {
  cite_id: string;
  strategy_name: string;
  source_tag?: string | null;
  content_type?: string | null;
  category_label?: string | null;
  preview_text: string;
  full_text: string;
  structured_payload?: ViewerStructuredPayload | null;
  source_subtitle_ids?: string[];
  source_slide_ids?: string[];
  source_subtitles?: ViewerCitationSubtitleSource[];
  source_slides?: ViewerCitationSlideSource[];
}

export interface ViewerSection {
  section_id: string;
  period_id?: string | null;
  placement: string;
  order: number;
  content: string;
  content_with_cite?: string | null;
  renderer_type: string;
  default_collapsed: boolean;
  source_tag?: string | null;
  content_type?: string | null;
  citation_spans: ViewerCitationSpan[];
  citation_sources: ViewerCitationSource[];
  source_fragment_ids: string[];
  source_strategies: string[];
  source_tags: string[];
  interaction_context: InteractionContext;
}

export interface ViewerQuizInteractiveBlock {
  kind: "quiz";
  block_id: string;
  period_id: string;
  cite_id: string;
  title: string;
  structured_payload: ViewerQuizStructuredPayload;
  citation_source: ViewerCitationSource;
}

export type ViewerInteractiveBlock = ViewerQuizInteractiveBlock;

export interface ViewerSlide {
  slide_instance_id: string;
  period_id: string;
  slide_id: string;
  page_index: number;
  image_url?: string | null;
  source_file_url?: string | null;
  slide_type: string;
  visual_content_type: string;
  extracted_text: string;
  vlm_summary: string;
  visual_entities: string[];
  formula_notes: string[];
  renderer_type: string;
  interaction_context: InteractionContext;
}

export interface ViewerPeriodMetadata {
  period_id: string;
  actual_duration_seconds: number;
  output_text_unit_count: number;
  estimated_duration_seconds: number;
  text_count_method: string;
  duration_estimation_method: string;
}

export interface ViewerPeriod {
  period_id: string;
  title: string;
  teaching_goal: string;
  period_summary: string;
  topic_tags: string[];
  metadata?: ViewerPeriodMetadata | null;
  companion_block?: ViewerCompanionBlock | null;
  sections: ViewerSection[];
  interactive_blocks?: ViewerInteractiveBlock[];
  slides: ViewerSlide[];
}

export interface ViewerMaterial {
  api_version: string;
  material_key: string;
  material_id: string;
  title: string;
  capabilities: {
    question: boolean;
    feedback: boolean;
    annotation: boolean;
  };
  course_overview?: ViewerCourseOverview | null;
  before_all_sections: ViewerSection[];
  periods: ViewerPeriod[];
  after_all_sections: ViewerSection[];
  source_coverage: Record<string, string | number | boolean>;
  generation_metadata: Record<string, string | number | boolean>;
}

export interface SubmitQuestionPayload {
  material_key: string;
  question_text: string;
  anchor: {
    anchor_type: "material" | "section" | "fragment" | "cite" | "slide" | "interactive_block";
    period_id?: string | null;
    section_id?: string | null;
    cite_id?: string | null;
    fragment_source_id?: string | null;
    slide_instance_id?: string | null;
    slide_id?: string | null;
    interactive_block_id?: string | null;
  };
  selected_text?: string | null;
  context_excerpt?: string | null;
}

export interface SubmitQuestionResponse {
  question_id: string;
  answer: {
    status: "answered" | "failed";
    content: string;
    error_message?: string | null;
  };
}
