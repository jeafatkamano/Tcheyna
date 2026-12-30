/**
 * useGrandEcran.ts — Vrai à partir de 1024 px de large (point `lg` de
 * Tailwind) : le site prend alors sa mise en page d'ordinateur.
 *
 * À réserver à ce qui change de structure (barre du haut au lieu de la barre
 * du bas, colonne de filtres, discussion en deux volets) ; une simple
 * différence de taille ou de colonnes s'écrit en classes `lg:`. Un seul des
 * deux arbres est monté : rien n'est chargé ni lu en double.
 */
import { useSyncExternalStore } from "react";

export const REQUETE_GRAND_ECRAN = "(min-width: 1024px)";

const requete = () =>
  typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia(REQUETE_GRAND_ECRAN)
    : null;

function abonner(prevenir: () => void) {
  const r = requete();
  r?.addEventListener?.("change", prevenir);
  return () => r?.removeEventListener?.("change", prevenir);
}

export function useGrandEcran(): boolean {
  return useSyncExternalStore(
    abonner,
    () => requete()?.matches ?? false,
    () => false,
  );
}
