/**
 * turnstile.ts — Chargement de Cloudflare Turnstile et lecture des refus
 * anti-robot du serveur (lot C).
 *
 * Le serveur reste seul juge (`TURNSTILE_MODE` : off / observer / bloquer) :
 * le client ne bloque jamais lui-même. Sans clé de site, ou si le script ne
 * charge pas (réseau coupé), la requête part sans jeton et le serveur décide.
 */
import { ApiError } from "../api/client";

/** Clé publique du widget. Vide : Turnstile n'est jamais chargé. */
export function cleSite(): string {
  return String(import.meta.env.VITE_TURNSTILE_SITE_KEY ?? "").trim();
}

/** En-tête lu par `exiger_humain` (backend/app/services/turnstile.py). */
export const EN_TETE = "X-Turnstile-Jeton";

/**
 * Actions du widget : le serveur refuse un jeton dont l'action ne correspond
 * pas exactement à celle de la route (contrôle strict).
 */
export type ActionTurnstile =
  | "register"
  | "login"
  | "send_otp"
  | "mot_de_passe_oublie";

export const URL_SCRIPT =
  "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

/** Réseau lent (2G/3G à Conakry) : marge large, sans attendre indéfiniment. */
export const DELAI_CHARGEMENT_MS = 15_000;

export const MESSAGE_RESEAU =
  "Vérification anti-robot impossible : vérifiez votre connexion puis réessayez.";

export interface OptionsWidget {
  sitekey: string;
  action: ActionTurnstile;
  execution: "execute";
  appearance: "interaction-only";
  language: string;
  "refresh-expired": "manual";
  callback: (jeton: string) => void;
  "error-callback": (code?: string) => boolean | void;
  "expired-callback": () => void;
  "timeout-callback": () => void;
  "before-interactive-callback": () => void;
}

export interface TurnstileApi {
  render: (
    conteneur: HTMLElement,
    options: OptionsWidget,
  ) => string | undefined;
  execute: (conteneur: HTMLElement | string) => void;
  reset: (widgetId?: string) => void;
  remove: (widgetId?: string) => void;
}

declare global {
  interface Window {
    turnstile?: TurnstileApi;
  }
}

/** Vrai si une clé de site est configurée pour ce build. */
export function turnstileActif(): boolean {
  return cleSite() !== "";
}

/** Refus anti-robot du serveur : 400 (jeton absent) ou 403 (jeton refusé). */
export function exigeRobot(err: unknown): boolean {
  if (!(err instanceof ApiError) || (err.statut !== 400 && err.statut !== 403))
    return false;
  const details = err.details as
    | { action_requise?: unknown }
    | null
    | undefined;
  return details?.action_requise === "verifier_robot";
}

let chargement: Promise<TurnstileApi> | null = null;

/**
 * Charge le script une seule fois. Un échec (hors ligne, délai) libère la
 * promesse : la tentative suivante recharge.
 */
export function chargerScript(): Promise<TurnstileApi> {
  if (window.turnstile) return Promise.resolve(window.turnstile);
  if (chargement) return chargement;

  chargement = new Promise<TurnstileApi>((resolve, reject) => {
    // Pas d'attribut `integrity` : Cloudflare met api.js à jour sans
    // changer l'URL et déconseille le SRI. La CSP limite l'origine.
    const script = document.createElement("script");
    script.src = URL_SCRIPT;
    script.async = true;
    script.defer = true;

    const echouer = (raison: string) => {
      clearTimeout(minuterie);
      script.remove();
      chargement = null;
      reject(new Error(raison));
    };
    const minuterie = setTimeout(
      () => echouer("Turnstile : délai de chargement dépassé."),
      DELAI_CHARGEMENT_MS,
    );

    script.onload = () => {
      clearTimeout(minuterie);
      if (window.turnstile) resolve(window.turnstile);
      else echouer("Turnstile : script chargé sans API.");
    };
    script.onerror = () => echouer("Turnstile : script introuvable.");
    document.head.appendChild(script);
  });
  return chargement;
}

/** Réservé aux tests : oublie un chargement en cours ou passé. */
export function _reinitialiserChargement(): void {
  chargement = null;
}
