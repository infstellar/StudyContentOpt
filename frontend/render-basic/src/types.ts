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
  course_id: string;
  course_name: string;
  lesson_id?: string | null;
  lesson_order?: number | null;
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

export interface ViewerAuxiliarySubtitleItem {
  subtitle_id: string;
  period_id: string;
  period_title: string;
  start_ts: number;
  end_ts: number;
  text: string;
  marker: string;
  source_chunk_id: string;
  source_chunk_summary?: string | null;
}

export interface ViewerAuxiliaryEntry {
  entry_id: string;
  title: string;
  kind: "marked_subtitles";
  items: ViewerAuxiliarySubtitleItem[];
}

export interface ViewerAuxiliarySidebar {
  label: string;
  entries: ViewerAuxiliaryEntry[];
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
  planned_section_id?: string | null;
  section_role?: string | null;
  learning_goal?: string | null;
  citation_spans: ViewerCitationSpan[];
  citation_sources: ViewerCitationSource[];
  source_subtitle_ids?: string[];
  source_slide_ids?: string[];
  section_subtitles?: ViewerCitationSubtitleSource[];
  source_fragment_ids: string[];
  source_contribution_ids?: string[];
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

export interface ViewerPlannedSection {
  section_id: string;
  period_id: string;
  order: number;
  title: string;
  learning_goal: string;
  section_role: string;
  topic_label?: string | null;
  facets: string[];
  source_subtitle_ids: string[];
  source_slide_ids: string[];
  boundary_rationale: string;
}

export interface ViewerPeriodSectionPlan {
  period_id: string;
  sections: ViewerPlannedSection[];
}

export interface ViewerAdaptivePeriodBlock {
  block_id: string;
  period_id: string;
  placement: string;
  purpose: string;
  content: string;
  anchor_section_id?: string | null;
  insertion_after_section_id?: string | null;
  insertion_before_section_id?: string | null;
  base_section_ids: string[];
  interaction_type?: string | null;
  is_derived: boolean;
  source_subtitle_ids: string[];
  source_slide_ids: string[];
  source_fragment_ids: string[];
}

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
  section_plan?: ViewerPeriodSectionPlan | null;
  sections: ViewerSection[];
  interactive_blocks?: ViewerInteractiveBlock[];
  adaptive_blocks?: ViewerAdaptivePeriodBlock[];
  slides: ViewerSlide[];
}

export interface ViewerMaterial {
  api_version: string;
  material_key: string;
  material_id: string;
  material_fingerprint: string;
  title: string;
  capabilities: {
    question: boolean;
    feedback: boolean;
    annotation: boolean;
    text_polishing: boolean;
    text_polishing_min_length: number;
    manual_strategy_invocation: boolean;
    available_manual_strategies: string[];
  };
  course_overview?: ViewerCourseOverview | null;
  auxiliary_sidebar: ViewerAuxiliarySidebar;
  before_all_sections: ViewerSection[];
  periods: ViewerPeriod[];
  after_all_sections: ViewerSection[];
  source_coverage: Record<string, string | number | boolean>;
  generation_metadata: Record<string, string | number | boolean>;
}

export interface SubmitQuestionPayload {
  material_key: string;
  question_text: string;
  conversation_id?: string | null;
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
  conversation_id: string;
  question_id: string;
  answer: {
    status: "answered" | "failed";
    content: string;
    error_message?: string | null;
  };
}

export type QuestionChatStreamEvent =
  | {
      type: "delta";
      text: string;
    }
  | {
      type: "done";
      conversation_id: string;
      question_id: string;
      content: string;
      answer_status: "answered" | "failed";
    }
  | {
      type: "error";
      error_message: string;
    };

export interface QuestionConversationSummary {
  conversation_id: string;
  material_key: string;
  material_id: string;
  material_fingerprint: string;
  message_count: number;
  created_at: string;
  updated_at: string;
  anchor: SubmitQuestionPayload["anchor"];
  preview_text?: string | null;
}

export interface QuestionConversationListResponse {
  material_key: string;
  material_fingerprint: string;
  items: QuestionConversationSummary[];
}

export interface QuestionConversationMessage {
  message_id: string;
  question_id: string;
  answer_id?: string | null;
  role: "user" | "assistant";
  message_order: number;
  content: string;
  answer_status?: "answered" | "failed" | null;
  created_at: string;
}

export interface QuestionConversationDetail extends QuestionConversationSummary {
  messages: QuestionConversationMessage[];
}

export interface ViewerTextPolishingRequest {
  target_type: "section" | "fragment" | "period_summary";
  target_id: string;
  source_text: string;
  source_hash: string;
}

export interface ViewerTextPolishingResponse {
  target_type: "section" | "fragment" | "period_summary";
  target_id: string;
  source_hash: string;
  status: "success" | "error";
  polished_text?: string | null;
  cache_hit: boolean;
  error_code?: "disabled" | "empty_text" | "text_too_short" | "model_error" | null;
  error_message?: string | null;
}

export interface ManualStrategyAnchor {
  anchor_type: "material" | "section" | "fragment" | "cite" | "slide" | "interactive_block";
  period_id?: string | null;
  section_id?: string | null;
  cite_id?: string | null;
  fragment_source_id?: string | null;
  slide_instance_id?: string | null;
  slide_id?: string | null;
  interactive_block_id?: string | null;
}

export interface ManualStrategyInvocationRequest {
  material_key: string;
  material_fingerprint: string;
  strategy_name: "drawing_explanation";
  anchor: ManualStrategyAnchor;
  selected_text?: string | null;
  drawing_instructions?: string | null;
}

export interface DrawingExplanationResultPayload {
  kind: "drawing_explanation";
  strategy_name: "drawing_explanation";
  material_key: string;
  material_id: string;
  material_fingerprint: string;
  anchor: ManualStrategyAnchor;
  title: string;
  prompt_summary: string;
  image_url: string;
  artifact_path: string;
  model_name: string;
  selected_text?: string | null;
  drawing_instructions?: string | null;
  created_at: string;
}

export interface ManualStrategyInvocationResponse {
  strategy_name: "drawing_explanation";
  material_key: string;
  material_fingerprint: string;
  anchor: ManualStrategyAnchor;
  status: "success" | "error";
  cache_hit: boolean;
  result?: DrawingExplanationResultPayload | null;
  error_code?:
    | "unsupported_strategy"
    | "invalid_anchor"
    | "stale_context"
    | "configuration_error"
    | "model_error"
    | "unsupported_image_generation"
    | null;
  error_message?: string | null;
  created_at: string;
}
