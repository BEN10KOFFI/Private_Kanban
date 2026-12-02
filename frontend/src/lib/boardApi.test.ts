import { afterEach, describe, expect, it, vi } from "vitest";
import { chatWithBoard, getBoard } from "@/lib/boardApi";

describe("boardApi", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("explains when an outdated backend returns HTML instead of JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("<!DOCTYPE html>", {
          status: 404,
          headers: { "Content-Type": "text/html; charset=utf-8" },
        })
      )
    );

    await expect(getBoard()).rejects.toThrow(
      "Le serveur a renvoyé une réponse non JSON pour /api/board (HTTP 404). Redémarrez l’application avec .\\scripts\\start.ps1 pour reconstruire le serveur."
    );
  });

  it("posts a chat message and history to the AI route", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          message: "No updates needed.",
          updates: [],
          board: { columns: [], cards: {} },
        }),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }
      )
    );
    vi.stubGlobal("fetch", fetchMock);

    await chatWithBoard("How many cards?", [
      { role: "assistant", content: "Eight cards." },
    ]);

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/ai/chat",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          message: "How many cards?",
          history: [{ role: "assistant", content: "Eight cards." }],
        }),
      })
    );
  });
});
