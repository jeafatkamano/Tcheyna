/**
 * ConclusionLocation.tsx — Conclusion d'une location, déclarée par une partie
 * et confirmée par l'autre (lot 2.5 suite, D8).
 *
 * Partagé par les candidatures du locataire et les demandes reçues par le
 * bailleur (ou l'agence). Sur une candidature acceptée :
 *   • aucune déclaration : bouton « Déclarer la location conclue » ;
 *   • déclarée par moi : en attente de l'autre partie jusqu'à l'échéance ;
 *   • déclarée par l'autre partie : « Confirmer » ou « Contester ».
 * Sans réponse à l'échéance, le serveur confirme d'office (tâche de nuit).
 */
import { CheckCircle2, Clock, Handshake, XCircle } from "lucide-react";
import { useState } from "react";

import { matchesAPI, type Match } from "../api";
import { ApiError } from "../api/client";
import { useAction } from "../hooks/useApi";
import { formatDate } from "../lib/format";
import { MessageErreur } from "./Etats";

export type PartieLocation = "bailleur" | "locataire";

interface Props {
  match: Match;
  /** Partie de l'utilisateur connecté. */
  partie: PartieLocation;
  /** Appelé après une déclaration, une confirmation ou une contestation. */
  onChange: () => void;
}

const AUTRE: Record<PartieLocation, { sujet: string; de: string }> = {
  bailleur: { sujet: "Le locataire", de: "du locataire" },
  locataire: { sujet: "Le propriétaire", de: "du propriétaire" },
};

/** Refus qui disent que la candidature a changé côté serveur (confirmée
 * d'office, contestée, retirée…) : la liste est rechargée pour ne pas laisser
 * à l'écran un bouton devenu sans objet. */
const STATUTS_PERIMES = new Set([400, 403, 409]);

export function ConclusionLocation({ match, partie, onChange }: Props) {
  const [avis, setAvis] = useState<string | null>(null);

  function rechargerSiPerime<Args extends unknown[], R>(action: (...args: Args) => Promise<R>) {
    return async (...args: Args) => {
      try {
        return await action(...args);
      } catch (err) {
        if (err instanceof ApiError && STATUTS_PERIMES.has(err.statut)) onChange();
        throw err;
      }
    };
  }

  const conclusion = useAction(rechargerSiPerime(matchesAPI.conclure));
  const contestation = useAction(rechargerSiPerime(matchesAPI.contester));
  const enCours = conclusion.enCours || contestation.enCours;

  if (match.status !== "accepted") return null;

  const declarant = match.conclusion_declaree_par ?? null;
  const echeance = match.confirmation_automatique_le
    ? formatDate(match.confirmation_automatique_le)
    : null;
  const autre = AUTRE[partie];

  async function declarer() {
    const avertissement =
      partie === "bailleur"
        ? "Déclarer la location conclue avec ce candidat ? Le locataire aura 7 jours pour confirmer ou contester. À la confirmation, les autres candidatures seront refusées."
        : "Déclarer la location conclue ? Le propriétaire aura 7 jours pour confirmer ou contester.";
    if (!window.confirm(avertissement)) return;
    setAvis(null);
    if (await conclusion.executer(match.id)) onChange();
  }

  async function confirmer() {
    const avertissement =
      partie === "bailleur"
        ? "Confirmer que la location est conclue ? Les autres candidatures seront refusées."
        : "Confirmer que la location est conclue ?";
    if (!window.confirm(avertissement)) return;
    setAvis(null);
    const reponse = await conclusion.executer(match.id);
    if (!reponse) return;
    // La déclaration n'était plus en attente quand le serveur a reçu le clic
    // (contestée depuis un autre appareil, liste périmée) : il a enregistré
    // une déclaration de l'appelant au lieu de confirmer.
    if (reponse.conclusion === "declaree") {
      setAvis(
        `La déclaration ${autre.de} n'était plus en attente : c'est votre déclaration qui est enregistrée, à confirmer par l'autre partie.`,
      );
    }
    onChange();
  }

  async function contester() {
    if (
      !window.confirm(
        `Contester la déclaration ${autre.de} ? La candidature restera acceptée, sans location conclue.`,
      )
    )
      return;
    if (await contestation.executer(match.id)) onChange();
  }

  const erreur = <MessageErreur message={conclusion.erreur ?? contestation.erreur} />;

  if (declarant === null) {
    return (
      <div className="space-y-2">
        <button
          type="button"
          onClick={declarer}
          disabled={enCours}
          className="w-full min-h-[44px] flex items-center justify-center gap-1.5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-50"
          style={{ background: "#047857" }}
        >
          <Handshake size={15} />
          {partie === "bailleur"
            ? "Déclarer la location conclue avec ce candidat"
            : "Déclarer la location conclue"}
        </button>
        {erreur}
      </div>
    );
  }

  const depuis = match.conclusion_declaree_le
    ? ` le ${formatDate(match.conclusion_declaree_le)}`
    : "";

  if (declarant === partie) {
    return (
      <div className="space-y-2">
        <div
          className="flex items-start gap-2 px-3 py-2.5 rounded-xl"
          style={{ background: "#ECFDF5" }}
          role="status"
        >
          <Clock size={15} style={{ color: "#047857", flexShrink: 0, marginTop: 1 }} />
          <p className="text-sm" style={{ color: "#065F46" }}>
            Vous avez déclaré la location conclue{depuis}. En attente {autre.de}
            {echeance ? ` : sans réponse, elle sera confirmée le ${echeance}.` : "."}
          </p>
        </div>
        {avis && (
          <p className="text-sm px-1" style={{ color: "#7C2D12" }} role="status">
            {avis}
          </p>
        )}
        {erreur}
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <div
        className="flex items-start gap-2 px-3 py-2.5 rounded-xl"
        style={{ background: "#FFF7ED" }}
        role="status"
      >
        <Handshake size={15} style={{ color: "#C2410C", flexShrink: 0, marginTop: 1 }} />
        <p className="text-sm" style={{ color: "#7C2D12" }}>
          {autre.sujet} a déclaré la location conclue{depuis}. Confirmez ou contestez
          {echeance ? ` avant le ${echeance} : sans réponse, elle sera confirmée automatiquement.` : "."}
        </p>
      </div>
      <div className="flex gap-2">
        <button
          type="button"
          onClick={contester}
          disabled={enCours}
          className="flex-1 min-h-[44px] flex items-center justify-center gap-1.5 py-2.5 rounded-xl text-sm font-semibold disabled:opacity-50"
          style={{ background: "#F1F5F9", color: "#475569" }}
        >
          <XCircle size={15} />
          Contester
        </button>
        <button
          type="button"
          onClick={confirmer}
          disabled={enCours}
          className="flex-[2] min-h-[44px] flex items-center justify-center gap-1.5 py-2.5 rounded-xl text-sm font-semibold text-white disabled:opacity-50"
          style={{ background: "#047857" }}
        >
          <CheckCircle2 size={15} />
          Confirmer la location
        </button>
      </div>
      {erreur}
    </div>
  );
}
