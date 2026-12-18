/**
 * useTurnstile.tsx — Jeton anti-robot demandé au moment de l'envoi (lot C).
 *
 * Le widget est rendu en mode `execute` + `interaction-only` : rien ne
 * s'affiche ni ne tourne avant l'envoi, et Cloudflare ne montre une case à
 * cocher que s'il doute. Le jeton est frais (il expire en 5 min, plus vite
 * qu'une inscription n'est remplie) et à usage unique : `reset` avant chaque
 * `execute`.
 *
 * `proteger(appel)` :
 *   • obtient un jeton (ou rien : pas de clé, script injoignable) et appelle ;
 *   • sur un refus `verifier_robot`, redemande un jeton et réessaie UNE fois ;
 *   • `apresRefus` (connexion) : premier appel sans jeton, le script n'est
 *     chargé qu'après le 400 du serveur (au-delà de 3 échecs).
 * Le client ne bloque jamais : c'est le serveur qui décide (mode observer).
 */
import { useCallback, useEffect, useMemo, useRef } from "react";

import { ApiError } from "../api/client";
import {
  type ActionTurnstile,
  chargerScript,
  cleSite,
  exigeRobot,
  MESSAGE_RESEAU,
  turnstileActif,
} from "./turnstile";

/** Temps laissé à une éventuelle interaction (case à cocher) avant d'abandonner. */
export const DELAI_DEFI_MS = 120_000;

interface OptionsTurnstile {
  /** Charge le script dès l'affichage de l'écran (formulaire sûr d'être protégé). */
  precharger?: boolean;
}

interface OptionsProtection {
  /** Premier appel sans jeton ; le widget ne sert qu'après un refus du serveur. */
  apresRefus?: boolean;
}

export function useTurnstile(
  action: ActionTurnstile,
  { precharger = false }: OptionsTurnstile = {},
) {
  const conteneurRef = useRef<HTMLDivElement>(null);
  const widgetRef = useRef<string | null>(null);
  /** Conteneur où le widget a été rendu : s'il a été remplacé, on refait le rendu. */
  const conteneurWidgetRef = useRef<HTMLElement | null>(null);
  const terminerRef = useRef<((jeton?: string) => void) | null>(null);
  /** Défi en cours : un second appel simultané le partage au lieu de l'annuler. */
  const defiRef = useRef<Promise<string | undefined> | null>(null);
  /** Écran quitté : plus aucune requête ne part (ni inscription ni SMS). */
  const demonteRef = useRef(false);
  /** Dernier échec dû au réseau ou au widget (et non à un refus du serveur). */
  const echecRef = useRef(false);

  useEffect(() => {
    if (precharger && turnstileActif()) chargerScript().catch(() => undefined);
  }, [precharger]);

  useEffect(() => {
    // Remis à faux au montage : StrictMode démonte puis remonte en développement.
    demonteRef.current = false;
    return () => {
      demonteRef.current = true;
      terminerRef.current?.(undefined);
      if (widgetRef.current !== null) window.turnstile?.remove(widgetRef.current);
      widgetRef.current = null;
    };
  }, []);

  const executerDefi = useCallback(async (): Promise<string | undefined> => {
    if (!turnstileActif()) return undefined;
    let ts;
    try {
      ts = await chargerScript();
    } catch {
      echecRef.current = true;
      return undefined;
    }
    const conteneur = conteneurRef.current;
    if (!conteneur) return undefined;

    return new Promise<string | undefined>((resolve) => {
      const minuterie = setTimeout(() => terminer(undefined), DELAI_DEFI_MS);
      function terminer(jeton?: string) {
        clearTimeout(minuterie);
        if (terminerRef.current === terminer) terminerRef.current = null;
        if (jeton === undefined) echecRef.current = true;
        resolve(jeton);
      }
      terminerRef.current = terminer;

      try {
        if (
          widgetRef.current !== null &&
          conteneurWidgetRef.current !== conteneur
        ) {
          ts.remove(widgetRef.current);
          widgetRef.current = null;
        }
        if (widgetRef.current === null) {
          conteneurWidgetRef.current = conteneur;
          widgetRef.current =
            ts.render(conteneur, {
              sitekey: cleSite(),
              action,
              execution: "execute",
              appearance: "interaction-only",
              language: "fr",
              "refresh-expired": "manual",
              callback: (jeton) => terminerRef.current?.(jeton),
              "error-callback": () => {
                terminerRef.current?.(undefined);
                return true; // erreur traitée : pas de nouvel essai automatique du widget
              },
              // Le jeton sert aussitôt reçu : son expiration (5 min) ne
              // concerne pas un défi en cours, d'où rien à faire ici.
              "expired-callback": () => undefined,
              // Cloudflare doute et affiche la case : on l'amène à l'écran
              // (bas de formulaire, souvent sous le pli sur petit téléphone).
              "before-interactive-callback": () =>
                conteneur.scrollIntoView?.({ block: "center", behavior: "smooth" }),
              "timeout-callback": () => terminerRef.current?.(undefined),
            }) ?? null;
        } else {
          ts.reset(widgetRef.current);
        }
        ts.execute(conteneur);
      } catch {
        terminer(undefined);
      }
    });
  }, [action]);

  const obtenirJeton = useCallback((): Promise<string | undefined> => {
    if (!defiRef.current) {
      defiRef.current = executerDefi().finally(() => {
        defiRef.current = null;
      });
    }
    return defiRef.current;
  }, [executerDefi]);

  /** Lève une annulation si l'écran a disparu pendant l'attente du jeton. */
  const verifierMonte = useCallback(() => {
    if (demonteRef.current) throw new DOMException("Écran quitté", "AbortError");
  }, []);

  const proteger = useCallback(
    async <T,>(
      appel: (jeton?: string) => Promise<T>,
      { apresRefus = false }: OptionsProtection = {},
    ) => {
      echecRef.current = false;
      const premier = apresRefus ? undefined : await obtenirJeton();
      verifierMonte();
      try {
        return await appel(premier);
      } catch (err) {
        if (!exigeRobot(err)) throw err;
        echecRef.current = false;
        const second = await obtenirJeton();
        verifierMonte();
        if (second === undefined) throw reformuler(err, echecRef.current);
        try {
          return await appel(second);
        } catch (err2) {
          throw exigeRobot(err2) ? reformuler(err2, echecRef.current) : err2;
        }
      }
    },
    [obtenirJeton, verifierMonte],
  );

  const zone = useMemo(
    () => (
      <div
        ref={conteneurRef}
        data-testid="zone-turnstile"
        role="group"
        aria-label="Vérification anti-robot"
        className="flex justify-center empty:hidden"
      />
    ),
    [],
  );

  return { zone, proteger };
}

/** Refus du serveur dû à un widget injoignable : on le dit, plutôt que « requise ». */
function reformuler(err: unknown, echecReseau: boolean): unknown {
  if (!echecReseau || !(err instanceof ApiError)) return err;
  return new ApiError(MESSAGE_RESEAU, err.statut, err.details);
}
