/**
 * Connexion (lot 3.14, maquette Connexion) : titre sans émoji, attributs de
 * saisie, flèche de retour selon l'historique, sur le site et dans l'app.
 * La logique (erreurs, succès, retour après connexion) est couverte par
 * MotDePasseOubliePage.test.tsx.
 */
import { act } from "react";
import { createRoot } from "react-dom/client";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import type { OptionsWidget } from "../securite/turnstile";

const natif = vi.hoisted(() => ({ actif: false }));
const connecter = vi.hoisted(() => vi.fn());
vi.mock("@capacitor/core", () => ({ Capacitor: { isNativePlatform: () => natif.actif } }));
vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({ connecter, accueilDuRole: () => "/tenant/dashboard" }),
}));

const { LoginPage } = await import("./LoginPage");

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let racine: ReturnType<typeof createRoot> | null = null;
let conteneur: HTMLElement;

afterEach(() => {
  act(() => racine?.unmount());
  racine = null;
  natif.actif = false;
  connecter.mockReset();
  document.body.innerHTML = "";
  delete window.turnstile;
  vi.unstubAllEnvs();
});

function ouvrir(entrees: string[]) {
  const router = createMemoryRouter(
    [
      { path: "/login", Component: LoginPage },
      { path: "*", element: <p>Ailleurs</p> },
    ],
    { initialEntries: entrees, initialIndex: entrees.length - 1 },
  );
  conteneur = document.createElement("div");
  document.body.appendChild(conteneur);
  racine = createRoot(conteneur);
  act(() => racine!.render(<RouterProvider router={router} />));
  return router;
}

const retour = () => conteneur.querySelector<HTMLButtonElement>('button[aria-label="Retour"]');

describe("LoginPage", () => {
  it("titre « Bon retour. » sans émoji ; attributs de saisie", () => {
    ouvrir(["/login"]);
    expect(conteneur.querySelector("h1")?.textContent).toBe("Bon retour.");
    const identifiant = conteneur.querySelector("#identifiant")!;
    expect(identifiant.getAttribute("autocomplete")).toBe("username");
    expect(identifiant.getAttribute("enterkeyhint")).toBe("next");
    const mdp = conteneur.querySelector("#mdp")!;
    expect(mdp.getAttribute("autocomplete")).toBe("current-password");
    expect(mdp.getAttribute("enterkeyhint")).toBe("go");
    expect(conteneur.querySelector('button[aria-label="Afficher le mot de passe"]')).not.toBeNull();
  });

  it("garde les liens existants : mot de passe oublié, inscription, onboarding", () => {
    ouvrir(["/login"]);
    const liens = [...conteneur.querySelectorAll("a")].map((a) => a.getAttribute("href"));
    expect(liens).toEqual(
      expect.arrayContaining(["/mot-de-passe-oublie", "/inscription", "/onboarding/tenant", "/onboarding/owner"]),
    );
  });

  it("avec une page précédente, la flèche y revient", async () => {
    const router = ouvrir(["/bienvenue", "/login"]);
    await act(async () => retour()!.click());
    expect(router.state.location.pathname).toBe("/bienvenue");
  });

  it("premier écran de l'app : pas de flèche ; sur le site : retour à l'accueil", async () => {
    natif.actif = true;
    ouvrir(["/login"]);
    expect(retour()).toBeNull();
    act(() => racine?.unmount());

    natif.actif = false;
    const router = ouvrir(["/login"]);
    await act(async () => retour()!.click());
    expect(router.state.location.pathname).toBe("/");
  });
});

describe("LoginPage, anti-robot (lot C)", () => {
  function saisir(id: string, valeur: string) {
    const el = conteneur.querySelector<HTMLInputElement>(`#${id}`)!;
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    act(() => {
      setter.call(el, valeur);
      el.dispatchEvent(new Event("input", { bubbles: true }));
    });
  }

  async function soumettre() {
    await act(async () => {
      conteneur.querySelector("form")!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });
  }

  it("connexion normale : aucun widget ; après un 400 verifier_robot, nouvel essai avec jeton", async () => {
    vi.stubEnv("VITE_TURNSTILE_SITE_KEY", "1x00000000000000000000AA");
    let options: OptionsWidget | null = null;
    window.turnstile = {
      render: vi.fn((_c: HTMLElement, o: OptionsWidget) => {
        options = o;
        return "w";
      }),
      execute: vi.fn(() => options!.callback("jeton-login")),
      reset: vi.fn(),
      remove: vi.fn(),
    };
    connecter
      .mockRejectedValueOnce(
        new ApiError("Vérification anti-robot requise.", 400, { action_requise: "verifier_robot" }),
      )
      .mockResolvedValueOnce({ role: "tenant" });

    const router = ouvrir(["/login"]);
    saisir("identifiant", "aminata@exemple.com");
    saisir("mdp", "un-bon-secret");
    await soumettre();

    expect(connecter.mock.calls).toEqual([
      ["aminata@exemple.com", "un-bon-secret", undefined],
      ["aminata@exemple.com", "un-bon-secret", "jeton-login"],
    ]);
    expect(options).toMatchObject({ action: "login" });
    expect(router.state.location.pathname).toBe("/tenant/dashboard");
  });
});
