import type { BoardData, Card } from "@/lib/kanban";

const request = async <T>(url: string, init?: RequestInit): Promise<T> => {
  const response = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
    cache: "no-store",
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    throw new Error(
      `Le serveur a renvoyé une réponse non JSON pour ${url} (HTTP ${response.status}). Redémarrez l’application avec .\\scripts\\start.ps1 pour reconstruire le serveur.`
    );
  }

  const body: unknown = await response.json();
  if (!response.ok) {
    const detail =
      typeof body === "object" &&
      body !== null &&
      "detail" in body &&
      typeof body.detail === "string"
        ? body.detail
        : `La requête a échoué (statut ${response.status}).`;
    throw new Error(detail);
  }

  return body as T;
};

const jsonRequest = (method: string, body: unknown): RequestInit => ({
  method,
  body: JSON.stringify(body),
});

export const getBoard = () => request<BoardData>("/api/board");

export const renameColumn = (columnId: string, title: string) =>
  request(`/api/columns/${encodeURIComponent(columnId)}`, {
    ...jsonRequest("PATCH", { title }),
  });

export const createCard = (
  columnId: string,
  title: string,
  details: string
) =>
  request<Card>(
    `/api/columns/${encodeURIComponent(columnId)}/cards`,
    jsonRequest("POST", { title, details })
  );

export const updateCard = (cardId: string, title: string, details: string) =>
  request<Card>(
    `/api/cards/${encodeURIComponent(cardId)}`,
    jsonRequest("PATCH", { title, details })
  );

export const moveCard = (
  cardId: string,
  columnId: string,
  position: number
) =>
  request<BoardData>(
    `/api/cards/${encodeURIComponent(cardId)}/move`,
    jsonRequest("PATCH", { column_id: columnId, position })
  );

export const deleteCard = (cardId: string) =>
  request<void>(`/api/cards/${encodeURIComponent(cardId)}`, {
    method: "DELETE",
  });

export type ChatHistoryEntry = {
  role: "user" | "assistant";
  content: string;
};

export type AIChatResponse = {
  message: string;
  updates: unknown[];
  board: BoardData;
};

export const chatWithBoard = (
  message: string,
  history: ChatHistoryEntry[]
) =>
  request<AIChatResponse>(
    "/api/ai/chat",
    jsonRequest("POST", { message, history })
  );
