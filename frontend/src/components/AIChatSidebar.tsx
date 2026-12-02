"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  chatWithBoard,
  type ChatHistoryEntry,
} from "@/lib/boardApi";
import type { BoardData } from "@/lib/kanban";

const STORAGE_KEY = "pm-ai-chat-history-fr";

export const AIChatSidebar = ({
  onBoardUpdate,
}: {
  onBoardUpdate: (board: BoardData) => void;
}) => {
  const [history, setHistory] = useState<ChatHistoryEntry[]>([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [isSending, setIsSending] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      const saved = sessionStorage.getItem(STORAGE_KEY);
      if (saved) {
        setHistory(JSON.parse(saved) as ChatHistoryEntry[]);
      }
    } catch {
      setHistory([]);
    }
  }, []);

  useEffect(() => {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(history));
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [history]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const prompt = message.trim();
    if (!prompt || isSending) {
      return;
    }

    setMessage("");
    setError("");
    setIsSending(true);
    const nextHistory: ChatHistoryEntry[] = [
      ...history,
      { role: "user", content: prompt },
    ];
    setHistory(nextHistory);

    try {
      const result = await chatWithBoard(prompt, history.slice(-20));
      setHistory([
        ...nextHistory,
        { role: "assistant", content: result.message },
      ]);
      if (result.updates.length > 0) {
        onBoardUpdate(result.board);
      }
    } catch (chatError) {
      setError(
        chatError instanceof TypeError
          ? "Impossible de joindre l’assistant. Vérifiez votre connexion et réessayez."
          : chatError instanceof Error
            ? chatError.message
            : "La demande à l’assistant a échoué."
      );
    } finally {
      setIsSending(false);
    }
  };

  return (
    <aside
      aria-label="Assistant IA"
      className="flex h-[300px] flex-col rounded-[28px] border border-[var(--stroke)] bg-white/90 p-5 shadow-[var(--shadow)] backdrop-blur"
    >
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.25em] text-[var(--gray-text)]">
          Assistant IA
        </p>
        <h2 className="mt-2 text-xl font-semibold text-[var(--navy-dark)]">
          Discussion sur le tableau
        </h2>
      </div>

      <div
        ref={listRef}
        aria-live="polite"
        className="mt-3 flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto"
      >
        {history.length === 0 && (
          <p className="rounded-2xl bg-[var(--surface)] px-4 py-3 text-sm leading-6 text-[var(--gray-text)]">
            Posez une question sur le tableau ou demandez de créer, modifier,
            déplacer ou supprimer une carte.
          </p>
        )}
        {history.map((entry, index) => (
          <p
            key={`${entry.role}-${index}`}
            className={
              entry.role === "user"
                ? "ml-8 rounded-2xl bg-[var(--primary-blue)] px-4 py-3 text-sm text-white"
                : "mr-8 rounded-2xl border border-[var(--stroke)] bg-[var(--surface)] px-4 py-3 text-sm leading-6 text-[var(--navy-dark)]"
            }
          >
            {entry.content}
          </p>
        ))}
        {isSending && (
          <p role="status" className="text-sm text-[var(--gray-text)]">
            Réflexion en cours…
          </p>
        )}
        {error && (
          <p role="alert" className="text-sm font-medium text-red-700">
            {error}
          </p>
        )}
      </div>

      <form className="mt-4 flex gap-2" onSubmit={handleSubmit}>
        <label className="sr-only" htmlFor="ai-chat-message">
          Envoyer un message à l’assistant
        </label>
        <input
          id="ai-chat-message"
          className="min-w-0 flex-1 rounded-xl border border-[var(--stroke)] bg-[var(--surface)] px-3 py-3 text-sm outline-none focus:border-[var(--primary-blue)]"
          disabled={isSending}
          onChange={(event) => setMessage(event.target.value)}
          placeholder="Posez une question ou modifiez le tableau"
          value={message}
        />
        <button
          className="rounded-xl bg-[var(--secondary-purple)] px-4 py-3 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60"
          disabled={isSending || !message.trim()}
          type="submit"
        >
          Envoyer
        </button>
      </form>
    </aside>
  );
};
