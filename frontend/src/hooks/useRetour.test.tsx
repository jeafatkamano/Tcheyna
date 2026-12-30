/** Flèche retour, avec le vrai historique du navigateur. */
import { act } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BoutonRetour } from "../components/EnTetePage";
import { PageLegale } from "../pages/legal/PageLegale";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let racine: ReturnType<typeof createRoot> | null = null;
let router: ReturnType<typeof createBrowserRouter>;
let conteneur: HTMLElement;

afterEach(() => {
  act(() => racine?.unmount());
  router.dispose();
  document.body.innerHTML = "";
});

function ouvrir(adresse: string) {
  window.history.replaceState(null, "", adresse);
  router = createBrowserRouter([
    { path: "/paiements/:id", element: <BoutonRetour repli="/paiements" /> },
    { path: "/paiements", element: <BoutonRetour repli="/parametres" /> },
    { path: "/legal/cgu", element: <PageLegale titre="CGU" sousTitre="Texte">Contenu</PageLegale> },
    { path: "*", element: <p>Autre page</p> },
  ]);
  conteneur = document.createElement("div");
  document.body.appendChild(conteneur);
  racine = createRoot(conteneur);
  act(() => racine!.render(<RouterProvider router={router} />));
}

async function retour() {
  const bouton = [...conteneur.querySelectorAll("button")].find(
    (b) => (b.getAttribute("aria-label") ?? b.textContent)?.trim() === "Retour",
  )!;
  await act(async () => bouton.click());
}
const chemin = () => router.state.location.pathname;

describe("flèche retour", () => {
  it("reçu ouvert en premier : paiements, puis paramètres, sans rester bloqué", async () => {
    ouvrir("/paiements/p1");
    await retour();
    expect(chemin()).toBe("/paiements");
    await retour();
    expect(chemin()).toBe("/parametres");
  });

  it("page ouverte depuis une autre : retour à celle-ci, pas au repli", async () => {
    ouvrir("/accueil");
    await act(async () => router.navigate("/paiements"));
    await retour();
    await vi.waitFor(() => expect(chemin()).toBe("/accueil"));
  });

  it("page légale : revient à Paramètres si elle en vient, sinon à l'accueil", async () => {
    ouvrir("/parametres");
    await act(async () => router.navigate("/legal/cgu"));
    await retour();
    await vi.waitFor(() => expect(chemin()).toBe("/parametres"));
    act(() => racine?.unmount());
    router.dispose();

    ouvrir("/legal/cgu");
    await retour();
    expect(chemin()).toBe("/");
  });
});
