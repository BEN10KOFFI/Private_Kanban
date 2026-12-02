import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthGate } from "@/components/AuthGate";
import { SESSION_AUTH_KEY } from "@/lib/auth";
import { initialData } from "@/lib/kanban";
import { getBoard } from "@/lib/boardApi";

vi.mock("@/lib/boardApi", () => ({
  getBoard: vi.fn(),
}));

describe("AuthGate", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.mocked(getBoard).mockResolvedValue(initialData);
  });

  it("shows the login form without exposing the board", () => {
    render(<AuthGate />);

    expect(screen.getByRole("heading", { name: "Bon retour" })).toBeVisible();
    expect(screen.queryByTestId("column-col-backlog")).not.toBeInTheDocument();
  });

  it("rejects invalid credentials and opens the board for valid credentials", async () => {
    const user = userEvent.setup();
    render(<AuthGate />);

    await user.type(screen.getByLabelText("Nom d’utilisateur"), "wrong");
    await user.type(screen.getByLabelText("Mot de passe"), "password");
    await user.click(screen.getByRole("button", { name: "Se connecter" }));

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Nom d’utilisateur ou mot de passe incorrect."
    );
    expect(screen.queryByTestId("column-col-backlog")).not.toBeInTheDocument();

    await user.clear(screen.getByLabelText("Nom d’utilisateur"));
    await user.type(screen.getByLabelText("Nom d’utilisateur"), "user");
    await user.click(screen.getByRole("button", { name: "Se connecter" }));

    expect(await screen.findByTestId("column-col-backlog")).toBeVisible();
    expect(sessionStorage.getItem(SESSION_AUTH_KEY)).toBe("true");
  });

  it("signs out and clears the session", async () => {
    const user = userEvent.setup();
    sessionStorage.setItem(SESSION_AUTH_KEY, "true");
    render(<AuthGate />);

    await user.click(await screen.findByRole("button", { name: "Se déconnecter" }));

    expect(screen.getByRole("heading", { name: "Bon retour" })).toBeVisible();
    expect(sessionStorage.getItem(SESSION_AUTH_KEY)).toBeNull();
  });
});
