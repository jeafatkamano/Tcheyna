/**
 * pieces.ts — Règles d'affichage des pièces d'identité (lot A).
 *
 * Miroir de `TenantPassport.identite_complete` (backend) : une CNI ne part en
 * vérification qu'avec ses deux faces ; un passeport seul suffit. Le serveur
 * reste seul juge (file d'attente, validation) : ces fonctions ne servent
 * qu'à dire à l'utilisateur ce qu'il lui reste à envoyer.
 */

export type TypePiece = "cni_recto" | "cni_verso" | "passport" | "income";

/** Poids maximal d'une pièce, aligné sur `stockage.TAILLE_MAX["documents"]`. */
export const POIDS_MAX_PIECE_MO = 8;

/** Conseil affiché près des envois, repris du motif de refus du serveur. */
export const CONSEIL_PHOTO =
  "Posez la pièce à plat près d'une fenêtre, cadrez ses quatre coins, sans flash ni reflet.";

type Presence = Partial<Record<TypePiece, boolean>>;

/** Vrai si la pièce d'identité peut être examinée : recto et verso, ou passeport. */
export function identiteComplete(presence: Presence): boolean {
  return Boolean((presence.cni_recto && presence.cni_verso) || presence.passport);
}

/**
 * Message pour une face de CNI tant que l'autre manque (et qu'aucun passeport
 * n'a été envoyé), sinon null.
 */
export function faceManquante(type: TypePiece, presence: Presence): string | null {
  if (identiteComplete(presence)) return null;
  if (type === "cni_recto" && presence.cni_recto && !presence.cni_verso)
    return "Reçu — ajoutez le verso pour lancer la vérification";
  if (type === "cni_verso" && presence.cni_verso && !presence.cni_recto)
    return "Reçu — ajoutez le recto pour lancer la vérification";
  if (type === "cni_verso" && presence.cni_recto && !presence.cni_verso)
    return "À ajouter pour lancer la vérification";
  if (type === "cni_recto" && presence.cni_verso && !presence.cni_recto)
    return "À ajouter pour lancer la vérification";
  return null;
}
