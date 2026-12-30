/**
 * Page Paramètres, qui remplace le menu latéral : chaque accès que le menu
 * donnait y est, selon le rôle ; déconnexion confirmée ; flèche retour.
 */
import { act } from "react";
import { createRoot } from "react-dom/client";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { User } from "../api";

const session = vi.hoisted(() => ({ user: null as User | null, deconnecter: vi.fn() }));
vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({ user: session.user, deconnecter: session.deconnecter, chargement: false }),
}));

const { MotDePassePage, ParametresPage } = await import("./ParametresPage");
const { CoqueContext } = await import("../components/coque");
const { fermerDernier } = await import("../lib/fermables");

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let racine: ReturnType<typeof createRoot> | null = null;
let conteneur: HTMLElement;

const LOCATAIRE = {
  id: "u1",
  role: "tenant",
  full_name: "Aminata Diallo",
  email: "aminata@exemple.test",
  phone: "+224600000000",
  phone_verified: true,
  trust_level: 2,
} as User;

beforeEach(() => {
  session.user = LOCATAIRE;
  session.deconnecter.mockClear();
});

afterEach(() => {
  act(() => racine?.unmount());
  racine = null;
  document.body.innerHTML = "";
});

function ouvrir(historique: string[]) {
  const router = createMemoryRouter(
    [
      { path: "/parametres", element: <ParametresPage /> },
      { path: "/parametres/mot-de-passe", element: <MotDePassePage /> },
      { path: "*", element: <p>Autre page</p> },
    ],
    { initialEntries: historique },
  );
  conteneur = document.createElement("div");
  document.body.appendChild(conteneur);
  racine = createRoot(conteneur);
  act(() =>
    racine!.render(
      <CoqueContext.Provider value={{ notifsNonLues: 2, messagesNonLus: 0 }}>
        <RouterProvider router={router} />
      </CoqueContext.Provider>,
    ),
  );
  return router;
}

const liens = () => [...conteneur.querySelectorAll("a")].map((a) => a.getAttribute("href"));
const bouton = (texte: string) =>
  [...conteneur.querySelectorAll("button")].find((b) => b.textContent?.trim() === texte)!;

describe("ParametresPage", () => {
  it("locataire : tous les accès de l'ancien menu, plus le mot de passe et les pages légales", () => {
    ouvrir(["/parametres"]);
    expect(liens()).toEqual([
      "/tenant/profile",
      "/tenant/favoris",
      "/paiements",
      "/notifications",
      "/parametres/mot-de-passe",
      "/legal/cgu",
      "/legal/confidentialite",
      "/legal/mentions",
    ]);
    expect(conteneur.textContent).toContain("Locataire");
    expect(conteneur.textContent).toContain("2 non lues");
    expect(conteneur.textContent).toContain("+224600000000 · vérifié");
  });

  it("propriétaire : son profil, pas de favoris", () => {
    session.user = { ...LOCATAIRE, role: "landlord" } as User;
    ouvrir(["/parametres"]);
    expect(liens()).toContain("/owner/profile");
    expect(liens()).toContain("/paiements");
    expect(liens()).not.toContain("/tenant/favoris");
  });

  it("administrateur : ni profil ni paiements, déconnexion présente", () => {
    session.user = { ...LOCATAIRE, role: "admin" } as User;
    ouvrir(["/parametres"]);
    expect(liens().some((l) => l?.includes("/profile") || l === "/paiements")).toBe(false);
    expect(bouton("Se déconnecter")).toBeDefined();
  });

  it("déconnexion : demandée d'abord, annulable par le bouton retour d'Android", () => {
    const router = ouvrir(["/parametres"]);
    act(() => bouton("Se déconnecter").click());
    expect(session.deconnecter).not.toHaveBeenCalled();
    act(() => {
      expect(fermerDernier()).toBe(true);
    });
    expect(conteneur.querySelector('[role="dialog"]')).toBeNull();

    act(() => bouton("Se déconnecter").click());
    act(() => bouton("Me déconnecter").click());
    expect(session.deconnecter).toHaveBeenCalledOnce();
    expect(router.state.location.pathname).toBe("/");
  });

  it("mot de passe : formulaire ouvert, retour vers Paramètres même si la page est la première", async () => {
    const router = ouvrir(["/parametres/mot-de-passe"]);
    expect(conteneur.querySelector("#mdp-ancien")).not.toBeNull();
    expect(bouton("Annuler")).toBeUndefined();
    await act(async () => conteneur.querySelector<HTMLButtonElement>('button[aria-label="Retour"]')!.click());
    expect(router.state.location.pathname).toBe("/parametres");
  });
});
