import { describe, expect, it } from "vitest";

import { faceManquante, identiteComplete } from "./pieces";

describe("identiteComplete", () => {
  it("exige les deux faces de la CNI, ou un passeport", () => {
    expect(identiteComplete({})).toBe(false);
    expect(identiteComplete({ cni_recto: true })).toBe(false);
    expect(identiteComplete({ cni_verso: true })).toBe(false);
    expect(identiteComplete({ cni_recto: true, cni_verso: true })).toBe(true);
    expect(identiteComplete({ passport: true })).toBe(true);
  });
});

describe("faceManquante", () => {
  it("signale la face reçue et celle qui manque", () => {
    const rectoSeul = { cni_recto: true };
    expect(faceManquante("cni_recto", rectoSeul)).toMatch(/ajoutez le verso/);
    expect(faceManquante("cni_verso", rectoSeul)).toMatch(/À ajouter/);

    const versoSeul = { cni_verso: true };
    expect(faceManquante("cni_verso", versoSeul)).toMatch(/ajoutez le recto/);
    expect(faceManquante("cni_recto", versoSeul)).toMatch(/À ajouter/);
  });

  it("ne dit rien quand la pièce est complète ou absente", () => {
    expect(faceManquante("cni_recto", { cni_recto: true, cni_verso: true })).toBeNull();
    expect(faceManquante("cni_verso", { cni_recto: true, passport: true })).toBeNull();
    expect(faceManquante("cni_recto", {})).toBeNull();
    expect(faceManquante("income", { cni_recto: true })).toBeNull();
  });
});
