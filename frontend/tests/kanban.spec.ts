import { expect, test } from "@playwright/test";

const signIn = async (page: import("@playwright/test").Page) => {
  await page.getByLabel("Nom d’utilisateur").fill("user");
  await page.getByLabel("Mot de passe").fill("password");
  await page.getByRole("button", { name: "Se connecter" }).click();
};

test("requires valid credentials and keeps sign-in for the browser session", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", "fr");
  await expect(page.getByRole("heading", { name: "Bon retour" })).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(0);

  await page.getByLabel("Nom d’utilisateur").fill("invalid");
  await page.getByLabel("Mot de passe").fill("password");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.locator("p[role='alert']")).toHaveText(
    "Nom d’utilisateur ou mot de passe incorrect."
  );
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(0);

  await page.getByLabel("Nom d’utilisateur").fill("user");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByRole("heading", { name: "Studio Kanban" })).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(5);

  await page.reload();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(5);
});

test("signs out and returns to the login form", async ({ page }) => {
  await page.goto("/");
  await signIn(page);
  await page.getByRole("button", { name: "Se déconnecter" }).click();

  await expect(page.getByRole("heading", { name: "Bon retour" })).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(0);
});

test("adds and removes a card through the backend", async ({ page }) => {
  await page.goto("/");
  await signIn(page);
  const firstColumn = page.locator('[data-testid^="column-"]').first();
  await firstColumn.getByRole("button", { name: /ajouter une carte/i }).click();
  await firstColumn.getByPlaceholder("Titre de la carte").fill("Carte Playwright");
  await firstColumn.getByPlaceholder("Détails").fill("Ajoutée par le test navigateur.");
  await firstColumn.getByRole("button", { name: /ajouter la carte/i }).click();
  await expect(firstColumn.getByText("Carte Playwright")).toBeVisible();
  await firstColumn
    .getByRole("button", { name: "Supprimer Carte Playwright", exact: true })
    .click();
  await expect(firstColumn.getByText("Carte Playwright")).toHaveCount(0);
});

test("moves a card between columns through the backend", async ({ page, request }) => {
  await page.goto("/");
  await signIn(page);
  const card = page.getByTestId("card-card-1");
  const targetColumn = page.getByTestId("column-col-review");
  const cardBox = await card.boundingBox();
  const columnBox = await targetColumn.boundingBox();
  if (!cardBox || !columnBox) {
    throw new Error("Unable to resolve drag coordinates.");
  }

  await page.mouse.move(
    cardBox.x + cardBox.width / 2,
    cardBox.y + cardBox.height / 2
  );
  await page.mouse.down();
  await page.mouse.move(
    columnBox.x + columnBox.width / 2,
    columnBox.y + 120,
    { steps: 12 }
  );
  await page.mouse.up();
  await expect(targetColumn.getByTestId("card-card-1")).toBeVisible();
  await expect(page.getByTestId("column-col-backlog").getByTestId("card-card-1")).toHaveCount(0);
  const restore = await request.patch("/api/cards/card-1/move", {
    data: { column_id: "col-backlog", position: 0 },
  });
  expect(restore.ok()).toBeTruthy();
});

test("persists card edits, column names, and order after reload", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await signIn(page);

  try {
    const card = page.getByTestId("card-card-1");
    await card.getByRole("button", {
      name: "Modifier Définir les axes de la feuille de route",
    }).click();
    await card
      .getByRole("textbox", {
        name: "Titre de Définir les axes de la feuille de route",
      })
      .fill("Feuille de route actualisée");
    await card
      .getByRole("textbox", {
        name: "Détails de Définir les axes de la feuille de route",
      })
      .fill("Mise à jour depuis le navigateur.");
    await card.getByRole("button", { name: "Enregistrer" }).click();
    await expect(card.getByText("Feuille de route actualisée")).toBeVisible();

    const backlog = page.getByTestId("column-col-backlog");
    const titleInput = backlog.getByLabel("Nom de la colonne");
    await titleInput.fill("À faire enregistré");
    const renameResponse = page.waitForResponse(
      (response) =>
        response.url().includes("/api/columns/col-backlog") &&
        response.request().method() === "PATCH"
    );
    await titleInput.press("Enter");
    await renameResponse;

    const review = page.getByTestId("column-col-review");
    const cardBox = await card.boundingBox();
    const columnBox = await review.boundingBox();
    if (!cardBox || !columnBox) {
      throw new Error("Unable to resolve drag coordinates.");
    }
    const moveResponse = page.waitForResponse(
      (response) =>
        response.url().includes("/api/cards/card-1/move") &&
        response.request().method() === "PATCH"
    );
    await page.mouse.move(
      cardBox.x + cardBox.width / 2,
      cardBox.y + cardBox.height / 2
    );
    await page.mouse.down();
    await page.mouse.move(
      columnBox.x + columnBox.width / 2,
      columnBox.y + 120,
      { steps: 12 }
    );
    await page.mouse.up();
    await moveResponse;

    await page.reload();
    await expect(page.getByTestId("column-col-backlog").getByLabel("Nom de la colonne"))
      .toHaveValue("À faire enregistré");
    await expect(page.getByTestId("column-col-review").getByTestId("card-card-1"))
      .toBeVisible();
    await expect(page.getByTestId("card-card-1").getByText("Feuille de route actualisée"))
      .toBeVisible();
  } finally {
    await request.patch("/api/cards/card-1", {
      data: {
        title: "Définir les axes de la feuille de route",
        details: "Élaborer les priorités trimestrielles avec leurs impacts et indicateurs.",
      },
    });
    await request.patch("/api/columns/col-backlog", {
      data: { title: "À faire" },
    });
    await request.patch("/api/cards/card-1/move", {
      data: { column_id: "col-backlog", position: 0 },
    });
  }
});

test("chat updates the board and refreshes it without a reload", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await signIn(page);

  await page.route("**/api/ai/chat", async (route) => {
    const boardResponse = await request.get("/api/board");
    const board = await boardResponse.json();
    board.columns = board.columns.map(
      (column: { id: string; title: string; cardIds: string[] }) =>
        column.id === "col-backlog"
          ? { ...column, title: "Prêt" }
          : column
    );
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        message: "La colonne À faire a été renommée Prêt.",
        updates: [
          {
            type: "rename_column",
            column_id: "col-backlog",
            title: "Prêt",
          },
        ],
        board,
      }),
    });
  });

  await page.getByLabel("Envoyer un message à l’assistant").fill("Renommer À faire en Prêt");
  await page.getByRole("button", { name: "Envoyer" }).click();

  await expect(
    page.getByTestId("column-col-backlog").getByLabel("Nom de la colonne")
  ).toHaveValue("Prêt");
  await expect(page.getByText("La colonne À faire a été renommée Prêt.")).toBeVisible();

  await request.patch("/api/columns/col-backlog", {
    data: { title: "À faire" },
  });
});
