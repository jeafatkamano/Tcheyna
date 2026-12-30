/**
 * Écran du premier lancement (refonte « photos en grand ») : un seul écran,
 * photo en plein écran, promesse, trois liens qui mémorisent l'écran comme vu.
 */
import { act } from "react";
import { createRoot } from "react-dom/client";
import { createMemoryRouter, RouterProvider, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Bienvenue } from "./Bienvenue";
import { CLE_PRESENTATION } from "../lib/presentation";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let racine: ReturnType<typeof createRoot> | null = null;

function Destination() {
  const { pathname, search } = useLocation();
  return <p>Destination {pathname + search}</p>;
}

beforeEach(() => {
  localStorage.clear();
});
afterEach(() => {
  act(() => racine?.unmount());
  racine = null;
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

function ouvrir() {
  const router = createMemoryRouter(
    [
      { path: "/bienvenue", Component: Bienvenue },
      { path: "*", Component: Destination },
    ],
    { initialEntries: ["/bienvenue"] },
  );
  const conteneur = document.createElement("div");
  document.body.appendChild(conteneur);
  racine = createRoot(conteneur);
  act(() => racine!.render(<RouterProvider router={router} />));
  return { conteneur, router };
}

const lien = (c: HTMLElement, texte: string) =>
  [...c.querySelectorAll("a")].find((a) => a.textContent?.includes(texte));

describe("Bienvenue", () => {
  it("un seul écran : marque, promesse, photo décorative", () => {
    const { conteneur } = ouvrir();
    expect(conteneur.querySelector("h1")?.textContent).toBe("Votre prochain logement, en toute confiance");
    expect(conteneur.querySelector('[role="img"][aria-label="Tcheyna"]')).not.toBeNull();
    const photo = conteneur.querySelector("img")!;
    // Décor : ignorée des lecteurs d'écran ; deux tailles pour les petits écrans.
    expect(photo.getAttribute("alt")).toBe("");
    expect(photo.getAttribute("srcset")).toMatch(/480w.*780w/);
  });

  it("les liens portent le bon rôle", () => {
    const { conteneur } = ouvrir();
    expect(lien(conteneur, "Je cherche un logement")?.getAttribute("href")).toBe("/inscription?role=tenant");
    expect(lien(conteneur, "Je mets en location")?.getAttribute("href")).toBe("/inscription?role=landlord");
    expect(lien(conteneur, "Se connecter")?.getAttribute("href")).toBe("/login");
  });

  it.each([
    ["Je cherche un logement", "/inscription?role=tenant"],
    ["Je mets en location", "/inscription?role=landlord"],
    ["Se connecter", "/login"],
  ])("« %s » mémorise l'écran et ouvre %s", (texte, destination) => {
    const { conteneur, router } = ouvrir();
    expect(localStorage.getItem(CLE_PRESENTATION)).toBeNull();
    act(() => lien(conteneur, texte)!.click());
    expect(localStorage.getItem(CLE_PRESENTATION)).toBe("1");
    expect(router.state.location.pathname + router.state.location.search).toBe(destination);
  });

  it("stockage indisponible : le lien fonctionne quand même", () => {
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("SecurityError");
      },
      setItem: () => {
        throw new Error("SecurityError");
      },
    });
    const { conteneur, router } = ouvrir();
    act(() => lien(conteneur, "Se connecter")!.click());
    expect(router.state.location.pathname).toBe("/login");
  });

  it("animations : seulement si le système ne demande pas moins de mouvement", () => {
    const { conteneur } = ouvrir();
    const animes = [...conteneur.querySelectorAll<HTMLElement>('[class*="animate-"]')];
    expect(animes.length).toBeGreaterThan(0);
    for (const el of animes) {
      expect(el.className).toMatch(/motion-safe:animate-/);
    }
  });
});
