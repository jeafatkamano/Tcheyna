/**
 * ModalePaiement.tsx — Déclenchement d'un paiement Mobile Money.
 *
 * Le montant n'est jamais décidé ici : il est affiché à titre indicatif, mais
 * c'est le serveur qui le calcule et l'impose. Un client qui enverrait un
 * autre montant serait ignoré.
 *
 * Sans passerelle configurée, le paiement est enregistré « en attente » au
 * lieu d'échouer — le parcours reste parcourable de bout en bout.
 */
import { Check, CheckCircle, ExternalLink, Smartphone, X } from "lucide-react";
import { useState, type KeyboardEvent } from "react";

import { paiementsAPI, type TypePaiementPayable } from "../api";
import { useAction } from "../hooks/useApi";
import { formatMontant } from "../lib/format";
import { MessageErreur } from "./Etats";

/** Opérateurs réellement utilisés à Conakry, dans l'ordre de leur part de marché. */
// `sigle` et `encre` : pastille de l'opérateur, texte lisible sur sa couleur.
const METHODES = [
  { valeur: "orange_money", label: "Orange Money", couleur: "#FF6600", sigle: "OM", encre: "#000000" },
  { valeur: "mtn_momo", label: "MTN MoMo", couleur: "#FFCC00", sigle: "MTN", encre: "#1E293B" },
  { valeur: "wave", label: "Wave", couleur: "#1DC3F0", sigle: "W", encre: "#0F2040" },
  { valeur: "moov", label: "Moov Money", couleur: "#0066B3", sigle: "M", encre: "#FFFFFF" },
] as const;

interface Props {
  type: TypePaiementPayable;
  titre: string;
  /** Ce que le paiement débloque, dit simplement. */
  description: string;
  montant: number;
  devise?: string;
  matchId?: string;
  listingId?: string;
  onFerme: () => void;
  onPaye?: () => void;
}

export function ModalePaiement({
  type,
  titre,
  description,
  montant,
  devise = "GNF",
  matchId,
  listingId,
  onFerme,
  onPaye,
}: Props) {
  const [methode, setMethode] = useState<string>("orange_money");
  const [enAttente, setEnAttente] = useState<string | null>(null);

  const paiement = useAction(paiementsAPI.initier);

  /** Groupe radio : les flèches changent d'opérateur, comme un groupe natif. */
  function surTouche(e: KeyboardEvent<HTMLDivElement>) {
    const sens = ["ArrowRight", "ArrowDown"].includes(e.key) ? 1 : ["ArrowLeft", "ArrowUp"].includes(e.key) ? -1 : 0;
    if (!sens) return;
    e.preventDefault();
    const i = METHODES.findIndex((m) => m.valeur === methode);
    const suivante = (i + sens + METHODES.length) % METHODES.length;
    setMethode(METHODES[suivante].valeur);
    e.currentTarget.querySelectorAll<HTMLButtonElement>('[role="radio"]')[suivante]?.focus();
  }

  async function payer() {
    const reponse = await paiement.executer({
      type_paiement: type,
      match_id: matchId,
      listing_id: listingId,
      methode,
    });
    if (!reponse) return;

    if (reponse.payment_url) {
      // La saisie du code Mobile Money se fait chez l'opérateur, jamais ici.
      window.location.href = reponse.payment_url;
      return;
    }

    // Passerelle non configurée : le paiement existe, il reste à confirmer.
    setEnAttente(reponse.paiement.reference);
    onPaye?.();
  }

  if (enAttente) {
    return (
      <Coquille onFerme={onFerme}>
        <div className="flex flex-col items-center text-center gap-3 py-4">
          <span className="motion-safe:animate-pop">
            <CheckCircle size={48} style={{ color: "#F59E0B" }} aria-hidden="true" />
          </span>
          <h3 className="font-bold text-lg" style={{ color: "#1E293B" }}>
            Paiement enregistré
          </h3>
          <p className="text-sm text-gray-500 leading-relaxed">
            Référence <strong>{enAttente}</strong>. Le règlement Mobile Money n'est pas encore activé sur la plateforme
            : votre demande reste au statut « en attente » et sera confirmée dès l'activation.
          </p>
          <button
            onClick={onFerme}
            className="appui w-full mt-2 h-14 rounded-[18px] font-bold text-white"
            style={{ background: "#0F2040" }}
          >
            Compris
          </button>
        </div>
      </Coquille>
    );
  }

  return (
    <Coquille onFerme={onFerme}>
      {/* Récapitulatif : ce que l'on paie, ce que ça débloque, le total */}
      <div
        className="rounded-[22px] bg-white overflow-hidden mb-5"
        style={{ boxShadow: "var(--ombre-douce)", border: "1px solid #F1F5F9" }}
      >
        <div style={{ padding: "16px 16px 14px" }}>
          <h3 className="m-0 font-bold" style={{ fontSize: 17, color: "#1E293B" }}>
            {titre}
          </h3>
          <p className="m-0 mt-1.5 text-sm leading-relaxed" style={{ color: "#475569" }}>
            {description}
          </p>
        </div>
        <div
          className="flex items-center justify-between gap-3"
          style={{ padding: "14px 16px", background: "#FAFBFD", borderTop: "1px solid #F1F5F9" }}
        >
          <span className="text-sm font-bold" style={{ color: "#1E293B" }}>
            Montant à régler
          </span>
          <span className="font-extrabold" style={{ color: "#C2410C", fontSize: 20 }}>
            {formatMontant(montant, devise)}
          </span>
        </div>
      </div>

      <p id="moyen-paiement" className="m-0 text-sm font-semibold mb-2.5" style={{ color: "#334155" }}>
        Moyen de paiement
      </p>
      <div
        role="radiogroup"
        aria-labelledby="moyen-paiement"
        onKeyDown={surTouche}
        className="grid grid-cols-2 gap-3 mb-5"
      >
        {METHODES.map((m) => {
          const actif = methode === m.valeur;
          return (
            <button
              key={m.valeur}
              type="button"
              role="radio"
              aria-checked={actif}
              tabIndex={actif ? 0 : -1}
              onClick={() => setMethode(m.valeur)}
              className="appui relative h-16 flex items-center gap-2.5 px-3 rounded-2xl text-sm font-bold transition-colors"
              style={{
                background: actif ? "#FFF7ED" : "#FFFFFF",
                border: `2px solid ${actif ? "#EA580C" : "#E2E8F0"}`,
                color: "#1E293B",
              }}
            >
              <span
                className="w-8 h-8 rounded-[9px] flex items-center justify-center shrink-0 font-extrabold"
                style={{ background: m.couleur, color: m.encre, fontSize: 10 }}
                aria-hidden="true"
              >
                {m.sigle}
              </span>
              <span className="text-left leading-tight">{m.label}</span>
              {actif && (
                <span
                  className="absolute -top-2 -right-2 w-[22px] h-[22px] rounded-full flex items-center justify-center motion-safe:animate-pop"
                  style={{ background: "#EA580C", border: "3px solid #FFFFFF" }}
                  aria-hidden="true"
                >
                  <Check size={10} strokeWidth={4} color="#FFFFFF" />
                </span>
              )}
            </button>
          );
        })}
      </div>

      <MessageErreur message={paiement.erreur} />

      <button
        onClick={payer}
        disabled={paiement.enCours}
        className="bouton-action appui w-full mt-3 h-14 rounded-[18px] font-bold flex items-center justify-center gap-2"
        style={{ fontSize: 16 }}
      >
        {paiement.enCours ? (
          "Ouverture du paiement…"
        ) : (
          <>
            <Smartphone size={18} aria-hidden="true" />
            Payer {formatMontant(montant, devise)}
            <ExternalLink size={15} aria-hidden="true" />
          </>
        )}
      </button>

      <p className="text-xs text-center mt-3 leading-relaxed" style={{ color: "#64748B" }}>
        Vous serez redirigé vers votre opérateur pour valider avec votre code secret. Un reçu numérique sera disponible
        pour vous et pour l'autre partie.
      </p>
    </Coquille>
  );
}

/** Feuille qui monte du bas (courbe « tiroir » iOS), voile qui apparaît en fondu. */
function Coquille({ children, onFerme }: { children: React.ReactNode; onFerme: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-end lg:items-center lg:justify-center">
      <div
        className="absolute inset-0 motion-safe:animate-fondu"
        style={{ background: "rgba(15,32,64,0.5)" }}
        onClick={onFerme}
      />
      <div
        className="relative w-full rounded-t-[30px] motion-safe:animate-feuille lg:max-w-lg lg:rounded-[30px] lg:motion-safe:animate-pop"
        style={{
          background: "white",
          padding: "12px 22px 24px",
          maxHeight: "90vh",
          overflowY: "auto",
          paddingBottom: "calc(24px + var(--inset-bas))",
          boxShadow: "0 -12px 40px rgba(15,32,64,0.2)",
        }}
      >
        <div
          className="w-10 h-[5px] rounded-full mx-auto mb-5 lg:invisible"
          style={{ background: "#E2E8F0" }}
          aria-hidden="true"
        />
        <button
          onClick={onFerme}
          className="appui absolute top-3 right-3 w-11 h-11 flex items-center justify-center rounded-full"
          style={{ color: "#64748B" }}
          aria-label="Fermer"
        >
          <X size={20} />
        </button>
        {children}
      </div>
    </div>
  );
}

/** Bouton standard ouvrant un paiement, pour uniformiser les appels. */
export function BoutonPaiement({
  label,
  montant,
  devise = "GNF",
  onClick,
  variante = "principal",
}: {
  label: string;
  montant?: number;
  devise?: string;
  onClick: () => void;
  variante?: "principal" | "secondaire";
}) {
  const principal = variante === "principal";
  return (
    <button
      onClick={onClick}
      className={`${principal ? "bouton-action" : ""} appui w-full flex items-center justify-center gap-2 py-3 rounded-xl text-sm font-semibold`}
      style={principal ? undefined : { background: "#FFF7ED", color: "#9A3412" }}
    >
      <Smartphone size={15} />
      {label}
      {montant != null && ` · ${formatMontant(montant, devise)}`}
    </button>
  );
}
