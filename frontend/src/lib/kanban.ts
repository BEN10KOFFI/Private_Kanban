export type Card = {
  id: string;
  title: string;
  details: string;
};

export type Column = {
  id: string;
  title: string;
  cardIds: string[];
};

export type BoardData = {
  columns: Column[];
  cards: Record<string, Card>;
};

export const initialData: BoardData = {
  columns: [
    { id: "col-backlog", title: "À faire", cardIds: ["card-1", "card-2"] },
    { id: "col-discovery", title: "Découverte", cardIds: ["card-3"] },
    {
      id: "col-progress",
      title: "En cours",
      cardIds: ["card-4", "card-5"],
    },
    { id: "col-review", title: "À réviser", cardIds: ["card-6"] },
    { id: "col-done", title: "Terminé", cardIds: ["card-7", "card-8"] },
  ],
  cards: {
    "card-1": {
      id: "card-1",
      title: "Définir les axes de la feuille de route",
      details: "Élaborer les priorités trimestrielles avec leurs impacts et indicateurs.",
    },
    "card-2": {
      id: "card-2",
      title: "Recueillir les retours clients",
      details: "Examiner les demandes au support, les notes commerciales et les retours de résiliation.",
    },
    "card-3": {
      id: "card-3",
      title: "Prototyper la vue analytique",
      details: "Esquisser la mise en page initiale du tableau de bord et ses principaux niveaux de détail.",
    },
    "card-4": {
      id: "card-4",
      title: "Harmoniser les statuts",
      details: "Uniformiser les noms des colonnes et le ton du tableau.",
    },
    "card-5": {
      id: "card-5",
      title: "Concevoir les cartes",
      details: "Améliorer la hiérarchie et l’espacement pour parcourir rapidement les listes.",
    },
    "card-6": {
      id: "card-6",
      title: "Tester les micro-interactions",
      details: "Vérifier les états au survol, à la sélection et pendant le chargement.",
    },
    "card-7": {
      id: "card-7",
      title: "Publier la page marketing",
      details: "Texte final approuvé et ressources graphiques livrées.",
    },
    "card-8": {
      id: "card-8",
      title: "Clôturer le sprint d’intégration",
      details: "Rédiger les notes de version et les partager en interne.",
    },
  },
};

const isColumnId = (columns: Column[], id: string) =>
  columns.some((column) => column.id === id);

const findColumnId = (columns: Column[], id: string) => {
  if (isColumnId(columns, id)) {
    return id;
  }
  return columns.find((column) => column.cardIds.includes(id))?.id;
};

export const moveCard = (
  columns: Column[],
  activeId: string,
  overId: string
): Column[] => {
  const activeColumnId = findColumnId(columns, activeId);
  const overColumnId = findColumnId(columns, overId);

  if (!activeColumnId || !overColumnId) {
    return columns;
  }

  const activeColumn = columns.find((column) => column.id === activeColumnId);
  const overColumn = columns.find((column) => column.id === overColumnId);

  if (!activeColumn || !overColumn) {
    return columns;
  }

  const isOverColumn = isColumnId(columns, overId);

  if (activeColumnId === overColumnId) {
    if (isOverColumn) {
      const nextCardIds = activeColumn.cardIds.filter(
        (cardId) => cardId !== activeId
      );
      nextCardIds.push(activeId);
      return columns.map((column) =>
        column.id === activeColumnId
          ? { ...column, cardIds: nextCardIds }
          : column
      );
    }

    const oldIndex = activeColumn.cardIds.indexOf(activeId);
    const newIndex = activeColumn.cardIds.indexOf(overId);

    if (oldIndex === -1 || newIndex === -1 || oldIndex === newIndex) {
      return columns;
    }

    const nextCardIds = [...activeColumn.cardIds];
    nextCardIds.splice(oldIndex, 1);
    nextCardIds.splice(newIndex, 0, activeId);

    return columns.map((column) =>
      column.id === activeColumnId
        ? { ...column, cardIds: nextCardIds }
        : column
    );
  }

  const activeIndex = activeColumn.cardIds.indexOf(activeId);
  if (activeIndex === -1) {
    return columns;
  }

  const nextActiveCardIds = [...activeColumn.cardIds];
  nextActiveCardIds.splice(activeIndex, 1);

  const nextOverCardIds = [...overColumn.cardIds];
  if (isOverColumn) {
    nextOverCardIds.push(activeId);
  } else {
    const overIndex = overColumn.cardIds.indexOf(overId);
    const insertIndex = overIndex === -1 ? nextOverCardIds.length : overIndex;
    nextOverCardIds.splice(insertIndex, 0, activeId);
  }

  return columns.map((column) => {
    if (column.id === activeColumnId) {
      return { ...column, cardIds: nextActiveCardIds };
    }
    if (column.id === overColumnId) {
      return { ...column, cardIds: nextOverCardIds };
    }
    return column;
  });
};
