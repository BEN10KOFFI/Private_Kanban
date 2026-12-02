"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  DndContext,
  DragOverlay,
  PointerSensor,
  useSensor,
  useSensors,
  closestCorners,
  pointerWithin,
  type CollisionDetection,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { KanbanColumn } from "@/components/KanbanColumn";
import { KanbanCardPreview } from "@/components/KanbanCardPreview";
import { AIChatSidebar } from "@/components/AIChatSidebar";
import {
  createCard as createCardRequest,
  deleteCard as deleteCardRequest,
  getBoard,
  moveCard as moveCardRequest,
  renameColumn as renameColumnRequest,
  updateCard as updateCardRequest,
} from "@/lib/boardApi";
import { moveCard, type BoardData } from "@/lib/kanban";

const detectCollisions: CollisionDetection = (args) => {
  const pointerCollisions = pointerWithin(args);
  return pointerCollisions.length > 0
    ? pointerCollisions
    : closestCorners(args);
};

export const KanbanBoard = ({ onLogout }: { onLogout?: () => void }) => {
  const [board, setBoard] = useState<BoardData | null>(null);
  const [activeCardId, setActiveCardId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const mutationInProgress = useRef(false);

  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: { distance: 6 },
    })
  );

  const refreshBoard = useCallback(async () => {
    const updatedBoard = await getBoard();
    setBoard(updatedBoard);
    return updatedBoard;
  }, []);

  const loadBoard = useCallback(async () => {
    setIsLoading(true);
    setError("");
    try {
      await refreshBoard();
    } catch (loadError) {
      setError(errorMessage(loadError));
    } finally {
      setIsLoading(false);
    }
  }, [refreshBoard]);

  useEffect(() => {
    void loadBoard();
  }, [loadBoard]);

  const runMutation = useCallback(
    async (operation: () => Promise<unknown>): Promise<boolean> => {
      if (mutationInProgress.current) {
        return false;
      }

      mutationInProgress.current = true;
      setIsSaving(true);
      setError("");
      try {
        await operation();
        await refreshBoard();
        return true;
      } catch (mutationError) {
        let message = errorMessage(mutationError);
        try {
          await refreshBoard();
        } catch (refreshError) {
          message += ` Échec de l’actualisation du tableau : ${errorMessage(refreshError)}`;
        }
        setError(message);
        return false;
      } finally {
        mutationInProgress.current = false;
        setIsSaving(false);
      }
    },
    [refreshBoard]
  );

  const cardsById = useMemo(() => board?.cards ?? {}, [board?.cards]);

  const handleDragStart = (event: DragStartEvent) => {
    setActiveCardId(event.active.id as string);
  };

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    setActiveCardId(null);

    if (!over || active.id === over.id || !board) {
      return;
    }

    const cardId = String(active.id);
    const nextColumns = moveCard(board.columns, cardId, String(over.id));
    const destination = nextColumns.find((column) =>
      column.cardIds.includes(cardId)
    );
    if (!destination) {
      return;
    }
    const source = board.columns.find((column) =>
      column.cardIds.includes(cardId)
    );
    const unchanged = board.columns.every((column, index) =>
      column.cardIds.every(
        (id, cardIndex) => id === nextColumns[index]?.cardIds[cardIndex]
      )
    );
    if (unchanged || !source) {
      return;
    }

    const position = destination.cardIds.indexOf(cardId);
    void runMutation(() => moveCardRequest(cardId, destination.id, position));
  };

  const handleRenameColumn = (columnId: string, title: string) => {
    return runMutation(() => renameColumnRequest(columnId, title));
  };

  const handleAddCard = (
    columnId: string,
    title: string,
    details: string
  ) => {
    return runMutation(() =>
      createCardRequest(columnId, title, details || "Aucun détail pour le moment.")
    );
  };

  const handleDeleteCard = (_columnId: string, cardId: string) => {
    void runMutation(() => deleteCardRequest(cardId));
  };

  const handleUpdateCard = (
    cardId: string,
    title: string,
    details: string
  ) => {
    return runMutation(() => updateCardRequest(cardId, title, details));
  };

  const activeCard = activeCardId ? cardsById[activeCardId] : null;

  if (isLoading && !board) {
    return (
      <main className="grid min-h-screen place-items-center px-6 text-sm text-[var(--gray-text)]">
        <p role="status">Chargement de votre tableau…</p>
      </main>
    );
  }

  if (!board) {
    return (
      <main className="grid min-h-screen place-items-center px-6">
        <section className="max-w-md text-center">
          <p className="text-sm text-red-700" role="alert">
            {error || "Impossible de charger votre tableau."}
          </p>
          <button
            className="mt-4 rounded-xl bg-[var(--secondary-purple)] px-5 py-3 text-sm font-semibold text-white"
            onClick={() => void loadBoard()}
            type="button"
          >
            Réessayer
          </button>
        </section>
      </main>
    );
  }

  return (
    <div className="relative overflow-hidden">
      <div className="pointer-events-none absolute left-0 top-0 h-[420px] w-[420px] -translate-x-1/3 -translate-y-1/3 rounded-full bg-[radial-gradient(circle,_rgba(32,157,215,0.25)_0%,_rgba(32,157,215,0.05)_55%,_transparent_70%)]" />
      <div className="pointer-events-none absolute bottom-0 right-0 h-[520px] w-[520px] translate-x-1/4 translate-y-1/4 rounded-full bg-[radial-gradient(circle,_rgba(117,57,145,0.18)_0%,_rgba(117,57,145,0.05)_55%,_transparent_75%)]" />

      <main className="relative mx-auto flex min-h-screen max-w-[1500px] flex-col gap-10 px-6 pb-16 pt-12">
        <header className="flex flex-col gap-6 rounded-[32px] border border-[var(--stroke)] bg-white/80 p-8 shadow-[var(--shadow)] backdrop-blur">
          {(error || isSaving) && (
            <div className="flex flex-wrap items-center justify-between gap-3" aria-live="polite">
              {error ? (
                <p className="text-sm font-medium text-red-700" role="alert">
                  {error}
                </p>
              ) : (
                <p className="text-sm text-[var(--gray-text)]" role="status">
                  Enregistrement du tableau…
                </p>
              )}
              {error && (
                <button
                  className="rounded-lg border border-[var(--stroke)] px-3 py-2 text-sm font-semibold text-[var(--navy-dark)]"
                  onClick={() => void loadBoard()}
                  type="button"
                >
                  Actualiser le tableau
                </button>
              )}
            </div>
          )}
          <div className="grid items-stretch gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
            <div className="flex min-h-[300px] flex-col justify-between">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.35em] text-[var(--gray-text)]">
                  Tableau Kanban
                </p>
                <h1 className="mt-3 font-display text-4xl font-semibold text-[var(--navy-dark)]">
                  Studio Kanban
                </h1>
                <p className="mt-3 max-w-xl text-sm leading-6 text-[var(--gray-text)]">
                  Gardez une vue claire sur l’avancement. Renommez les colonnes,
                  déplacez les cartes et ajoutez des notes en toute simplicité.
                </p>
              </div>
              <div className="mt-6 flex flex-wrap items-start justify-between gap-4">
                <div className="rounded-2xl border border-[var(--stroke)] bg-[var(--surface)] px-5 py-4">
                  <p className="text-xs font-semibold uppercase tracking-[0.25em] text-[var(--gray-text)]">
                    Priorité
                  </p>
                  <p className="mt-2 text-lg font-semibold text-[var(--primary-blue)]">
                    Un tableau. Cinq colonnes. L’essentiel.
                  </p>
                </div>
                {onLogout && (
                  <button
                    className="rounded-xl border border-[var(--stroke)] px-4 py-3 text-sm font-semibold text-[var(--navy-dark)] transition hover:bg-[var(--surface)]"
                    onClick={onLogout}
                    type="button"
                  >
                    Se déconnecter
                  </button>
                )}
              </div>
            </div>
            <AIChatSidebar
              onBoardUpdate={(updatedBoard) => setBoard(updatedBoard)}
            />
          </div>
        </header>

        <div className="w-full">
          <DndContext
            sensors={sensors}
            collisionDetection={detectCollisions}
            onDragStart={handleDragStart}
            onDragEnd={handleDragEnd}
          >
            <section className="grid gap-4 md:grid-cols-2 lg:grid-cols-5">
              {board.columns.map((column) => (
                <KanbanColumn
                  key={`${column.id}-${column.title}`}
                  column={column}
                  cards={column.cardIds.map((cardId) => board.cards[cardId])}
                  onRename={handleRenameColumn}
                  onAddCard={handleAddCard}
                  onDeleteCard={handleDeleteCard}
                  onUpdateCard={handleUpdateCard}
                  disabled={isSaving}
                />
              ))}
            </section>
            <DragOverlay>
              {activeCard ? (
                <div className="w-[260px]">
                  <KanbanCardPreview card={activeCard} />
                </div>
              ) : null}
            </DragOverlay>
          </DndContext>
        </div>
      </main>
    </div>
  );
};

const errorMessage = (error: unknown) =>
  error instanceof TypeError
    ? "Impossible de joindre le serveur. Vérifiez votre connexion et réessayez."
    : error instanceof Error
      ? error.message
      : "Une erreur inattendue s’est produite.";
