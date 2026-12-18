/**
 * Conclusion déclarée par une partie, confirmée ou contestée par l'autre
 * (lot 2.5 suite, D8).
 */
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Match } from "../api";

const conclure = vi.fn();
const contester = vi.fn();

vi.mock("../api", async (original) => {
  const reel = await original<typeof import("../api")>();
  return { ...reel, matchesAPI: { ...reel.matchesAPI, conclure, contester } };
});

const { ConclusionLocation } = await import("./ConclusionLocation");
const { ApiError } = await import("../api/client");

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

function candidature(champs: Partial<Match> = {}): Match {
  return {
    id: "M1",
    status: "accepted",
    commission: 0,
    conclusion_declaree_par: null,
    conclusion_declaree_le: null,
    confirmation_automatique_le: null,
    ...champs,
  } as Match;
}

const DECLAREE = {
  conclusion_declaree_le: "2026-12-10T09:00:00",
  confirmation_automatique_le: "2026-12-17T09:00:00",
};

let racine: ReturnType<typeof createRoot> | null = null;
let conteneur: HTMLDivElement;

beforeEach(() => {
  conteneur = document.createElement("div");
  document.body.appendChild(conteneur);
  vi.spyOn(window, "confirm").mockReturnValue(true);
});

afterEach(() => {
  act(() => racine?.unmount());
  racine = null;
  conteneur.remove();
  vi.restoreAllMocks();
  conclure.mockReset();
  contester.mockReset();
});

function afficher(match: Match, partie: "bailleur" | "locataire", onChange = vi.fn()) {
  act(() => {
    racine = createRoot(conteneur);
    racine.render(<ConclusionLocation match={match} partie={partie} onChange={onChange} />);
  });
  return onChange;
}

function bouton(texte: string) {
  return [...conteneur.querySelectorAll("button")].find((b) => b.textContent?.includes(texte));
}

async function cliquer(texte: string) {
  const b = bouton(texte);
  expect(b, `bouton « ${texte} »`).toBeDefined();
  await act(async () => {
    b!.click();
  });
}

describe("ConclusionLocation", () => {
  it("rien hors d'une candidature acceptée", () => {
    for (const status of ["pending", "rejected", "completed", "cancelled"] as const) {
      afficher(candidature({ status }), "bailleur");
      expect(conteneur.textContent).toBe("");
      act(() => racine?.unmount());
      racine = null;
    }
  });

  it("aucune déclaration : le bailleur déclare, puis la liste est rechargée", async () => {
    conclure.mockResolvedValue({ conclusion: "declaree" });
    const onChange = afficher(candidature(), "bailleur");
    await cliquer("Déclarer la location conclue avec ce candidat");
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining("7 jours"));
    expect(conclure).toHaveBeenCalledWith("M1");
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(bouton("Contester")).toBeUndefined();
  });

  it("aucune déclaration : le locataire peut déclarer aussi", async () => {
    conclure.mockResolvedValue({ conclusion: "declaree" });
    afficher(candidature(), "locataire");
    await cliquer("Déclarer la location conclue");
    expect(conclure).toHaveBeenCalledWith("M1");
  });

  it("déclaration annulée dans la boîte de confirmation : aucun appel", async () => {
    vi.mocked(window.confirm).mockReturnValue(false);
    const onChange = afficher(candidature(), "locataire");
    await cliquer("Déclarer la location conclue");
    expect(conclure).not.toHaveBeenCalled();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("déclarée par moi : en attente de l'autre partie avec l'échéance, sans bouton", () => {
    afficher(candidature({ ...DECLAREE, conclusion_declaree_par: "locataire" }), "locataire");
    expect(conteneur.textContent).toContain("Vous avez déclaré la location conclue le 10 décembre 2026");
    expect(conteneur.textContent).toContain("En attente du propriétaire");
    expect(conteneur.textContent).toContain("17 décembre 2026");
    expect(conteneur.querySelectorAll("button")).toHaveLength(0);
  });

  it("déclarée par l'autre partie : « Confirmer » appelle conclure", async () => {
    conclure.mockResolvedValue({ conclusion: "confirmee" });
    const onChange = afficher(
      candidature({ ...DECLAREE, conclusion_declaree_par: "locataire" }),
      "bailleur",
    );
    expect(conteneur.textContent).toContain("Le locataire a déclaré la location conclue le 10 décembre 2026");
    expect(conteneur.textContent).toContain("avant le 17 décembre 2026");
    await cliquer("Confirmer la location");
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining("autres candidatures"));
    expect(conclure).toHaveBeenCalledWith("M1");
    expect(contester).not.toHaveBeenCalled();
    expect(onChange).toHaveBeenCalledTimes(1);
  });

  it("déclarée par l'autre partie : « Contester » appelle contester", async () => {
    contester.mockResolvedValue({ message: "ok" });
    const onChange = afficher(
      candidature({ ...DECLAREE, conclusion_declaree_par: "bailleur" }),
      "locataire",
    );
    expect(conteneur.textContent).toContain("Le propriétaire a déclaré la location conclue");
    await cliquer("Contester");
    expect(contester).toHaveBeenCalledWith("M1");
    expect(conclure).not.toHaveBeenCalled();
    expect(onChange).toHaveBeenCalledTimes(1);
  });

  it("refus du serveur : message affiché, liste rechargée", async () => {
    contester.mockRejectedValue(
      new ApiError("Aucune conclusion en attente sur cette candidature", 409, {}),
    );
    const onChange = afficher(
      candidature({ ...DECLAREE, conclusion_declaree_par: "bailleur" }),
      "locataire",
    );
    await cliquer("Contester");
    expect(conteneur.querySelector('[role="alert"]')?.textContent).toContain(
      "Aucune conclusion en attente",
    );
    expect(onChange).toHaveBeenCalledTimes(1);
  });
});

describe("ConclusionLocation — candidature changée côté serveur", () => {
  it("confirmation devenue déclaration : l'utilisateur en est averti", async () => {
    conclure.mockResolvedValue({ conclusion: "declaree" });
    const onChange = vi.fn();
    const match = candidature({ ...DECLAREE, conclusion_declaree_par: "locataire" });
    afficher(match, "bailleur", onChange);
    await cliquer("Confirmer la location");
    expect(onChange).toHaveBeenCalledTimes(1);
    // La liste rechargée montre désormais la déclaration du bailleur.
    act(() =>
      racine!.render(
        <ConclusionLocation
          match={{ ...match, conclusion_declaree_par: "bailleur" }}
          partie="bailleur"
          onChange={onChange}
        />,
      ),
    );
    expect(conteneur.textContent).toContain("Vous avez déclaré la location conclue");
    expect(conteneur.textContent).toContain(
      "La déclaration du locataire n'était plus en attente",
    );
  });

  it.each([400, 403, 409])("refus %i : la liste est rechargée", async (statut) => {
    conclure.mockRejectedValue(new ApiError("Refus", statut, {}));
    const onChange = afficher(
      candidature({ ...DECLAREE, conclusion_declaree_par: "locataire" }),
      "bailleur",
    );
    await cliquer("Confirmer la location");
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(conteneur.querySelector('[role="alert"]')?.textContent).toContain("Refus");
  });

  it("panne réseau : message, pas de rechargement", async () => {
    conclure.mockRejectedValue(new ApiError("Serveur injoignable", 0, {}));
    const onChange = afficher(candidature(), "locataire");
    await cliquer("Déclarer la location conclue");
    expect(onChange).not.toHaveBeenCalled();
  });
});
