import axios from "axios";

const baseURL = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";

export const api = axios.create({
  baseURL: `${baseURL}/api/v1`,
  headers: { "Content-Type": "application/json" },
});

export type Source = {
  id: number;
  name: string;
  url: string;
  type: string;
  enabled: boolean;
  last_fetched_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
};

export type SourceCreate = {
  name: string;
  url: string;
  type?: string;
  enabled?: boolean;
};

export type Article = {
  id: number;
  source_id: number;
  url: string;
  title: string;
  published_at: string | null;
  fetched_at: string | null;
  language: string | null;
  status: string;
};

export type ArticleDetail = Article & {
  guid: string | null;
  content_raw: string | null;
  content_clean: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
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
  create: (data: SourceCreate) => api.post<Source>("/sources", data).then((r) => r.data),
  update: (id: number, data: Partial<SourceCreate>) =>
    api.patch<Source>(`/sources/${id}`, data).then((r) => r.data),
  remove: (id: number) => api.delete(`/sources/${id}`).then((r) => r.data),
  fetch: (id: number) => api.post(`/sources/${id}/fetch`).then((r) => r.data),
  fetchAll: () => api.post("/sources/fetch-all").then((r) => r.data),
};

export const articlesApi = {
  list: (params?: { source_id?: number; status?: string; limit?: number; offset?: number }) =>
    api.get<Article[]>("/articles", { params }).then((r) => r.data),
  get: (id: number) => api.get<ArticleDetail>(`/articles/${id}`).then((r) => r.data),
};

export const rubricsApi = {
  list: () => api.get<Rubric[]>("/rubrics").then((r) => r.data),
  create: (data: Omit<Rubric, "id">) => api.post<Rubric>("/rubrics", data).then((r) => r.data),
  update: (id: number, data: Partial<Omit<Rubric, "id">>) =>
    api.patch<Rubric>(`/rubrics/${id}`, data).then((r) => r.data),
  remove: (id: number) => api.delete(`/rubrics/${id}`).then((r) => r.data),
};
