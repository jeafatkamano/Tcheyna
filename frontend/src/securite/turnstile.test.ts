/** Chargeur Turnstile et lecture des refus anti-robot (lot C). */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import {
  _reinitialiserChargement,
  chargerScript,
  DELAI_CHARGEMENT_MS,
  exigeRobot,
  type TurnstileApi,
  URL_SCRIPT,
} from "./turnstile";

const faux: TurnstileApi = {
  render: vi.fn(),
  execute: vi.fn(),
  reset: vi.fn(),
  remove: vi.fn(),
};
let scripts: HTMLScriptElement[];

beforeEach(() => {
  scripts = [];
  // Intercepte l'insertion : aucun téléchargement réel.
  vi.spyOn(document.head, "appendChild").mockImplementation(
    <T extends Node>(n: T) => {
      scripts.push(n as unknown as HTMLScriptElement);
      return n;
    },
  );
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
  delete window.turnstile;
  _reinitialiserChargement();
});

describe("exigeRobot", () => {
  it("vrai pour 400 ou 403 avec action_requise verifier_robot", () => {
    expect(
      exigeRobot(new ApiError("x", 400, { action_requise: "verifier_robot" })),
    ).toBe(true);
    expect(
      exigeRobot(new ApiError("x", 403, { action_requise: "verifier_robot" })),
    ).toBe(true);
  });

  it("faux sinon", () => {
    expect(
      exigeRobot(
        new ApiError("x", 403, { action_requise: "verifier_telephone" }),
      ),
    ).toBe(false);
    expect(
      exigeRobot(new ApiError("x", 401, { action_requise: "verifier_robot" })),
    ).toBe(false);
    expect(exigeRobot(new ApiError("x", 400))).toBe(false);
    expect(exigeRobot(new Error("x"))).toBe(false);
  });
});

describe("chargerScript", () => {
  it("un seul script, en rendu explicite, partagé par les appels simultanés", async () => {
    const a = chargerScript();
    const b = chargerScript();
    expect(scripts).toHaveLength(1);
    expect(scripts[0].src).toBe(URL_SCRIPT);
    window.turnstile = faux;
    scripts[0].onload?.(new Event("load"));
    await expect(a).resolves.toBe(faux);
    await expect(b).resolves.toBe(faux);
    await expect(chargerScript()).resolves.toBe(faux);
    expect(scripts).toHaveLength(1);
  });

  it("échec (hors ligne) : rejet, puis nouvel essai possible", async () => {
    const a = chargerScript();
    scripts[0].onerror?.(new Event("error"));
    await expect(a).rejects.toThrow();
    const b = chargerScript();
    expect(scripts).toHaveLength(2);
    window.turnstile = faux;
    scripts[1].onload?.(new Event("load"));
    await expect(b).resolves.toBe(faux);
  });

  it("délai dépassé : rejet", async () => {
    vi.useFakeTimers();
    const a = chargerScript();
    vi.advanceTimersByTime(DELAI_CHARGEMENT_MS);
    await expect(a).rejects.toThrow(/délai/);
  });
});
