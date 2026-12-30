/**
 * Site sur ordinateur (1024 px et plus) : barre du haut à la place de la barre
 * du bas, colonne de filtres, fiche en deux colonnes, messagerie en deux
 * volets. Les autres fichiers de test tournent à la largeur d'un téléphone
 * (vitest.config.ts).
 */
import { act, type ReactElement } from "react";
import { createRoot } from "react-dom/client";
import { createMemoryRouter, RouterProvider, type RouteObject } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Listing, User } from "../api";

const session = vi.hoisted(() => ({ user: null as User | null, chargement: false }));
const api = vi.hoisted(() => ({ rechercher: vi.fn(), detail: vi.fn(), conversations: vi.fn(), fil: vi.fn() }));

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: session.user,
    chargement: session.chargement,
    connecter: vi.fn(),
    deconnecter: vi.fn(),
    accueilDuRole: () => "/tenant/dashboard",
  }),
}));
vi.mock("../hooks/useGeo", () => ({
  useGeo: () => ({
    villes: ["Conakry"],
    quartiers: ["Kipé", "Nongo"],
    typesBien: [
      { valeur: "studio", label: "Studio" },
      { valeur: "maison", label: "Maison" },
    ],
  }),
}));
vi.mock("../api", async (original) => {
  const reel = await original<typeof import("../api")>();
  return {
    ...reel,
    listingsAPI: { ...reel.listingsAPI, rechercher: api.rechercher, detail: api.detail },
    messagesAPI: {
      ...reel.messagesAPI,
      nonLus: () => Promise.resolve({ non_lus: 3 }),
      conversations: api.conversations,
      filParMatch: api.fil,
      modeles: () => Promise.resolve({ modeles: [] }),
    },
    notificationsAPI: { ...reel.notificationsAPI, compteur: () => Promise.resolve({ non_lues: 2 }) },
    matchesAPI: {
      ...reel.matchesAPI,
      detail: () => Promise.resolve({}),
      mesCandidatures: () => Promise.resolve({ matches: [] }),
    },
  };
});

const { Layout } = await import("./Layout");
const { EcranSombre } = await import("./FormulaireSombre");
const { Landing } = await import("../pages/Landing");
const { PageLegale } = await import("../pages/legal/PageLegale");
const { ListingsPage } = await import("../pages/tenant/ListingsPage");
const { ListingDetail } = await import("../pages/ListingDetail");
const { MessagesPage } = await import("../pages/shared/MessagesPage");

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const LOCATAIRE = { id: "moi", role: "tenant", full_name: "Aminata Diallo", trust_level: 2 } as User;
const ANNONCE = {
  id: "a1",
  title: "Appartement lumineux",
  quartier: "Kipé",
  ville: "Conakry",
  type_bien: "appartement",
  prix: 3_500_000,
  cout_entree: 10_500_000,
  devise: "GNF",
  charges: 0,
  status: "active",
  images: ["https://img.test/1.webp", "https://img.test/2.webp"],
  is_certified: true,
  est_vente: false,
  equipements: {},
  description: "Calme",
  views_count: 1,
  nb_candidatures: 0,
} as unknown as Listing;

let racine: ReturnType<typeof createRoot> | null = null;
let conteneur: HTMLElement;
let router: ReturnType<typeof createMemoryRouter>;

let grandEcran = true;
const abonnes = new Set<() => void>();
/** La fenêtre passe le seuil de 1024 px (rotation de tablette, redimensionnement). */
async function passerLeSeuil(grand: boolean) {
  grandEcran = grand;
  await act(async () => abonnes.forEach((prevenir) => prevenir()));
}

beforeEach(() => {
  session.user = LOCATAIRE;
  session.chargement = false;
  grandEcran = true;
  abonnes.clear();
  vi.stubGlobal("matchMedia", (requete: string) => ({
    matches: requete === "(min-width: 1024px)" && grandEcran,
    addEventListener: (_: string, prevenir: () => void) => abonnes.add(prevenir),
    removeEventListener: (_: string, prevenir: () => void) => abonnes.delete(prevenir),
  }));
  api.rechercher.mockReset().mockResolvedValue({ listings: [ANNONCE], total: 1 });
  api.detail.mockReset().mockResolvedValue(ANNONCE);
});

afterEach(() => {
  act(() => racine?.unmount());
  racine = null;
  document.body.innerHTML = "";
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

async function ouvrir(routes: RouteObject[], adresse: string) {
  router = createMemoryRouter(routes, { initialEntries: [adresse] });
  conteneur = document.createElement("div");
  document.body.appendChild(conteneur);
  racine = createRoot(conteneur);
  await act(async () => racine!.render(<RouterProvider router={router} />));
}

const dansLayout = (path: string, element: ReactElement): RouteObject[] => [
  { element: <Layout />, children: [{ path, element, handle: { enTetePropre: true } }] },
];

/** Change la valeur d'une liste comme le ferait l'utilisateur. */
function choisir(id: string, valeur: string) {
  const champ = conteneur.querySelector<HTMLSelectElement>(id)!;
  act(() => {
    champ.value = valeur;
    champ.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

describe("barre du haut", () => {
  const entrees = () =>
    [...conteneur.querySelectorAll('nav[aria-label="Navigation principale"] a')].map((a) => a.getAttribute("href"));

  it("locataire : entrées en toutes lettres, favoris, notifications et compte ; pas de barre du bas", async () => {
    await ouvrir(dansLayout("/tenant/matches", <p>Page</p>), "/tenant/matches");
    expect(conteneur.querySelectorAll('nav[aria-label="Navigation principale"]')).toHaveLength(1);
    expect(entrees()).toEqual(["/tenant/dashboard", "/tenant/matches", "/tenant/listings", "/messages"]);
    expect(conteneur.querySelector('nav a[aria-current="page"]')?.textContent).toBe("Candidatures");
    expect(conteneur.querySelector('nav a[href="/messages"]')?.textContent).toContain("3 non lus");
    for (const chemin of ["/tenant/favoris", "/notifications", "/parametres", "/legal/mentions"]) {
      expect(conteneur.querySelector(`a[href="${chemin}"]`)).not.toBeNull();
    }
    expect(conteneur.querySelector('a[href="/owner/listings/nouveau"]')).toBeNull();
  });

  it.each(["landlord", "agency"] as const)("%s : « Publier une annonce », pas de favoris", async (role) => {
    session.user = { ...LOCATAIRE, role } as User;
    await ouvrir(dansLayout("/owner/dashboard", <p>Page</p>), "/owner/dashboard");
    expect(entrees()).toEqual(["/owner/dashboard", "/owner/matches", "/owner/listings", "/messages"]);
    expect(conteneur.querySelector('a[href="/owner/listings/nouveau"]')).not.toBeNull();
    expect(conteneur.querySelector('a[href="/tenant/favoris"]')).toBeNull();
  });

  it("administrateur : vérification, utilisateurs, messages et compte", async () => {
    session.user = { ...LOCATAIRE, role: "admin" } as User;
    await ouvrir(dansLayout("/admin", <p>Page</p>), "/admin");
    expect(entrees()).toEqual(["/admin", "/admin/users", "/messages"]);
    expect(conteneur.querySelector('a[href="/parametres"]')).not.toBeNull();
  });
});

describe("recherche : colonne de filtres", () => {
  const derniere = () => api.rechercher.mock.lastCall![0];

  it("s'applique seule, une requête pour plusieurs gestes rapprochés", async () => {
    vi.useFakeTimers();
    await ouvrir(dansLayout("/tenant/listings", <ListingsPage />), "/tenant/listings");
    expect(conteneur.querySelector('aside[aria-label="Filtres"]')).not.toBeNull();
    expect(conteneur.querySelector('button[aria-label="Filtres"]')).toBeNull();
    api.rechercher.mockClear();

    choisir("#f-quartier", "Nongo");
    choisir("#f-type", "maison");
    expect(api.rechercher).not.toHaveBeenCalled();
    await act(async () => vi.advanceTimersByTime(400));
    expect(api.rechercher).toHaveBeenCalledOnce();
    expect(derniere()).toMatchObject({ quartier: "Nongo", type: "maison" });
  });

  it("Louer / Acheter puis Réinitialiser pendant l'attente : rien d'ancien n'est réappliqué", async () => {
    vi.useFakeTimers();
    await ouvrir(dansLayout("/tenant/listings", <ListingsPage />), "/tenant/listings");
    const bouton = (texte: string) => [...conteneur.querySelectorAll("button")].find((b) => b.textContent === texte)!;

    choisir("#f-quartier", "Nongo");
    act(() => bouton("Acheter").click());
    await act(async () => vi.advanceTimersByTime(400));
    expect(derniere()).toMatchObject({ transaction: "vente", quartier: "Nongo" });

    choisir("#f-type", "maison");
    act(() => bouton("Réinitialiser").click());
    await act(async () => vi.advanceTimersByTime(400));
    expect(derniere().type).toBeUndefined();
    expect(derniere().quartier).toBeUndefined();
  });

  it("arrivé par ?type=studio, choisir un autre type le garde", async () => {
    vi.useFakeTimers();
    await ouvrir(dansLayout("/tenant/listings", <ListingsPage />), "/tenant/listings?type=studio");
    expect(derniere()).toMatchObject({ type: "studio" });
    choisir("#f-type", "maison");
    await act(async () => vi.advanceTimersByTime(400));
    expect(router.state.location.search).toBe("");
    expect(derniere()).toMatchObject({ type: "maison" });
  });
});

describe("fiche annonce", () => {
  it("visiteur : barre du site avec connexion, galerie, action de candidature une seule fois", async () => {
    session.user = null;
    await ouvrir([{ path: "/listing/:id", element: <ListingDetail /> }], "/listing/a1");
    expect(conteneur.querySelector('header a[href="/login"]')).not.toBeNull();
    expect(conteneur.querySelectorAll("h1")).toHaveLength(1);
    expect(conteneur.textContent?.match(/Créer un compte pour candidater/g)).toHaveLength(1);

    act(() => conteneur.querySelector<HTMLButtonElement>('button[aria-label="Photo suivante"]')!.click());
    expect(conteneur.querySelector('[aria-label="Voir la photo 2"]')?.getAttribute("aria-pressed")).toBe("true");
    act(() => conteneur.querySelector<HTMLButtonElement>('button[aria-label="Photo suivante"]')!.click());
    expect(conteneur.querySelector('[aria-label="Voir la photo 1"]')?.getAttribute("aria-pressed")).toBe("true");
  });
});

describe("messagerie en deux volets", () => {
  const conversation = (n: number, nonLus = 2) => ({
    id: `c${n}`,
    match_id: `m${n}`,
    listing: { ...ANNONCE, title: `Bien ${n}` },
    interlocuteur: { id: "autre", role: "landlord", full_name: "Ibrahima Sow" },
    last_message_at: "2026-12-29T10:00:00Z",
    nb_non_lus: nonLus,
  });
  const lues = new Set<string>();
  const ROUTES: RouteObject[] = [
    { path: "/messages/:matchId?", element: <MessagesPage />, handle: { enTetePropre: true } },
  ];

  beforeEach(() => {
    lues.clear();
    api.conversations.mockReset().mockImplementation(() => {
      const liste = [1, 2].map((n) => conversation(n, lues.has(`m${n}`) ? 0 : 2));
      return Promise.resolve({ conversations: liste, non_lus: liste.reduce((t, c) => t + c.nb_non_lus, 0) });
    });
    api.fil.mockReset().mockImplementation((id: string) => {
      lues.add(id); // le serveur marque la discussion lue à son ouverture
      return Promise.resolve({ ...conversation(Number(id.slice(1))), messages: [] });
    });
  });

  const ouverte = () => conteneur.querySelector('main a[aria-current="page"]');
  const saisie = () => conteneur.querySelector<HTMLTextAreaElement>('textarea[aria-label="Message"]')!;
  const ouvrirDiscussion = (id: string) =>
    act(async () => conteneur.querySelector<HTMLAnchorElement>(`main a[href="/messages/${id}"]`)!.click());
  const ecrire = (texte: string) =>
    act(() => {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!.call(saisie(), texte);
      saisie().dispatchEvent(new Event("input", { bubbles: true }));
    });

  it("/messages : invite à choisir ; ouvrir une discussion garde la liste en place", async () => {
    await ouvrir(ROUTES, "/messages");
    expect(conteneur.textContent).toContain("Choisissez une discussion");
    const lien = conteneur.querySelector('main a[href="/messages/m1"]');

    await ouvrirDiscussion("m1");
    expect(conteneur.querySelector('main a[href="/messages/m1"]')).toBe(lien); // même élément : liste non remontée
    expect(ouverte()?.getAttribute("href")).toBe("/messages/m1");
    expect(saisie()).not.toBeNull();
    expect(conteneur.querySelector('button[aria-label="Retour aux messages"]')).toBeNull();
  });

  it("une discussion lue le reste dans la liste, et un brouillon ne passe pas à la suivante", async () => {
    await ouvrir(ROUTES, "/messages/m1");
    expect(conteneur.textContent).toContain("2 messages non lus"); // m2 seulement
    ecrire("Pour Ibrahima");
    expect(saisie().value).toBe("Pour Ibrahima");

    await ouvrirDiscussion("m2");
    expect(ouverte()?.getAttribute("href")).toBe("/messages/m2");
    expect(saisie().value).toBe("");
    expect(conteneur.querySelector('main [aria-label="2 non lus"]')).toBeNull();
    expect(conteneur.textContent).toContain("Vos échanges avec les propriétaires");
  });

  it("passer le seuil de 1024 px garde le brouillon", async () => {
    await ouvrir(ROUTES, "/messages/m1");
    ecrire("Je suis disponible lundi");
    await passerLeSeuil(false);
    expect(conteneur.querySelector('button[aria-label="Retour aux messages"]')).not.toBeNull();
    expect(saisie().value).toBe("Je suis disponible lundi");
    await passerLeSeuil(true);
    expect(saisie().value).toBe("Je suis disponible lundi");
  });

  it("téléphone : /messages garde la barre du bas", async () => {
    grandEcran = false;
    await ouvrir(ROUTES, "/messages");
    expect(conteneur.querySelector('nav[aria-label="Navigation principale"] .bouton-action')).not.toBeNull();
    expect(conteneur.querySelector("h1")?.textContent).toBe("Messages");
    expect(conteneur.textContent).not.toContain("Choisissez une discussion");
  });
});

describe("pages publiques", () => {
  it("accueil : ancres et connexion ; rien tant que la session n'est pas vérifiée", async () => {
    session.user = null;
    session.chargement = true;
    await ouvrir([{ path: "/", element: <Landing /> }], "/");
    expect(conteneur.querySelector('header a[href="/login"]')).toBeNull();
    act(() => racine?.unmount());

    session.chargement = false;
    await ouvrir([{ path: "/", element: <Landing /> }], "/");
    expect(conteneur.querySelectorAll("h1")).toHaveLength(1);
    expect(conteneur.querySelector('header a[href="/login"]')).not.toBeNull();
    for (const ancre of ["comment", "passeport", "garanties"]) {
      expect(conteneur.querySelector(`header a[href="#${ancre}"]`)).not.toBeNull();
      expect(conteneur.querySelector(`section#${ancre}`)).not.toBeNull();
    }
  });

  it("formulaire d'accès : volet de marque en plus, la saisie survit au passage du seuil", async () => {
    await ouvrir(
      [
        {
          path: "/",
          element: (
            <EcranSombre>
              <input id="essai" />
            </EcranSombre>
          ),
        },
      ],
      "/",
    );
    const champ = conteneur.querySelector<HTMLInputElement>("#essai")!;
    champ.focus();
    expect(conteneur.querySelector("aside img")).not.toBeNull();
    await passerLeSeuil(false);
    expect(conteneur.querySelector("aside")).toBeNull();
    expect(conteneur.querySelector("#essai")).toBe(champ);
    expect(document.activeElement).toBe(champ);
  });

  it("page légale : barre et pied du site", async () => {
    await ouvrir(
      [
        {
          path: "/",
          element: (
            <PageLegale titre="CGU" sousTitre="Texte">
              Contenu
            </PageLegale>
          ),
        },
      ],
      "/",
    );
    expect(conteneur.querySelector('header a[href="/parametres"]')).not.toBeNull();
    expect(conteneur.querySelector('footer a[href="/legal/mentions"]')).not.toBeNull();
  });
});
