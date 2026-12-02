import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, vi } from "vitest";
import { initialData, type BoardData } from "@/lib/kanban";
import {
  createCard,
  deleteCard,
  getBoard,
  moveCard,
  renameColumn,
  updateCard,
  chatWithBoard,
} from "@/lib/boardApi";
import { KanbanBoard } from "@/components/KanbanBoard";

vi.mock("@/lib/boardApi", () => ({
  createCard: vi.fn(),
  deleteCard: vi.fn(),
  getBoard: vi.fn(),
  moveCard: vi.fn(),
  renameColumn: vi.fn(),
  updateCard: vi.fn(),
  chatWithBoard: vi.fn(),
}));

let serverBoard: BoardData;
let nextCardId: number;

describe("KanbanBoard", () => {
  beforeEach(() => {
    serverBoard = structuredClone(initialData);
    nextCardId = 1;
    vi.mocked(getBoard).mockImplementation(async () => serverBoard);
    vi.mocked(renameColumn).mockImplementation(async (columnId, title) => {
      serverBoard = {
        ...serverBoard,
        columns: serverBoard.columns.map((column) =>
          column.id === columnId ? { ...column, title } : column
        ),
      };
      return { id: columnId, title };
    });
    vi.mocked(createCard).mockImplementation(
      async (columnId, title, details) => {
        const id = `card-new-${nextCardId++}`;
        serverBoard = {
          ...serverBoard,
          cards: { ...serverBoard.cards, [id]: { id, title, details } },
          columns: serverBoard.columns.map((column) =>
            column.id === columnId
              ? { ...column, cardIds: [...column.cardIds, id] }
              : column
          ),
        };
        return { id, title, details };
      }
    );
    vi.mocked(updateCard).mockImplementation(
      async (cardId, title, details) => {
        serverBoard = {
          ...serverBoard,
          cards: { ...serverBoard.cards, [cardId]: { id: cardId, title, details } },
        };
        return serverBoard.cards[cardId];
      }
    );
    vi.mocked(deleteCard).mockImplementation(async (cardId) => {
      const cards = Object.fromEntries(
        Object.entries(serverBoard.cards).filter(([id]) => id !== cardId)
      );
      serverBoard = {
        cards,
        columns: serverBoard.columns.map((column) => ({
          ...column,
          cardIds: column.cardIds.filter((id) => id !== cardId),
        })),
      };
    });
    vi.mocked(moveCard).mockResolvedValue(serverBoard);
      vi.mocked(chatWithBoard).mockResolvedValue({
        message: "Le tableau est prêt.",
        updates: [],
        board: serverBoard,
      });
    });

  it("renders five columns", async () => {
    render(<KanbanBoard />);
    expect(await screen.findAllByTestId(/column-/i)).toHaveLength(5);
  });

  it("saves a renamed column", async () => {
    render(<KanbanBoard />);
    const column = await screen.findByTestId("column-col-backlog");
    const input = within(column).getByLabelText("Nom de la colonne");
    await userEvent.clear(input);
    await userEvent.type(input, "Nouveau nom");
    await userEvent.tab();
    expect(renameColumn).toHaveBeenCalledWith("col-backlog", "Nouveau nom");
    expect(await screen.findByDisplayValue("Nouveau nom")).toBeVisible();
  });

  it("creates and deletes a card through the API", async () => {
    render(<KanbanBoard />);
    const column = await screen.findByTestId("column-col-backlog");
    const addButton = within(column).getByRole("button", {
      name: /ajouter une carte/i,
    });
    await userEvent.click(addButton);

    await userEvent.type(
      within(column).getByPlaceholderText(/titre de la carte/i),
      "Nouvelle carte"
    );
    await userEvent.type(
      within(column).getByPlaceholderText(/détails/i),
      "Notes"
    );
    await userEvent.click(within(column).getByRole("button", { name: /ajouter la carte/i }));

    expect(await within(column).findByText("Nouvelle carte")).toBeVisible();
    expect(createCard).toHaveBeenCalledWith(
      "col-backlog",
      "Nouvelle carte",
      "Notes"
    );
    await userEvent.click(
      within(column).getByRole("button", { name: /supprimer nouvelle carte/i })
    );
    expect(deleteCard).toHaveBeenCalledWith("card-new-1");
    expect(await within(column).queryByText("Nouvelle carte")).not.toBeInTheDocument();
  });

  it("saves card edits through the API", async () => {
    render(<KanbanBoard />);
    const card = await screen.findByTestId("card-card-1");
    await userEvent.click(
      within(card).getByRole("button", {
        name: "Modifier Définir les axes de la feuille de route",
      })
    );
    await userEvent.clear(
      within(card).getByRole("textbox", {
        name: "Titre de Définir les axes de la feuille de route",
      })
    );
    await userEvent.type(
      within(card).getByRole("textbox", {
        name: "Titre de Définir les axes de la feuille de route",
      }),
      "Feuille de route actualisée"
    );
    await userEvent.click(within(card).getByRole("button", { name: "Enregistrer" }));

    expect(updateCard).toHaveBeenCalledWith(
      "card-1",
      "Feuille de route actualisée",
      initialData.cards["card-1"].details
    );
    const updatedCard = await screen.findByTestId("card-card-1");
    expect(
      await within(updatedCard).findByText("Feuille de route actualisée")
    ).toBeVisible();
  });

  it("reports API errors and keeps the board visible", async () => {
    vi.mocked(renameColumn).mockRejectedValueOnce(
      new Error("Échec de l’enregistrement.")
    );
    render(<KanbanBoard />);
    const column = await screen.findByTestId("column-col-backlog");
    const input = within(column).getByLabelText("Nom de la colonne");
    await userEvent.clear(input);
    await userEvent.type(input, "Nouveau nom");
    await userEvent.tab();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Échec de l’enregistrement."
    );
    expect(screen.getAllByTestId(/column-/i)).toHaveLength(5);
  });

  it("sends chat history and refreshes AI board updates", async () => {
    const updatedBoard: BoardData = structuredClone(serverBoard);
    updatedBoard.columns = updatedBoard.columns.map((column) =>
      column.id === "col-backlog"
        ? { ...column, title: "Prêt" }
        : column
    );
    vi.mocked(chatWithBoard).mockResolvedValueOnce({
      message: "La colonne À faire a été renommée Prêt.",
      updates: [
        {
          type: "rename_column",
          column_id: "col-backlog",
          title: "Prêt",
        },
      ],
      board: updatedBoard,
    });

    render(<KanbanBoard />);
    await screen.findByTestId("column-col-backlog");
    await userEvent.type(
      screen.getByLabelText("Envoyer un message à l’assistant"),
      "Renommer À faire en Prêt"
    );
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));

    expect(chatWithBoard).toHaveBeenCalledWith(
      "Renommer À faire en Prêt",
      []
    );
    expect(
      await screen.findByText("La colonne À faire a été renommée Prêt.")
    ).toBeVisible();
    await waitFor(() =>
      expect(
        within(screen.getByTestId("column-col-backlog")).getByLabelText(
          "Nom de la colonne"
        )
      ).toHaveValue("Prêt")
    );
  });

  it("shows a retry action when the board cannot be loaded", async () => {
    vi.mocked(getBoard)
      .mockRejectedValueOnce(new Error("Serveur indisponible."))
      .mockResolvedValueOnce(initialData);
    render(<KanbanBoard />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Serveur indisponible."
    );
    await userEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByTestId("column-col-backlog")).toBeVisible();
  });
});
