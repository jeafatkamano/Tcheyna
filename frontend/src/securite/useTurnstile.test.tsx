/** useTurnstile : jeton demandé à l'envoi, un seul nouvel essai (lot C). */
import { act, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import {
  _reinitialiserChargement,
  MESSAGE_RESEAU,
  type OptionsWidget,
  type TurnstileApi,
} from "./turnstile";
import { useTurnstile } from "./useTurnstile";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const CLE_TEST = "1x00000000000000000000AA";
const refusRobot = (statut = 400) =>
  new ApiError("Vérification anti-robot requise.", statut, {
    action_requise: "verifier_robot",
  });

let racine: ReturnType<typeof createRoot> | null = null;
let robot: ReturnType<typeof useTurnstile>;
let options: OptionsWidget | null;
let jetons: string[];
let faux: TurnstileApi & { [k: string]: ReturnType<typeof vi.fn> };

type Robot = ReturnType<typeof useTurnstile>;

function Sonde({
  precharger,
  surRobot,
}: {
  precharger: boolean;
  surRobot: (r: Robot) => void;
}) {
  const r = useTurnstile("register", { precharger });
  useEffect(() => {
    surRobot(r);
  });
  return r.zone;
}

function monter(precharger = false) {
  const conteneur = document.createElement("div");
  document.body.appendChild(conteneur);
  racine = createRoot(conteneur);
  act(() =>
    racine!.render(
      <Sonde
        precharger={precharger}
        surRobot={(r) => {
          robot = r;
        }}
      />,
    ),
  );
}

beforeEach(() => {
  options = null;
  jetons = ["jeton-1", "jeton-2", "jeton-3", "jeton-4", "jeton-5"];
  faux = {
    render: vi.fn((_c: HTMLElement, o: OptionsWidget) => {
      options = o;
      return "widget-1";
    }),
    // Défi réussi sans interaction : le jeton suivant arrive aussitôt.
    execute: vi.fn(() => options?.callback(jetons.shift()!)),
    reset: vi.fn(),
    remove: vi.fn(),
  };
});

afterEach(() => {
  act(() => racine?.unmount());
  racine = null;
  document.body.innerHTML = "";
  delete window.turnstile;
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  _reinitialiserChargement();
});

describe("sans clé de site", () => {
  it("aucun script ; l'appel part sans jeton", async () => {
    vi.stubEnv("VITE_TURNSTILE_SITE_KEY", "");
    const ajout = vi.spyOn(document.head, "appendChild");
    monter(true);
    const appel = vi.fn().mockResolvedValue("ok");
    await expect(robot.proteger(appel)).resolves.toBe("ok");
    expect(appel).toHaveBeenCalledWith(undefined);
    expect(ajout).not.toHaveBeenCalled();
  });
});

describe("avec clé de site", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_TURNSTILE_SITE_KEY", CLE_TEST);
    window.turnstile = faux;
  });

  it("rendu explicite en mode execute, action exacte ; le jeton est transmis", async () => {
    monter();
    const appel = vi.fn().mockResolvedValue("ok");
    await expect(robot.proteger(appel)).resolves.toBe("ok");
    expect(appel).toHaveBeenCalledWith("jeton-1");
    expect(options).toMatchObject({
      sitekey: CLE_TEST,
      action: "register",
      execution: "execute",
      appearance: "interaction-only",
      language: "fr",
    });
  });

  it("jeton à usage unique : reset avant chaque nouvel execute", async () => {
    monter();
    await robot.proteger(vi.fn().mockResolvedValue(1));
    expect(faux.reset).not.toHaveBeenCalled();
    const appel = vi.fn().mockResolvedValue(2);
    await robot.proteger(appel);
    expect(faux.render).toHaveBeenCalledOnce();
    expect(faux.reset).toHaveBeenCalledWith("widget-1");
    expect(appel).toHaveBeenCalledWith("jeton-2");
  });

  it("refus verifier_robot : un seul nouvel essai avec un jeton neuf", async () => {
    monter();
    const appel = vi
      .fn()
      .mockRejectedValueOnce(refusRobot(403))
      .mockResolvedValueOnce("ok");
    await expect(robot.proteger(appel)).resolves.toBe("ok");
    expect(appel.mock.calls).toEqual([["jeton-1"], ["jeton-2"]]);

    const toujours = vi.fn().mockRejectedValue(refusRobot(403));
    await expect(robot.proteger(toujours)).rejects.toThrow(
      "Vérification anti-robot requise.",
    );
    expect(toujours).toHaveBeenCalledTimes(2);
  });

  it("une autre erreur ne relance pas", async () => {
    monter();
    const appel = vi
      .fn()
      .mockRejectedValue(new ApiError("Identifiants invalides", 401));
    await expect(robot.proteger(appel)).rejects.toThrow(
      "Identifiants invalides",
    );
    expect(appel).toHaveBeenCalledOnce();
  });

  it("apresRefus : premier appel sans widget, jeton seulement après le 400", async () => {
    monter();
    const appel = vi.fn().mockResolvedValue("ok");
    await robot.proteger(appel, { apresRefus: true });
    expect(appel).toHaveBeenCalledWith(undefined);
    expect(faux.render).not.toHaveBeenCalled();

    const refuse = vi
      .fn()
      .mockRejectedValueOnce(refusRobot())
      .mockResolvedValueOnce("ok");
    await robot.proteger(refuse, { apresRefus: true });
    expect(refuse.mock.calls).toEqual([[undefined], ["jeton-1"]]);
  });

  it("erreur du widget : appel sans jeton ; refus du serveur reformulé (réseau)", async () => {
    faux.execute = vi.fn(() => options?.["error-callback"]("300030"));
    monter();
    const appel = vi.fn().mockRejectedValue(refusRobot());
    await expect(robot.proteger(appel)).rejects.toThrow(MESSAGE_RESEAU);
    expect(appel).toHaveBeenCalledOnce();
    expect(appel).toHaveBeenCalledWith(undefined);
  });

  it("écran quitté pendant le défi : aucune requête ne part", async () => {
    faux.execute = vi.fn(); // défi en attente (case à cocher non résolue)
    monter();
    const appel = vi.fn().mockResolvedValue("ok");
    const promesse = robot.proteger(appel);
    await vi.waitFor(() => expect(faux.execute).toHaveBeenCalled());
    act(() => racine!.unmount());
    racine = null;
    await expect(promesse).rejects.toMatchObject({ name: "AbortError" });
    expect(appel).not.toHaveBeenCalled();
  });

  it("deux envois simultanés partagent le même défi", async () => {
    let resoudre: () => void = () => undefined;
    faux.execute = vi.fn(() => {
      resoudre = () => options?.callback(jetons.shift()!);
    });
    monter();
    const a = vi.fn().mockResolvedValue("a");
    const b = vi.fn().mockResolvedValue("b");
    const pa = robot.proteger(a);
    const pb = robot.proteger(b);
    await vi.waitFor(() => expect(faux.execute).toHaveBeenCalledOnce());
    resoudre();
    await Promise.all([pa, pb]);
    expect(a).toHaveBeenCalledWith("jeton-1");
    expect(b).toHaveBeenCalledWith("jeton-1");
  });

  it("zone annoncée aux lecteurs d'écran", () => {
    monter();
    const zone = document.querySelector('[data-testid="zone-turnstile"]')!;
    expect(zone.getAttribute("role")).toBe("group");
    expect(zone.getAttribute("aria-label")).toBe("Vérification anti-robot");
  });

  it("démontage : le widget est retiré", async () => {
    monter();
    await robot.proteger(vi.fn().mockResolvedValue(1));
    act(() => racine!.unmount());
    racine = null;
    expect(faux.remove).toHaveBeenCalledWith("widget-1");
  });
});

describe("script injoignable", () => {
  it("l'appel part sans jeton (le serveur décide) ; message réseau si refus", async () => {
    vi.stubEnv("VITE_TURNSTILE_SITE_KEY", CLE_TEST);
    vi.spyOn(document.head, "appendChild").mockImplementation(
      <T extends Node>(n: T) => {
        queueMicrotask(() =>
          (n as unknown as HTMLScriptElement).onerror?.(new Event("error")),
        );
        return n;
      },
    );
    monter();
    const passe = vi.fn().mockResolvedValue("ok");
    await expect(robot.proteger(passe)).resolves.toBe("ok"); // mode observer
    expect(passe).toHaveBeenCalledWith(undefined);

    const bloque = vi.fn().mockRejectedValue(refusRobot());
    await expect(robot.proteger(bloque)).rejects.toThrow(MESSAGE_RESEAU);
  });
});
