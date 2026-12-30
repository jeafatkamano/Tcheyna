/**
 * Feuille de paiement Mobile Money (refonte) : choix de l'opérateur en groupe
 * radio (clic et flèches), méthode envoyée au serveur, montant jamais envoyé.
 */
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const initier = vi.hoisted(() => vi.fn());
vi.mock("../api", async (original) => {
  const reel = await original<typeof import("../api")>();
  return { ...reel, paiementsAPI: { ...reel.paiementsAPI, initier } };
});

const { ModalePaiement } = await import("./ModalePaiement");

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let racine: ReturnType<typeof createRoot> | null = null;
let conteneur: HTMLElement;

beforeEach(() => {
  initier.mockReset();
  conteneur = document.createElement("div");
  document.body.appendChild(conteneur);
  racine = createRoot(conteneur);
  act(() =>
    racine!.render(
      <ModalePaiement
        type="frais_mise_en_relation"
        titre="Frais de mise en relation"
        description="Débloque l'échange des contacts."
        montant={250_000}
        matchId="m1"
        onFerme={vi.fn()}
      />,
    ),
  );
});
afterEach(() => {
  act(() => racine?.unmount());
  racine = null;
  document.body.innerHTML = "";
});

const radios = () => [...conteneur.querySelectorAll<HTMLButtonElement>('[role="radiogroup"] [role="radio"]')];
const coche = () => radios().find((r) => r.getAttribute("aria-checked") === "true")!;

describe("ModalePaiement", () => {
  it("récapitulatif : titre, ce que ça débloque, montant à régler", () => {
    expect(conteneur.textContent).toContain("Frais de mise en relation");
    expect(conteneur.textContent).toContain("Débloque l'échange des contacts.");
    expect(conteneur.textContent).toContain("Montant à régler");
    expect(conteneur.textContent).toMatch(/250\s000\sGNF/);
  });

  it("groupe radio : Orange Money coché au départ, un seul arrêt de tabulation", () => {
    expect(conteneur.querySelector('[role="radiogroup"]')?.getAttribute("aria-labelledby")).toBe("moyen-paiement");
    expect(coche().textContent).toContain("Orange Money");
    expect(radios().filter((r) => r.tabIndex === 0)).toHaveLength(1);
  });

  it("clic et flèches changent l'opérateur ; le focus suit", () => {
    const groupe = conteneur.querySelector<HTMLElement>('[role="radiogroup"]')!;
    act(() => radios()[1].click());
    expect(coche().textContent).toContain("MTN MoMo");

    act(() => {
      groupe.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    });
    expect(coche().textContent).toContain("Wave");
    expect(document.activeElement).toBe(coche());

    // Du premier, la flèche gauche boucle sur le dernier.
    act(() => radios()[0].click());
    act(() => {
      groupe.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true }));
    });
    expect(coche().textContent).toContain("Moov Money");
  });

  it("payer envoie la méthode choisie, jamais le montant", async () => {
    initier.mockResolvedValue({ payment_url: null, paiement: { reference: "TCH-1" } });
    act(() => radios()[1].click());
    const payer = [...conteneur.querySelectorAll("button")].find((b) => b.textContent?.startsWith("Payer"))!;
    await act(async () => payer.click());
    expect(initier).toHaveBeenCalledWith({
      type_paiement: "frais_mise_en_relation",
      match_id: "m1",
      listing_id: undefined,
      methode: "mtn_momo",
    });
    expect(JSON.stringify(initier.mock.calls[0][0])).not.toContain("250");
    expect(conteneur.textContent).toContain("Paiement enregistré");
  });
});
