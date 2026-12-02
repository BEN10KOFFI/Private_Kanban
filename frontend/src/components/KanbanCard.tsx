import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import clsx from "clsx";
import { useState, type FormEvent } from "react";
import type { Card } from "@/lib/kanban";

type KanbanCardProps = {
  card: Card;
  onDelete: (cardId: string) => void;
  onUpdate: (cardId: string, title: string, details: string) => Promise<boolean>;
  disabled: boolean;
};

export const KanbanCard = ({
  card,
  onDelete,
  onUpdate,
  disabled,
}: KanbanCardProps) => {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: card.id });
  const [isEditing, setIsEditing] = useState(false);
  const [title, setTitle] = useState(card.title);
  const [details, setDetails] = useState(card.details);

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
  };

  return (
    <article
      ref={setNodeRef}
      style={style}
      className={clsx(
        "rounded-2xl border border-transparent bg-white px-4 py-4 shadow-[0_12px_24px_rgba(3,33,71,0.08)]",
        "transition-all duration-150",
        isDragging && "opacity-60 shadow-[0_18px_32px_rgba(3,33,71,0.16)]"
      )}
      {...attributes}
      {...listeners}
      data-testid={`card-${card.id}`}
    >
      {isEditing ? (
        <form
          className="space-y-3"
          onPointerDown={(event) => event.stopPropagation()}
          onSubmit={async (event: FormEvent<HTMLFormElement>) => {
            event.preventDefault();
            if (!title.trim()) {
              return;
            }
            if (
              await onUpdate(card.id, title.trim(), details.trim())
            ) {
              setIsEditing(false);
            }
          }}
        >
          <input
            aria-label={`Titre de ${card.title}`}
            className="w-full rounded-xl border border-[var(--stroke)] px-3 py-2 text-sm"
            disabled={disabled}
            onChange={(event) => setTitle(event.target.value)}
            value={title}
          />
          <textarea
            aria-label={`Détails de ${card.title}`}
            className="w-full rounded-xl border border-[var(--stroke)] px-3 py-2 text-sm"
            disabled={disabled}
            onChange={(event) => setDetails(event.target.value)}
            rows={3}
            value={details}
          />
          <div className="flex gap-2">
            <button
              className="rounded-full bg-[var(--secondary-purple)] px-3 py-2 text-xs font-semibold text-white"
              disabled={disabled}
              type="submit"
            >
              Enregistrer
            </button>
            <button
              className="rounded-full border border-[var(--stroke)] px-3 py-2 text-xs font-semibold"
              disabled={disabled}
              onClick={() => {
                setTitle(card.title);
                setDetails(card.details);
                setIsEditing(false);
              }}
              type="button"
            >
              Annuler
            </button>
          </div>
        </form>
      ) : (
        <div className="flex items-start justify-between gap-3">
          <div>
            <h4 className="font-display text-base font-semibold text-[var(--navy-dark)]">
              {card.title}
            </h4>
            <p className="mt-2 text-sm leading-6 text-[var(--gray-text)]">
              {card.details}
            </p>
          </div>
          <div
            className="flex shrink-0 flex-col items-end gap-1"
            onPointerDown={(event) => event.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => {
                setTitle(card.title);
                setDetails(card.details);
                setIsEditing(true);
              }}
              disabled={disabled}
              className="rounded-full border border-transparent px-2 py-1 text-xs font-semibold text-[var(--primary-blue)] transition hover:border-[var(--stroke)]"
              aria-label={`Modifier ${card.title}`}
            >
              Modifier
            </button>
            <button
              type="button"
              onClick={() => onDelete(card.id)}
              disabled={disabled}
              className="rounded-full border border-transparent px-2 py-1 text-xs font-semibold text-[var(--gray-text)] transition hover:border-[var(--stroke)] hover:text-[var(--navy-dark)]"
              aria-label={`Supprimer ${card.title}`}
            >
              Supprimer
            </button>
          </div>
        </div>
      )}
    </article>
  );
};
