/**
 * TenantDashboard.tsx — Accueil du locataire (maquette Accueil, lot 3.15a).
 *
 * Refonte « photos en grand » (maquette validée le 23/12/2026) : en-tête bleu
 * nuit arrondi (avatar qui ouvre Paramètres, « Bonjour, <prénom> ! », cloche),
 * « Où voulez-vous habiter ? » et la barre de recherche ; puis les types de
 * bien, le score de dossier, l'alerte du numéro à vérifier, et « Pour vous »
 * en grille de deux colonnes.
 */
import { ArrowRight, BedDouble, Building2, ChevronRight, DoorOpen, Home, Search, ShieldAlert } from "lucide-react";
import { Link } from "react-router";

import { favorisAPI, listingsAPI, passportAPI, type Listing } from "../../api";
import { BadgeVerification } from "../../components/BadgeVerification";
import { BoutonCompte, BoutonNotifications, EnTetePage } from "../../components/EnTetePage";
import { Erreur, ListeVide } from "../../components/Etats";
import { ListingCard } from "../../components/ListingCard";
import { useAuth } from "../../context/AuthContext";
import { useApi } from "../../hooks/useApi";
import { transitionPage } from "../../lib/transitions";

const TEXTE_SECONDAIRE = "#475569";

/** Raccourcis « Type de bien » : ouvrent la recherche déjà filtrée (?type=). */
const TYPES_RAPIDES = [
  { valeur: "appartement", label: "Appartement", icone: Building2 },
  { valeur: "maison", label: "Maison", icone: Home },
  { valeur: "studio", label: "Studio", icone: BedDouble },
  { valeur: "chambre", label: "Chambre", icone: DoorOpen },
] as const;

/** Anneau de progression du score de dossier (maquette : 76 px, orange). */
function AnneauScore({ score }: { score: number }) {
  const valeur = Math.max(0, Math.min(100, Math.round(score)));
  return (
    <div
      role="img"
      aria-label={`Score de dossier : ${valeur} sur 100`}
      className="w-[76px] h-[76px] rounded-full flex items-center justify-center shrink-0"
      style={{ background: `conic-gradient(#F97316 0 ${valeur}%, #E2E8F0 ${valeur}% 100%)` }}
    >
      <div
        className="w-[60px] h-[60px] rounded-full bg-white flex items-center justify-center font-extrabold"
        style={{ fontSize: 19, color: "#1E3A5F" }}
        aria-hidden="true"
      >
        {valeur}%
      </div>
    </div>
  );
}

export function TenantDashboard() {
  const { user } = useAuth();

  const passeport = useApi(() => passportAPI.recuperer(), []);
  const recommandations = useApi(() => listingsAPI.recommandations(6), []);

  async function basculerFavori(listing: Listing) {
    // Optimiste : le cœur réagit immédiatement, on corrige si l'API refuse.
    recommandations.muter((precedent) => ({
      ...precedent,
      listings: precedent.listings.map((l) => (l.id === listing.id ? { ...l, is_favorite: !l.is_favorite } : l)),
    }));
    try {
      await (listing.is_favorite ? favorisAPI.retirer(listing.id) : favorisAPI.ajouter(listing.id));
    } catch {
      recommandations.muter((precedent) => ({
        ...precedent,
        listings: precedent.listings.map((l) => (l.id === listing.id ? { ...l, is_favorite: listing.is_favorite } : l)),
      }));
    }
  }

  const niveau = user?.trust_level ?? 0;
  const score = passeport.data?.score ?? 0;
  const etapes = passeport.data?.etapes ?? [];
  const prochaineEtape = etapes.find((e) => !e.fait);
  const prenom = user?.full_name?.trim().split(/\s+/)[0] ?? "";

  return (
    <div className="pb-6">
      <EnTetePage
        arrondi
        gauche={<BoutonCompte nom={user?.full_name} url={user?.avatar_url} />}
        titre={
          <p className="m-0 truncate" style={{ fontSize: 14, color: "rgba(255,255,255,0.85)" }}>
            Bonjour, {prenom} !
          </p>
        }
        droite={<BoutonNotifications />}
      >
        <h1
          className="m-0 font-extrabold text-[28px] lg:text-[38px]"
          style={{ lineHeight: 1.18, letterSpacing: "-0.4px" }}
        >
          Où voulez-vous <br className="lg:hidden" />
          habiter ?
        </h1>
        <Link
          to="/tenant/listings"
          viewTransition={transitionPage()}
          className="appui h-[52px] lg:h-[60px] lg:max-w-2xl flex items-center justify-between bg-white no-underline"
          style={{ borderRadius: 16, padding: "0 7px 0 18px" }}
        >
          <span style={{ fontSize: 14, color: "#64748B" }}>Cherchez un quartier : Kipé, Nongo…</span>
          <span
            className="w-[38px] h-[38px] rounded-xl flex items-center justify-center"
            style={{ background: "var(--orange-pale)" }}
          >
            <Search size={18} strokeWidth={2.4} color="#EA580C" aria-hidden="true" />
          </span>
        </Link>
      </EnTetePage>

      {/* Ordinateur : annonces à gauche, dossier du locataire à droite */}
      <div className="pc-page px-5 pt-5 lg:pt-8 flex flex-col gap-4 lg:grid lg:grid-cols-[minmax(0,1fr)_340px] lg:gap-x-8 lg:gap-y-6">
        {/* Type de bien : raccourcis vers la recherche filtrée */}
        <section aria-labelledby="types-bien" className="motion-safe:animate-monte" style={{ animationDelay: "60ms" }}>
          <h2 id="types-bien" className="m-0 mb-3 font-extrabold" style={{ fontSize: 17, color: "#1E293B" }}>
            Type de bien
          </h2>
          <div
            className="flex gap-2.5 -mr-5 pr-5 pb-1 overflow-x-auto lg:mr-0 lg:pr-0 lg:overflow-visible [&::-webkit-scrollbar]:hidden"
            style={{ scrollbarWidth: "none" }}
          >
            {TYPES_RAPIDES.map((t) => (
              <Link
                key={t.valeur}
                to={`/tenant/listings?type=${t.valeur}`}
                viewTransition={transitionPage()}
                className="appui shrink-0 h-[46px] inline-flex items-center gap-2 bg-white font-bold no-underline"
                style={{
                  padding: "0 14px 0 6px",
                  borderRadius: 14,
                  boxShadow: "var(--ombre-douce)",
                  fontSize: 13,
                  color: "#0F2040",
                }}
              >
                <span
                  className="w-[34px] h-[34px] rounded-[10px] flex items-center justify-center"
                  style={{ background: "var(--orange-pale)" }}
                >
                  <t.icone size={18} color="#EA580C" aria-hidden="true" />
                </span>
                {t.label}
              </Link>
            ))}
          </div>
        </section>

        <div className="flex flex-col gap-4">
          {/* Score de dossier et prochaine étape */}
          <Link
            to="/tenant/profile"
            className="appui flex items-center gap-4 bg-white no-underline motion-safe:animate-monte"
            style={{
              padding: 16,
              borderRadius: 22,
              boxShadow: "var(--ombre-douce)",
              color: "#1E293B",
              animationDelay: "110ms",
            }}
          >
            <AnneauScore score={score} />
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <p className="m-0 font-extrabold" style={{ fontSize: 15, color: "#1E3A5F" }}>
                  Score de dossier
                </p>
                <BadgeVerification level={niveau} size="sm" />
              </div>
              {prochaineEtape ? (
                <>
                  <p className="m-0 mt-1" style={{ fontSize: 13, lineHeight: 1.4, color: TEXTE_SECONDAIRE }}>
                    Prochaine étape : {prochaineEtape.titre}
                  </p>
                  <p className="m-0 mt-1.5 font-bold" style={{ fontSize: 13, color: "#C2410C" }}>
                    Compléter mon dossier →
                  </p>
                </>
              ) : (
                <p className="m-0 mt-1" style={{ fontSize: 13, lineHeight: 1.4, color: TEXTE_SECONDAIRE }}>
                  Dossier complet. Vous êtes prioritaire auprès des propriétaires.
                </p>
              )}
            </div>
          </Link>

          {/* Alerte si le téléphone n'est pas vérifié */}
          {niveau === 0 && (
            <Link
              to="/tenant/profile"
              className="appui flex items-center gap-3 no-underline"
              style={{ padding: 16, borderRadius: 18, background: "#FFF7ED", border: "1.5px solid #FED7AA" }}
            >
              <span
                className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
                style={{ background: "#FFEDD5" }}
              >
                <ShieldAlert size={20} style={{ color: "#C2410C" }} aria-hidden="true" />
              </span>
              <span className="grow min-w-0">
                <span className="block font-bold" style={{ fontSize: 14, color: "#9A3412" }}>
                  Vérifiez votre numéro de téléphone
                </span>
                <span className="block" style={{ fontSize: 12, color: "#C2410C" }}>
                  Indispensable pour candidater aux annonces.
                </span>
              </span>
              <ChevronRight size={18} style={{ color: "#C2410C", flexShrink: 0 }} aria-hidden="true" />
            </Link>
          )}
        </div>

        {/* Recommandations : deux colonnes, trois sur ordinateur */}
        <section aria-labelledby="pour-vous" className="flex flex-col gap-3 lg:col-span-2">
          <div className="flex items-center justify-between mt-1">
            <h2 id="pour-vous" className="m-0 font-extrabold" style={{ fontSize: 17, color: "#1E293B" }}>
              Pour vous
            </h2>
            <Link
              to="/tenant/listings"
              viewTransition={transitionPage()}
              className="min-h-11 inline-flex items-center gap-1 font-semibold no-underline"
              style={{ fontSize: 13, color: "#475569" }}
            >
              Tout voir
              <ArrowRight size={14} strokeWidth={2.4} aria-hidden="true" />
            </Link>
          </div>

          {recommandations.chargement ? (
            <div className="grid grid-cols-2 gap-3.5 lg:grid-cols-3 lg:gap-5" aria-hidden="true">
              {[0, 1].map((i) => (
                <div key={i} className="h-[240px] rounded-[22px] bg-white animate-pulse" />
              ))}
            </div>
          ) : recommandations.erreur ? (
            <Erreur message={recommandations.erreur} onReessayer={recommandations.recharger} />
          ) : !recommandations.data?.listings.length ? (
            <ListeVide
              titre="Aucune annonce compatible pour l'instant"
              description={
                recommandations.data?.passeport_complet
                  ? "De nouvelles annonces arrivent chaque semaine à Conakry. Revenez bientôt."
                  : "Précisez vos critères de recherche pour obtenir des propositions ciblées."
              }
              action={
                recommandations.data?.passeport_complet
                  ? { label: "Parcourir les annonces", to: "/tenant/listings" }
                  : { label: "Définir mes critères", to: "/tenant/profile" }
              }
            />
          ) : (
            <div className="grid grid-cols-2 gap-3.5 lg:grid-cols-3 lg:gap-5">
              {recommandations.data.listings.map((listing, i) => (
                <ListingCard
                  key={listing.id}
                  listing={listing}
                  onToggleFavori={basculerFavori}
                  compacte
                  grille
                  delaiEntree={160 + Math.min(i, 5) * 60}
                />
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
