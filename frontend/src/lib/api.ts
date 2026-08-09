import axios from "axios";

const baseURL = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";

export const api = axios.create({
  baseURL: `${baseURL}/api/v1`,
  headers: { "Content-Type": "application/json" },
});

export type SourceType = "rss" | "web" | "api" | "manual";

export type Source = {
  id: number;
  name: string;
  url: string | null;
  type: SourceType | string;
  config: Record<string, unknown>;
  enabled: boolean;
  last_fetched_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
};

export type SourceCreate = {
  name: string;
  url?: string | null;
  type?: SourceType | string;
  config?: Record<string, unknown>;
  enabled?: boolean;
};

export type Article = {
  id: number;
  source_id: number;
  external_id: string;
  url: string | null;
  title: string;
  content_type: string;
  ingest_kind: string;
  published_at: string | null;
  fetched_at: string | null;
  language: string | null;
  status: string;
  llm_rubric_id?: number | null;
  llm_confidence?: number | null;
  human_rubric_id?: number | null;
  reviewed_by_human: boolean;
};

export type ArticleRubric = {
  rubric_id: number;
  name: string;
  color: string | null;
  source: "llm" | "human" | "retrieval_candidate" | string;
  confidence: number | null;
  rank: number | null;
};

export type ArticleDetail = Article & {
  guid: string | null;
  content_raw: string | null;
  content_clean: string | null;
  error_message: string | null;
  llm_entities?: any;
  human_entities?: any;
  rubrics?: ArticleRubric[];
  created_at: string;
  updated_at: string;
};

export type ArticleSearchHit = Article & {
  similarity: number;
};

export type PipelineStage = "extract" | "filter" | "embed" | "dedupe" | "label";

export type ArticleExportParams = {
  reviewed_only?: boolean;
  published_from?: string;
  published_to?: string;
  rubric_ids?: number[];
  fields?: string[];
  fmt?: "jsonl" | "csv";
};

export type ReprocessBulkResult = {
  dispatched: number;
  from_stage: string;
  skipped: { id: number; reason: string }[];
};

export type Rubric = {
  id: number;
  name: string;
  description: string | null;
  color: string | null;
  enabled: boolean;
  sort_order: number;
};

export const sourcesApi = {
  list: () => api.get<Source[]>("/sources").then((r) => r.data),
  apiPresets: () => api.get<Record<string, Record<string, unknown>>>("/sources/api-presets").then((r) => r.data),
  create: (data: SourceCreate) => api.post<Source>("/sources", data).then((r) => r.data),
  update: (id: number, data: Partial<SourceCreate>) =>
    api.patch<Source>(`/sources/${id}`, data).then((r) => r.data),
  remove: (id: number) => api.delete(`/sources/${id}`).then((r) => r.data),
  fetch: (id: number, params?: { limit?: number }) =>
    api.post(`/sources/${id}/fetch`, null, { params }).then((r) => r.data),
  fetchAll: (params?: { limit?: number }) => api.post("/sources/fetch-all", null, { params }).then((r) => r.data),
};

export type ArticlesStats = {
  total: number;
  by_status: Record<string, number>;
  by_content_type?: Record<string, number>;
  by_ingest_kind?: Record<string, number>;
  reviewed_count: number;
  reviewed_labeled_count: number;
  unreviewed_labeled_count: number;
};

export type ClassMetricRow = {
  label: number | string;
  name: string;
  support: number;
  predicted: number;
  tp: number;
  fp: number;
  fn: number;
  precision: number;
  recall: number;
  f1: number;
};

export type ArticleMetrics = {
  rubric: {
    reviewed_total: number;
    accuracy: number;
    macro_f1: number;
    per_class: ClassMetricRow[];
    confusion: Record<string, Record<string, number>>;
  };
  ner: {
    documents: number;
    micro_precision: number;
    micro_recall: number;
    micro_f1: number;
    per_type: ClassMetricRow[];
  };
};

export type DocumentImportResult = {
  article_id: number;
  source_id: number;
  external_id: string;
  status: string;
};

export const documentsApi = {
  importFile: (
    file: File,
    opts?: { title?: string; content_type?: string; source_id?: number }
  ) => {
    const form = new FormData();
    form.append("file", file);
    if (opts?.title) form.append("title", opts.title);
    if (opts?.content_type) form.append("content_type", opts.content_type);
    if (opts?.source_id != null) form.append("source_id", String(opts.source_id));
    return api
      .post<DocumentImportResult>("/documents/import", form, {
        headers: { "Content-Type": "multipart/form-data" },
      })
      .then((r) => r.data);
  },
  createText: (data: { title: string; text: string; content_type?: string; source_id?: number }) =>
    api.post<DocumentImportResult>("/documents", data).then((r) => r.data),
};

export const articlesApi = {
  list: (params?: {
    source_id?: number;
    status?: string;
    status_in?: string;
    rubric_id?: number;
    reviewed?: boolean;
    sort?: "published_desc" | "confidence_asc";
    limit?: number;
    offset?: number;
  }) => api.get<Article[]>("/articles", { params }).then((r) => r.data),
  search: (q: string, params?: { limit?: number; min_similarity?: number }) =>
    api
      .get<ArticleSearchHit[]>("/articles/search", { params: { q, ...params } })
      .then((r) => r.data),
  similar: (id: number, params?: { limit?: number; min_similarity?: number }) =>
    api.get<ArticleSearchHit[]>(`/articles/${id}/similar`, { params }).then((r) => r.data),
  reprocessOne: (id: number, from_stage: PipelineStage) =>
    api
      .post<{ article_id: number; from_stage: string; dispatched: number; status?: string }>(
        `/articles/${id}/reprocess`,
        { from_stage }
      )
      .then((r) => r.data),
  reprocessBulk: (ids: number[], from_stage: PipelineStage) =>
    api
      .post<ReprocessBulkResult>("/articles/reprocess-bulk", { ids, from_stage })
      .then((r) => r.data),
  stats: () => api.get<ArticlesStats>("/articles/stats").then((r) => r.data),
  metrics: () => api.get<ArticleMetrics>("/articles/metrics").then((r) => r.data),
  get: (id: number) => api.get<ArticleDetail>(`/articles/${id}`).then((r) => r.data),
  review: (id: number, payload: { action: "approve" | "reject"; rubric_id?: number | null; entities?: any }) =>
    api.post(`/articles/${id}/review`, payload).then((r) => r.data),
  setRubrics: (id: number, rubric_ids: number[]) =>
    api
      .put<ArticleRubric[]>(`/articles/${id}/rubrics`, { rubric_ids })
      .then((r) => r.data),
  removeRubric: (id: number, rubric_id: number) =>
    api.delete(`/articles/${id}/rubrics/${rubric_id}`).then((r) => r.data),
  remove: (id: number) => api.delete(`/articles/${id}`).then((r) => r.data),
  removeBulk: (params: { confirm: true; status_eq?: string; status_in?: string; source_id?: number }) =>
    api.delete(`/articles`, { params }).then((r) => r.data as { deleted: number }),
  reviewBulk: (ids: number[], payload: { action: "approve" | "reject"; rubric_id?: number | null }) =>
    api.post<{ updated: number }>("/articles/review-bulk", { ids, ...payload }).then((r) => r.data),
  exportUrl: (params?: ArticleExportParams) => {
    const p = new URLSearchParams();
    if (params?.reviewed_only !== undefined) p.set("reviewed_only", String(params.reviewed_only));
    if (params?.fmt) p.set("fmt", params.fmt);
    if (params?.published_from) p.set("published_from", params.published_from);
    if (params?.published_to) p.set("published_to", params.published_to);
    if (params?.rubric_ids?.length) p.set("rubric_ids", params.rubric_ids.join(","));
    if (params?.fields?.length) p.set("fields", params.fields.join(","));
    return `${api.defaults.baseURL}/articles/export?${p.toString()}`;
  },
};

export const rubricsApi = {
  list: () => api.get<Rubric[]>("/rubrics").then((r) => r.data),
  create: (data: Omit<Rubric, "id">) => api.post<Rubric>("/rubrics", data).then((r) => r.data),
  update: (id: number, data: Partial<Omit<Rubric, "id">>) =>
    api.patch<Rubric>(`/rubrics/${id}`, data).then((r) => r.data),
  remove: (id: number) => api.delete(`/rubrics/${id}`).then((r) => r.data),
};

export type KeywordListKind = "stopword" | "required";
export type PromptTemplateKey = "article_labeling";

export type KeywordList = {
  id: number;
  name: string;
  kind: KeywordListKind;
  words: string[];
  enabled: boolean;
};

export const keywordListsApi = {
  list: () => api.get<KeywordList[]>("/keyword-lists").then((r) => r.data),
  create: (data: Omit<KeywordList, "id">) =>
    api.post<KeywordList>("/keyword-lists", data).then((r) => r.data),
  update: (id: number, data: Partial<Omit<KeywordList, "id">>) =>
    api.patch<KeywordList>(`/keyword-lists/${id}`, data).then((r) => r.data),
  remove: (id: number) => api.delete(`/keyword-lists/${id}`).then((r) => r.data),
};

export type PromptTemplate = {
  id: number;
  key: PromptTemplateKey | string;
  version: number;
  system_prompt: string;
  user_template: string;
  is_active: boolean;
};

export const systemApi = {
  labelingStatus: () =>
    api.get<{ paused: boolean }>("/system/labeling/status").then((r) => r.data),
  labelingPause: () =>
    api.post<{ paused: boolean; requeued?: number }>("/system/labeling/pause").then((r) => r.data),
  labelingResume: () =>
    api.post<{ paused: boolean; requeued?: number }>("/system/labeling/resume").then((r) => r.data),
  collectorConfig: () =>
    api
      .get<{ enabled: boolean; interval_minutes: number; max_entries_per_source: number | null; last_run_at: string | null }>(
        "/system/collector/config"
      )
      .then((r) => r.data),
  collectorUpdate: (data: { enabled?: boolean; interval_minutes?: number; max_entries_per_source?: number }) =>
    api
      .patch<{ enabled: boolean; interval_minutes: number; max_entries_per_source: number | null; last_run_at: string | null }>(
        "/system/collector/config",
        data
      )
      .then((r) => r.data),
};

export type AssistantSource = {
  n: number;
  article_id: number;
  title: string;
  url: string | null;
  source_id: number;
  published_at: string | null;
  similarity: number;
  used: boolean;
};

export type AssistantAnswer = {
  answer: string;
  has_answer: boolean;
  sources: AssistantSource[];
};

export type AssistantAskParams = {
  question: string;
  top_k?: number;
  min_similarity?: number;
  rubric_id?: number | null;
  reviewed_only?: boolean;
  date_from?: string | null;
  date_to?: string | null;
};

export const assistantApi = {
  ask: (params: AssistantAskParams) =>
    api.post<AssistantAnswer>("/assistant/ask", params).then((r) => r.data),
};

export const promptsApi = {
  list: () => api.get<PromptTemplate[]>("/prompts").then((r) => r.data),
  get: (key: PromptTemplateKey | string) =>
    api.get<PromptTemplate>(`/prompts/${key}`).then((r) => r.data),
  activate: (key: PromptTemplateKey | string, version: number) =>
    api.post<PromptTemplate>(`/prompts/${key}/activate/${version}`).then((r) => r.data),
  createVersion: (
    key: PromptTemplateKey | string,
    data: { system_prompt: string; user_template: string; activate?: boolean }
  ) => api.post<PromptTemplate>(`/prompts/${key}/versions`, data).then((r) => r.data),
  update: (
    key: PromptTemplateKey | string,
    version: number,
    data: Partial<Pick<PromptTemplate, "system_prompt" | "user_template" | "is_active">>
  ) => api.patch<PromptTemplate>(`/prompts/${key}/${version}`, data).then((r) => r.data),
};
