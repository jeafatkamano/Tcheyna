/**
 * ListingCard.tsx — Carte d'annonce, réutilisée partout (recherche,
 * recommandations, favoris, tableau de bord, biens du propriétaire).
 *
 * Refonte « photos en grand » (maquette validée le 23/12/2026) :
 *   - `compacte` : carte blanche, photo encadrée en haut avec le prix posé
 *     dessus, badge Certifiée en bas de la photo, favori en tuile orange
 *     pâle. 220 px pour le défilement horizontal, ou toute la largeur de sa
 *     colonne avec `grille` (accueil du locataire, deux colonnes) ;
 *   - pleine (par défaut) : ligne des résultats, vignette à gauche, titre,
 *     résumé, prix en orange et pastilles à droite.
 * Ce que la maquette ne dessine pas garde sa place : mise en avant,
 * « À vendre », propriétaire vérifié, statut, charges, groupe électrogène.
 */
import { Check, Heart, Zap } from "lucide-react";
import { Link } from "react-router";

import { urlFichier, type Listing } from "../api";
import { useGrandEcran } from "../hooks/useGrandEcran";
import { formatMontantCourt, labelTransaction, labelTypeBien } from "../lib/format";
import { HAUTEUR_REPLI, LARGEUR_REPLI } from "../lib/imageRepli";
import { transitionPage } from "../lib/transitions";
import { BadgeProprietaireVerifie } from "./BadgeVerification";
import { PastilleCompatibilite } from "./Pastille";
import { PhotoAnnonce } from "./PhotoAnnonce";

interface Props {
  listing: Listing;
  /** Bascule le favori. Le bouton n'apparaît que si ce gestionnaire est fourni. */
  onToggleFavori?: (listing: Listing) => void;
  /** Lien de destination — le propriétaire ouvre la gestion, pas la fiche publique. */
  to?: string;
  /** Carte à photo en haut (recommandations). 220 px de large, sauf avec `grille`. */
  compacte?: boolean;
  /** Carte compacte qui prend toute la largeur de sa colonne (grille de l'accueil). */
  grille?: boolean;
  /** Délai d'entrée, pour une apparition en cascade dans une liste. */
  delaiEntree?: number;
}

const TEXTE_SECONDAIRE = "#475569";

/** « Kipé, Ratoma · 3 pièces · 85 m² » : ce qui est connu, dans cet ordre. */
function resume(listing: Listing, avecSurface: boolean) {
  const lieu = listing.quartier ?? listing.ville;
  const pieces =
    listing.nb_pieces != null
      ? `${listing.nb_pieces} ${listing.nb_pieces > 1 ? "pièces" : "pièce"}`
      : labelTypeBien(listing.type_bien);
  const surface = avecSurface && listing.superficie != null ? `${listing.superficie} m²` : null;
  return [lieu, pieces, surface].filter(Boolean).join(" · ");
}

/** Badge vert « Certifiée » posé sur la photo. */
function BadgeCertifiePhoto() {
  return (
    <span
      className="inline-flex items-center gap-1 rounded-[10px] text-white font-bold"
      style={{ padding: "4px 8px 4px 5px", background: "#047857", fontSize: 11 }}
    >
      <Check size={12} strokeWidth={3} aria-hidden="true" />
      Certifiée
    </span>
  );
}

function BadgeEnAvant() {
  return (
    <span
      className="inline-flex items-center gap-1 rounded-[10px] font-bold"
      style={{ padding: "4px 8px", background: "#FEF3C7", color: "#92400E", fontSize: 11 }}
    >
      <Zap size={11} aria-hidden="true" />
      En avant
    </span>
  );
}

/** Tuile orange pâle du favori ; le cœur rebondit au toucher. */
function BoutonFavori({
  listing,
  onToggleFavori,
  className,
}: {
  listing: Listing;
  onToggleFavori: (listing: Listing) => void;
  className: string;
}) {
  return (
    <button
      type="button"
      onClick={(e) => {
        e.preventDefault();
        e.stopPropagation();
        onToggleFavori(listing);
      }}
      // 44 px de zone de toucher autour d'une tuile de 34 px.
      className={`ressort absolute w-11 h-11 flex items-center justify-center ${className}`}
      aria-label={listing.is_favorite ? "Retirer des favoris" : "Ajouter aux favoris"}
      aria-pressed={Boolean(listing.is_favorite)}
    >
      <span
        className="w-[34px] h-[34px] rounded-[11px] flex items-center justify-center"
        style={{ background: "var(--orange-pale)" }}
      >
        <Heart
          size={16}
          strokeWidth={2.2}
          fill={listing.is_favorite ? "#EA580C" : "none"}
          stroke="#EA580C"
          aria-hidden="true"
        />
      </span>
    </button>
  );
}

export function ListingCard({ listing, onToggleFavori, to, compacte = false, grille = false, delaiEntree }: Props) {
  const pc = useGrandEcran();
  // urlFichier : en développement sans Supabase, les photos sont des chemins
  // relatifs (/uploads/…) servis par l'API, pas par le serveur du frontend.
  const photo = urlFichier(listing.images?.[0]);
  const destination = to ?? `/listing/${listing.id}`;
  const entree =
    delaiEntree !== undefined
      ? { className: "motion-safe:animate-monte", style: { animationDelay: `${delaiEntree}ms` } }
      : { className: "", style: {} };
  const prix = formatMontantCourt(listing.prix, listing.devise);

  if (compacte) {
    // Grille sur ordinateur : photo plus haute, prix en orange sous la photo.
    const large = pc && grille;
    return (
      <div
        className={`survol relative bg-white ${grille ? "w-full min-w-0" : "w-[220px] shrink-0 snap-start"} ${entree.className}`}
        style={{ borderRadius: 22, padding: 8, boxShadow: "var(--ombre-douce)", ...entree.style }}
      >
        <Link
          to={destination}
          viewTransition={transitionPage()}
          className="appui carte-photo block no-underline"
          style={{ color: "#1E293B" }}
        >
          <div
            className="relative overflow-hidden"
            style={{ height: large ? 208 : grille ? 176 : 128, borderRadius: 16 }}
          >
            {/* width/height : réservent la place avant le chargement. */}
            <PhotoAnnonce
              url={photo}
              tailles={grille ? "(min-width: 1024px) 360px, 50vw" : "220px"}
              alt={listing.title}
              width={LARGEUR_REPLI}
              height={HAUTEUR_REPLI}
              className="w-full h-full object-cover"
              loading="lazy"
              decoding="async"
            />
            {!large && (
              <span
                className="absolute top-2 right-2 rounded-[10px] text-white font-bold"
                style={{ padding: "5px 9px", background: "rgba(15,32,64,0.72)", fontSize: 11 }}
              >
                {prix}
                {!listing.est_vente && <span className="font-medium"> /mois</span>}
              </span>
            )}
            {/* Prix en haut à droite ; en bas, badges à gauche et compatibilité à
                droite : rien ne se chevauche, même sur une carte de 160 px. */}
            <div className="absolute bottom-2 left-2 right-2 flex items-end justify-between gap-1.5">
              <div className="flex flex-col gap-1.5 items-start min-w-0">
                {listing.est_vente && (
                  <span
                    className="rounded-[10px] text-white font-bold"
                    style={{ padding: "4px 8px", background: "#1D4ED8", fontSize: 11 }}
                  >
                    {labelTransaction(true)}
                  </span>
                )}
                {listing.is_premium && <BadgeEnAvant />}
                {listing.is_certified && <BadgeCertifiePhoto />}
              </div>
              <PastilleCompatibilite score={listing.score_compatibilite} court />
            </div>
          </div>
          <div style={{ padding: large ? "14px 8px 8px" : "11px 4px 4px", paddingRight: onToggleFavori ? 40 : 4 }}>
            <h3 className="m-0 font-bold truncate" style={{ fontSize: large ? 16 : 14 }}>
              {listing.title}
            </h3>
            <p className="m-0 mt-0.5 truncate" style={{ fontSize: large ? 13 : 12, color: TEXTE_SECONDAIRE }}>
              {resume(listing, large)}
            </p>
            {large && (
              <p className="m-0 mt-2" style={{ fontSize: 13, color: TEXTE_SECONDAIRE }}>
                <span className="font-extrabold" style={{ fontSize: 18, color: "#C2410C" }}>
                  {prix}
                </span>
                {!listing.est_vente && " /mois"}
                {listing.charges > 0 && ` + ${formatMontantCourt(listing.charges, listing.devise)} charges`}
              </p>
            )}
          </div>
        </Link>
        {onToggleFavori && (
          <BoutonFavori listing={listing} onToggleFavori={onToggleFavori} className="right-1.5 bottom-1.5" />
        )}
      </div>
    );
  }

  return (
    <div
      className={`relative bg-white ${entree.className}`}
      style={{ borderRadius: 20, padding: 9, boxShadow: "var(--ombre-douce)", ...entree.style }}
    >
      <Link
        to={destination}
        viewTransition={transitionPage()}
        className="appui carte-photo flex gap-3.5 no-underline"
        style={{ color: "#1E293B" }}
      >
        <div className="relative shrink-0 overflow-hidden" style={{ width: 108, minHeight: 120, borderRadius: 15 }}>
          <PhotoAnnonce
            url={photo}
            tailles="108px"
            alt={listing.title}
            width={LARGEUR_REPLI}
            height={HAUTEUR_REPLI}
            className="absolute inset-0 w-full h-full object-cover"
            loading="lazy"
            decoding="async"
          />
          <div className="absolute left-1.5 bottom-1.5 right-1.5 flex flex-col gap-1 items-start">
            {listing.is_premium && <BadgeEnAvant />}
            {listing.is_certified && <BadgeCertifiePhoto />}
          </div>
        </div>

        <div className="grow min-w-0 flex flex-col gap-1.5 py-0.5" style={{ paddingRight: onToggleFavori ? 38 : 0 }}>
          <div>
            <h3 className="m-0 font-bold" style={{ fontSize: 15, lineHeight: 1.3 }}>
              {listing.title}
            </h3>
            <p className="m-0 mt-0.5" style={{ fontSize: 12, color: TEXTE_SECONDAIRE }}>
              {resume(listing, true)}
            </p>
            {listing.equipements.generateur && (
              <p className="m-0 mt-1 flex items-center gap-1" style={{ fontSize: 12, color: TEXTE_SECONDAIRE }}>
                <Zap size={12} style={{ color: "#B45309" }} aria-hidden="true" />
                Groupe électrogène
              </p>
            )}
          </div>

          <p className="m-0 flex items-baseline flex-wrap gap-x-1" style={{ fontSize: 12, color: TEXTE_SECONDAIRE }}>
            <span className="font-extrabold whitespace-nowrap" style={{ fontSize: 16, color: "#C2410C" }}>
              {prix}
            </span>
            {listing.est_vente ? (
              <span className="font-bold" style={{ color: "#1D4ED8" }}>
                {labelTransaction(true)}
              </span>
            ) : (
              <span>
                /mois
                {listing.charges > 0 && ` + ${formatMontantCourt(listing.charges, listing.devise)} charges`}
              </span>
            )}
          </p>

          <div className="flex flex-wrap items-center gap-1.5">
            <PastilleCompatibilite score={listing.score_compatibilite} surClair />
            <StatutPastille statut={listing.status} />
            {listing.landlord?.proprietaire_verifie && <BadgeProprietaireVerifie utilisateur={listing.landlord} />}
          </div>
        </div>
      </Link>

      {onToggleFavori && <BoutonFavori listing={listing} onToggleFavori={onToggleFavori} className="top-1 right-1" />}
    </div>
  );
}

export function StatutPastille({ statut }: { statut: Listing["status"] }) {
  const config = {
    active: { label: "Disponible", bg: "#DCFCE7", couleur: "#15803D" },
    matched: { label: "Loué", bg: "#FEF3C7", couleur: "#92400E" },
    closed: { label: "Retiré", bg: "#F1F5F9", couleur: "#475569" },
  }[statut] ?? { label: statut, bg: "#F1F5F9", couleur: "#475569" };

  return (
    <span
      className="text-xs px-2.5 py-1 rounded-full font-semibold flex-shrink-0"
      style={{ background: config.bg, color: config.couleur }}
    >
      {config.label}
    </span>
  );
}
