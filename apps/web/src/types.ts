export interface Provider {
  id: string;
  name: string;
  adapter_type: string;
  base_url: string;
  enabled: boolean;
  privacy_notes: string;
  api_key_configured?: boolean;
  configuration_status?: string;
  live_calls_allowed?: boolean;
}

export interface ModelConfig {
  id: string;
  provider_id: string;
  model_name: string;
  display_name: string;
  context_window_tokens: number;
  supports_tools: boolean;
  supports_json_schema: boolean;
  supports_seed: boolean;
  input_cost_per_million: number | null;
  output_cost_per_million: number | null;
  pricing_effective_date: string;
  enabled: boolean;
}

export interface ResearchCase {
  id: string;
  title: string;
  research_question: string;
  hypothesis: string;
  motivation: string;
  status: string;
  conclusion_summary: string;
  limitations: string;
}

export interface TaskSet {
  id: string;
  name: string;
  description: string;
  task_category: string;
  source_type: string;
  version: string;
  hash: string;
  task_count?: number;
}

export interface TaskItem {
  id: string;
  task_set_id: string;
  external_id: string;
  input_payload: Record<string, unknown>;
  expected_output: Record<string, unknown>;
  rubric_notes: string;
  difficulty: string;
  tags: string[];
}

export interface Experiment {
  id: string;
  research_case_id: string;
  name: string;
  design_type: string;
  hypothesis: string;
  status: string;
  task_set_id: string;
  repeats_per_cell: number;
  budget_limit_usd: number;
  estimated_cost_usd: number;
  actual_cost_usd: number;
  model_ids: string[];
}

export interface PromptVariant {
  id: string;
  experiment_id: string;
  name: string;
  technique_type: string;
  system_message: string;
  developer_message: string;
  user_message_template: string;
  examples: Record<string, unknown>[];
  output_schema: Record<string, unknown>;
  notes: string;
  version: string;
  hash: string;
}

export interface EvaluationResult {
  id: string;
  metrics: Record<string, number | boolean | string | string[] | null>;
  overall_score: number;
}

export interface JudgeResult {
  id: string;
  evaluation_id: string;
  run_id: string | null;
  compared_run_a_id: string | null;
  compared_run_b_id: string | null;
  judge_provider_id: string;
  judge_model_id: string;
  blinded_labels: Record<string, string>;
  rubric_scores: Record<string, number>;
  overall_score: number;
  preference: "A" | "B" | "tie" | string;
  confidence: number;
  reasoning_summary: string;
  latency_ms: number;
  token_usage?: {
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    estimated_cost_usd: number;
  } | null;
  judge_model?: ModelConfig | null;
}

export interface RunRecord {
  id: string;
  experiment_id: string;
  task_item_id: string;
  prompt_variant_id: string;
  provider_id: string;
  model_id: string;
  status: string;
  rendered_prompt_hash: string;
  request_payload: Record<string, unknown>;
  response_payload: Record<string, unknown>;
  repetition_index: number;
  latency_ms: number | null;
  task_item?: TaskItem;
  prompt_variant?: PromptVariant;
  model?: ModelConfig;
  output?: {
    raw_text: string;
    parsed_json: Record<string, unknown> | null;
    refusal_detected: boolean;
  } | null;
  token_usage?: {
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    estimated_cost_usd: number;
  } | null;
  evaluation?: EvaluationResult | null;
  judge_results?: JudgeResult[];
  error?: {
    error_type: string;
    message: string;
  } | null;
}

export interface JudgeSummary {
  judge_result_count: number;
  average_overall_score: number;
  average_confidence: number;
  preference_counts: Record<string, number>;
  estimated_cost_usd: number;
  total_tokens: number;
}

export interface RunSummary {
  total: number;
  pending: number;
  running: number;
  succeeded: number;
  failed: number;
  canceled: number;
  cost_so_far: number;
  total_tokens: number;
  judge?: JudgeSummary;
}

export interface ExperimentResults {
  experiment: Experiment;
  summary: RunSummary;
  aggregate: Record<string, number>;
  by_variant: Record<string, Record<string, number>>;
  judge_summary: JudgeSummary;
  judge_results: JudgeResult[];
  runs: RunRecord[];
  comparisons: Array<{
    task_item_id: string;
    task_input: Record<string, unknown>;
    left: RunRecord;
    right: RunRecord;
    judge_result?: JudgeResult | null;
  }>;
}

export interface LogRecord {
  id: string;
  entity_type: string;
  entity_id: string;
  level: string;
  message: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface Artifact {
  id: string;
  artifact_type: string;
  path: string;
  size_bytes: number;
  created_at: string;
}

export interface Bootstrap {
  health: {
    status: string;
    database: string;
    local_only: boolean;
    provider_key_status: Record<string, boolean>;
    live_provider_calls_allowed: boolean;
  };
  research_cases: ResearchCase[];
  task_sets: TaskSet[];
  experiments: Experiment[];
  providers: Provider[];
  models: ModelConfig[];
  default_research_case_id: string | null;
  default_experiment_id: string | null;
}
