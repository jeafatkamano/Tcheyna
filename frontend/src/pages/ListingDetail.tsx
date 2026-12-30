/**
 * ListingDetail.tsx — Fiche annonce (maquette Annonce, lot 3.15a).
 *
 * Consultable sans compte (acquisition), mais candidater exige un numéro
 * vérifié — et une identité vérifiée si l'annonce est certifiée.
 *
 * La photo passe sous la barre d'état, avec retour, partage et favori en
 * boutons ronds blancs ; une fiche arrondie remonte dessus ; la barre du bas
 * porte le prix et l'action (candidater, contacter le vendeur, ou la raison
 * pour laquelle ce n'est pas possible).
 */
import {
  ArrowLeft,
  ArrowRight,
  BedDouble,
  Building2,
  Calendar,
  Car,
  CheckCircle,
  ChevronRight,
  Droplet,
  Eye,
  Heart,
  MapPin,
  Maximize2,
  Share2,
  ShieldCheck,
  Snowflake,
  Sofa,
  Star,
  Users,
  Wallet,
  Wifi,
  Zap,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { favorisAPI, listingsAPI, matchesAPI, urlFichier } from "../api";
import { Avatar } from "../components/Avatar";
import { BarreSite, PiedPC } from "../components/BarrePC";
import { BadgeCertifie, BadgeProprietaireVerifie, BadgeVerification } from "../components/BadgeVerification";
import { Chargement, Erreur, MessageErreur } from "../components/Etats";
import { PastilleCompatibilite } from "../components/Pastille";
import { PhotoAnnonce } from "../components/PhotoAnnonce";
import { useAuth } from "../context/AuthContext";
import { useAction, useApi } from "../hooks/useApi";
import { useGrandEcran } from "../hooks/useGrandEcran";
import { formatDate, formatMontant, formatMontantCourt, labelTransaction } from "../lib/format";
import { HAUTEUR_REPLI, LARGEUR_REPLI } from "../lib/imageRepli";
import { vibrerLegerement } from "../lib/vibration";

/** Photo du carrousel : pleine largeur de l'écran. */
const TAILLES_CARROUSEL = "100vw";
const TEXTE_SECONDAIRE = "#475569";

const EQUIPEMENTS = [
  { cle: "generateur", label: "Groupe électrogène", icone: Zap },
  { cle: "eau", label: "Eau courante", icone: Droplet },
  { cle: "wifi", label: "WiFi", icone: Wifi },
  { cle: "securite", label: "Gardien / clôture", icone: ShieldCheck },
  { cle: "parking", label: "Parking", icone: Car },
  { cle: "climatisation", label: "Climatisation", icone: Snowflake },
] as const;

const LIBELLES_CANDIDATURE = {
  pending: "Candidature envoyée — en attente de réponse",
  accepted: "Candidature acceptée !",
  rejected: "Candidature non retenue",
  completed: "Location conclue",
  cancelled: "Candidature retirée",
} as const;

/** Bouton rond blanc posé sur la photo (maquette : 44 px, blanc à 95 %). */
function BoutonPhoto({
  libelle,
  onClick,
  children,
  ressort = false,
}: {
  libelle: string;
  onClick: () => void;
  children: ReactNode;
  /** Petite confirmation qui rebondit (favori). */
  ressort?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={libelle}
      className={`${ressort ? "ressort" : "appui"} w-11 h-11 rounded-full flex items-center justify-center shadow-sm`}
      style={{ background: "rgba(255,255,255,0.95)", color: "#0F2040" }}
    >
      {children}
    </button>
  );
}

/** Titre de section de la fiche, en orange foncé (maquette). */
function TitreSection({ children }: { children: ReactNode }) {
  return (
    <h2 className="m-0 mb-3 font-extrabold" style={{ fontSize: 17, color: "#C2410C" }}>
      {children}
    </h2>
  );
}

/** Carte blanche d'une section de la fiche. */
function Section({ titre, children, droite }: { titre: string; children: ReactNode; droite?: ReactNode }) {
  return (
    <section className="bg-white" style={{ padding: 18, borderRadius: 20, boxShadow: "var(--ombre-douce)" }}>
      <div className="flex items-center justify-between gap-3 mb-3">
        <h2 className="m-0 font-extrabold" style={{ fontSize: 17, color: "#C2410C" }}>
          {titre}
        </h2>
        {droite}
      </div>
      {children}
    </section>
  );
}

function etage(valeur: number | null | undefined) {
  if (valeur == null) return "—";
  return valeur === 0 ? "RDC" : `${valeur}e`;
}

export function ListingDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();

  const pc = useGrandEcran();
  const [indexPhoto, setIndexPhoto] = useState(0);
  const [formulaireOuvert, setFormulaireOuvert] = useState(false);
  const [messageCandidature, setMessageCandidature] = useState("");
  const [partage, setPartage] = useState<string | null>(null);

  const annonce = useApi(() => listingsAPI.detail(id!), [id], { actif: Boolean(id) });
  const candidature = useAction(matchesAPI.candidater);

  const listing = annonce.data;

  async function basculerFavori() {
    if (!listing) return;
    if (!user) return navigate("/login", { state: { from: `/listing/${listing.id}` } });

    annonce.muter((p) => ({ ...p, is_favorite: !p.is_favorite }));
    try {
      await (listing.is_favorite ? favorisAPI.retirer(listing.id) : favorisAPI.ajouter(listing.id));
    } catch {
      annonce.muter((p) => ({ ...p, is_favorite: listing.is_favorite }));
    }
  }

  async function partager() {
    const url = window.location.href;
    // `navigator.share` n'existe pas partout : on retombe sur le presse-papiers.
    if (navigator.share) {
      try {
        await navigator.share({ title: listing?.title, url });
        return;
      } catch {
        /* partage annulé par l'utilisateur */
      }
    }
    try {
      await navigator.clipboard.writeText(url);
      setPartage("Lien copié");
      setTimeout(() => setPartage(null), 2500);
    } catch {
      setPartage("Copie impossible sur ce navigateur");
      setTimeout(() => setPartage(null), 2500);
    }
  }

  async function envoyerCandidature() {
    if (!listing) return;
    const reponse = await candidature.executer(listing.id, messageCandidature.trim() || undefined);
    if (reponse) {
      void vibrerLegerement();
      setFormulaireOuvert(false);
      await annonce.recharger();
    }
  }

  if (pc && (annonce.chargement || annonce.erreur || !listing)) {
    return (
      <EcranAnnoncePC>
        {annonce.chargement ? (
          <Chargement texte="Chargement de l'annonce…" />
        ) : (
          <Erreur message={annonce.erreur ?? "Annonce introuvable"} onReessayer={annonce.recharger} />
        )}
      </EcranAnnoncePC>
    );
  }

  if (annonce.chargement) {
    return (
      <div className="sous-barre-etat min-h-screen flex items-center justify-center" style={{ background: "#F0F4FA" }}>
        <Chargement texte="Chargement de l'annonce…" />
      </div>
    );
  }

  if (annonce.erreur || !listing) {
    return (
      <div className="sous-barre-etat min-h-screen flex flex-col" style={{ background: "#F0F4FA" }}>
        <div className="px-4 pt-6">
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="w-11 h-11 -ml-2.5 flex items-center justify-center"
            style={{ color: "#1E3A5F" }}
            aria-label="Retour"
          >
            <ArrowLeft size={20} />
          </button>
        </div>
        <Erreur message={annonce.erreur ?? "Annonce introuvable"} onReessayer={annonce.recharger} />
      </div>
    );
  }

  // `undefined` : annonce sans photo, l'image de repli locale s'affiche.
  const photos: (string | undefined)[] = listing.images.length ? listing.images : [undefined];
  const equipementsActifs = EQUIPEMENTS.filter((e) => listing.equipements[e.cle]);
  const dejaCandidat = Boolean(listing.ma_candidature);
  const estLocataire = user?.role === "tenant";
  const niveau = user?.trust_level ?? 0;

  // Le niveau requis dépend de la certification de l'annonce.
  const niveauRequis = listing.is_certified ? 2 : 1;
  const niveauSuffisant = niveau >= niveauRequis;
  const libelleAction = listing.est_vente ? "Contacter le vendeur" : "Envoyer ma candidature";
  const lieu = listing.adresse ?? [listing.quartier, listing.ville].filter(Boolean).join(", ");

  // Vignettes du côté droit de la photo (maquette) : trois au plus, puis « +n ».
  const vignettes = photos.length > 1 ? photos.slice(0, 3) : [];
  const enPlus = photos.length > 1 ? photos.length - vignettes.length : 0;

  const messagePartage = partage && (
    <div
      role="status"
      className="px-4 py-2.5 rounded-xl text-sm font-semibold text-center"
      style={{ background: "#ECFDF5", color: "#065F46" }}
    >
      {partage}
    </div>
  );

  const chiffres = (
    <p className="m-0 flex items-center gap-3" style={{ fontSize: 12, color: TEXTE_SECONDAIRE }}>
      <span className="flex items-center gap-1">
        <Eye size={12} aria-hidden="true" />
        {listing.views_count} vue{listing.views_count > 1 ? "s" : ""}
      </span>
      <span className="flex items-center gap-1">
        <Users size={12} aria-hidden="true" />
        {listing.nb_candidatures} candidature{listing.nb_candidatures > 1 ? "s" : ""}
      </span>
      {listing.adresse_masquee && <span>· adresse après acceptation</span>}
    </p>
  );

  // En bref
  const enBref = (
    <div className="motion-safe:animate-monte" style={{ animationDelay: "300ms" }}>
      <TitreSection>En bref</TitreSection>
      <dl className="m-0 grid grid-cols-2 lg:grid-cols-4 gap-x-3 gap-y-3.5">
        {[
          { label: "Surface", valeur: listing.superficie ? `${listing.superficie} m²` : "—", icone: Maximize2 },
          { label: "Pièces", valeur: listing.nb_pieces != null ? String(listing.nb_pieces) : "—", icone: BedDouble },
          { label: "Étage", valeur: etage(listing.etage), icone: Building2 },
          { label: "Meublé", valeur: listing.meuble ? "Oui" : "Non", icone: Sofa },
        ].map((c) => (
          <div key={c.label} className="flex items-center gap-2.5 flex-row-reverse justify-end">
            <div className="min-w-0 flex flex-col-reverse">
              <dt style={{ fontSize: 11, color: TEXTE_SECONDAIRE }}>{c.label}</dt>
              <dd className="m-0 font-extrabold" style={{ fontSize: 15, color: "#1E293B" }}>
                {c.valeur}
              </dd>
            </div>
            <span
              className="w-9 h-9 shrink-0 rounded-xl flex items-center justify-center"
              style={{ background: "var(--orange-pale)" }}
              aria-hidden="true"
            >
              <c.icone size={17} color="#EA580C" />
            </span>
          </div>
        ))}
      </dl>
    </div>
  );

  // Description
  const description = (
    <div>
      <TitreSection>Description</TitreSection>
      <p className="m-0 leading-relaxed whitespace-pre-line" style={{ fontSize: 14, color: "#334155" }}>
        {listing.description}
      </p>
    </div>
  );

  // Équipements : ronds bleu nuit, comme la maquette
  const equipements = equipementsActifs.length > 0 && (
    <div>
      <TitreSection>Équipements</TitreSection>
      <ul className="m-0 p-0 list-none grid grid-cols-3 lg:grid-cols-6 gap-y-4">
        {equipementsActifs.map((eq, i) => (
          <li
            key={eq.cle}
            className="flex flex-col items-center gap-2 text-center motion-safe:animate-pop"
            style={{ animationDelay: `${80 + i * 50}ms` }}
          >
            <span
              className="w-14 h-14 rounded-full flex items-center justify-center"
              style={{ background: "#0F2040", boxShadow: "0 8px 16px rgba(15,32,64,0.22)" }}
              aria-hidden="true"
            >
              <eq.icone size={22} color="#ffffff" />
            </span>
            <span style={{ fontSize: 12, color: "#334155" }}>{eq.label}</span>
          </li>
        ))}
      </ul>
    </div>
  );

  // Compatibilité détaillée
  const compatibilite = listing.details_compatibilite && (
    <Section
      titre="Votre compatibilité"
      droite={
        listing.score_compatibilite != null ? (
          <span className="font-extrabold" style={{ fontSize: 14, color: "#047857" }}>
            {listing.score_compatibilite} %
          </span>
        ) : undefined
      }
    >
      <div className="flex flex-col gap-2.5">
        {listing.details_compatibilite.map((detail) => (
          <div key={detail.critere}>
            <div className="flex items-center justify-between text-sm mb-1">
              <span style={{ color: "#334155" }}>{detail.critere}</span>
              <span className="text-xs" style={{ color: "#64748B" }}>
                {detail.libelle}
              </span>
            </div>
            <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "#F1F5F9" }}>
              <div
                className="h-full rounded-full"
                style={{
                  width: `${(detail.points / detail.max) * 100}%`,
                  background: detail.points === detail.max ? "#10B981" : detail.points > 0 ? "#EA580C" : "#E2E8F0",
                }}
              />
            </div>
          </div>
        ))}
      </div>
    </Section>
  );

  // Disponibilité
  const disponibilite = listing.disponible_a_partir && (
    <div
      className="flex items-center gap-3"
      style={{ padding: 16, borderRadius: 20, background: "#ECFDF5", border: "1.5px solid #A7F3D0" }}
    >
      <Calendar size={20} style={{ color: "#047857", flexShrink: 0 }} aria-hidden="true" />
      <p className="m-0 text-sm font-semibold" style={{ color: "#065F46" }}>
        Disponible à partir du {formatDate(listing.disponible_a_partir)}
      </p>
    </div>
  );

  // Localisation
  const localisation = (
    <div>
      <TitreSection>Localisation</TitreSection>
      <div
        className="bg-white flex items-start gap-3"
        style={{ padding: 16, borderRadius: 18, boxShadow: "var(--ombre-douce)" }}
      >
        <span
          className="w-10 h-10 shrink-0 rounded-xl flex items-center justify-center"
          style={{ background: "#0F2040" }}
          aria-hidden="true"
        >
          <MapPin size={19} color="#ffffff" />
        </span>
        <div className="min-w-0">
          <p className="m-0 font-bold" style={{ fontSize: 14, color: "#1E293B" }}>
            {lieu}
          </p>
          {listing.adresse_masquee && (
            <p className="m-0 mt-1" style={{ fontSize: 12, lineHeight: 1.5, color: TEXTE_SECONDAIRE }}>
              Zone approximative. L'adresse exacte vous est donnée quand le propriétaire accepte votre candidature.
            </p>
          )}
        </div>
      </div>
    </div>
  );

  // Propriétaire
  const proprietaire = listing.landlord && (
    <Section titre="Propriétaire">
      <Link to={`/profil/${listing.landlord.id}`} className="appui flex items-center gap-4 no-underline">
        <Avatar nom={listing.landlord.full_name} url={listing.landlord.avatar_url} taille={52} forme="rond" />
        <div className="flex-1 min-w-0">
          <p className="m-0 font-bold" style={{ color: "#1E293B" }}>
            {listing.landlord.full_name}
          </p>
          <div className="mt-1 flex flex-wrap gap-1.5">
            <BadgeVerification level={listing.landlord.trust_level} size="sm" />
            <BadgeProprietaireVerifie utilisateur={listing.landlord} />
          </div>
          {listing.landlord.note_moyenne != null && (
            <div className="flex items-center gap-1 mt-1.5">
              <Star size={13} style={{ color: "#B45309" }} aria-hidden="true" />
              <span className="text-sm font-semibold" style={{ color: "#1E293B" }}>
                {listing.landlord.note_moyenne}
              </span>
              <span className="text-xs" style={{ color: "#64748B" }}>
                ({listing.landlord.nb_avis} avis)
              </span>
            </div>
          )}
        </div>
        <ChevronRight size={18} style={{ color: "#94A3B8", flexShrink: 0 }} aria-hidden="true" />
      </Link>
    </Section>
  );

  // Prix de vente : il n'y a ni loyer, ni caution, ni coût d'entrée.
  const prixVente = listing.est_vente && (
    <div style={{ padding: 16, borderRadius: 20, background: "#EFF6FF", border: "1.5px solid #BFDBFE" }}>
      <p className="m-0 text-sm font-semibold mb-2" style={{ color: "#1E3070" }}>
        Bien à vendre
      </p>
      <div className="flex justify-between">
        <span className="text-sm" style={{ color: "#1D4ED8" }}>
          Prix demandé
        </span>
        <span className="text-sm font-bold" style={{ color: "#1E3070" }}>
          {formatMontant(listing.prix, listing.devise)}
        </span>
      </div>
      <p className="m-0 text-xs mt-2.5 leading-relaxed" style={{ color: "#1D4ED8" }}>
        La cession se conclut devant notaire, hors plateforme. Tcheyna vous met en relation avec le vendeur et conserve
        la trace de vos échanges.
      </p>
    </div>
  );

  // Coût d'entrée
  const coutEntree = !listing.est_vente && (
    <div>
      <TitreSection>Coût d'entrée estimé</TitreSection>
      <div className="bg-white" style={{ padding: 16, borderRadius: 18, boxShadow: "var(--ombre-douce)" }}>
        <div className="flex items-center gap-3.5">
          <span
            className="w-11 h-11 shrink-0 rounded-xl flex items-center justify-center"
            style={{ background: "var(--orange-pale)" }}
            aria-hidden="true"
          >
            <Wallet size={20} color="#EA580C" />
          </span>
          <div>
            <p className="m-0 font-extrabold" style={{ fontSize: 19, color: "#1E293B" }}>
              {formatMontant(listing.cout_entree, listing.devise)}
            </p>
            <p className="m-0" style={{ fontSize: 12, color: TEXTE_SECONDAIRE }}>
              Total à prévoir à l'entrée
            </p>
          </div>
        </div>
        <div className="flex flex-col gap-1.5 mt-3.5 pt-3.5" style={{ borderTop: "1px dashed #E2E8F0" }}>
          <Ligne label="Premier loyer" valeur={formatMontant(listing.prix, listing.devise)} />
          {listing.charges > 0 && <Ligne label="Charges" valeur={formatMontant(listing.charges, listing.devise)} />}
          {listing.caution != null && (
            <Ligne label="Dépôt de garantie" valeur={formatMontant(listing.caution, listing.devise)} />
          )}
        </div>
        <p className="m-0 text-xs mt-3 leading-relaxed" style={{ color: TEXTE_SECONDAIRE }}>
          À régler directement au propriétaire : Tcheyna n'encaisse ni la caution ni le loyer.
        </p>
      </div>
    </div>
  );

  const formulaire = (
    <div className="flex flex-col gap-3">
      <textarea
        value={messageCandidature}
        onChange={(e) => setMessageCandidature(e.target.value)}
        rows={3}
        maxLength={1000}
        placeholder={
          listing.est_vente
            ? "Présentez-vous et dites ce qui vous intéresse : financement, délai d'acquisition, visite souhaitée…"
            : "Présentez-vous en quelques lignes : situation, date d'emménagement souhaitée…"
        }
        aria-label={listing.est_vente ? "Message au vendeur" : "Message de candidature"}
        className="w-full px-4 py-3 rounded-2xl outline-none resize-none"
        style={{ background: "#F8FAFC", border: "1.5px solid #CBD5E1", fontSize: 14 }}
      />
      <MessageErreur message={candidature.erreur} />
      <div className="flex gap-3">
        <button
          type="button"
          onClick={() => setFormulaireOuvert(false)}
          className="appui flex-1 h-[54px] rounded-2xl font-bold"
          style={{ background: "#F0F4FA", color: TEXTE_SECONDAIRE }}
        >
          Annuler
        </button>
        <button
          type="button"
          onClick={envoyerCandidature}
          disabled={candidature.enCours}
          className="bouton-action appui flex-[2] h-[54px] rounded-2xl font-bold"
          style={{ fontSize: 15 }}
        >
          {candidature.enCours ? "Envoi…" : libelleAction}
        </button>
      </div>
    </div>
  );

  const action = (
    <Action
      listing={listing}
      connecte={Boolean(user)}
      estLocataire={estLocataire}
      niveauSuffisant={niveauSuffisant}
      niveauRequis={niveauRequis}
      dejaCandidat={dejaCandidat}
      libelle={libelleAction}
      onOuvrir={() => setFormulaireOuvert(true)}
    />
  );

  if (pc) {
    return (
      <EcranAnnoncePC>
        <div className="flex items-start justify-between gap-6">
          <div className="min-w-0">
            <h1
              className="m-0 font-extrabold"
              style={{ fontSize: 34, lineHeight: 1.15, letterSpacing: "-0.6px", color: "#0F2040" }}
            >
              {listing.title}
            </h1>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
              <p className="m-0 flex items-center gap-1.5" style={{ fontSize: 15, color: "#475569" }}>
                <MapPin size={17} className="shrink-0" aria-hidden="true" />
                {lieu}
              </p>
              {listing.is_certified && <BadgeCertifie size="sm" />}
              <PastilleCompatibilite score={listing.score_compatibilite} surClair />
              {listing.est_vente && (
                <span
                  className="rounded-full font-bold text-white"
                  style={{ padding: "5px 10px", background: "#1D4ED8", fontSize: 12 }}
                >
                  {labelTransaction(true)}
                </span>
              )}
            </div>
          </div>
          <div className="shrink-0 flex gap-2.5">
            <button type="button" onClick={partager} className={BOUTON_CLAIR} style={STYLE_BOUTON_CLAIR}>
              <Share2 size={18} aria-hidden="true" />
              Partager
            </button>
            <button
              type="button"
              onClick={basculerFavori}
              aria-pressed={Boolean(listing.is_favorite)}
              className={BOUTON_CLAIR}
              style={STYLE_BOUTON_CLAIR}
            >
              <Heart size={18} fill={listing.is_favorite ? "#EA580C" : "none"} stroke="#EA580C" aria-hidden="true" />
              {listing.is_favorite ? "Dans vos favoris" : "Ajouter aux favoris"}
            </button>
          </div>
        </div>

        <GaleriePC photos={photos} titre={listing.title} index={indexPhoto} onChoisir={setIndexPhoto} />

        <div className="grid grid-cols-[minmax(0,1fr)_380px] gap-10 items-start">
          <div className="flex flex-col gap-8">
            {chiffres}
            {enBref}
            {description}
            {equipements}
            {compatibilite}
            {localisation}
            {proprietaire}
          </div>

          {/* Prix et action : toujours sous les yeux pendant la lecture */}
          <aside className="sticky top-[calc(96px+var(--inset-haut))] flex flex-col gap-4">
            <div
              className="bg-white p-6 flex flex-col gap-4"
              style={{ borderRadius: 24, boxShadow: "0 18px 44px rgba(15,32,64,0.12)" }}
            >
              <p className="m-0" style={{ fontSize: 14, color: TEXTE_SECONDAIRE }}>
                <span
                  className="block font-extrabold"
                  style={{ fontSize: 28, letterSpacing: "-0.5px", color: "#C2410C" }}
                >
                  {formatMontant(listing.prix, listing.devise)}
                </span>
                {listing.est_vente ? "prix de vente" : "par mois"}
                {listing.charges > 0 && ` + ${formatMontant(listing.charges, listing.devise)} de charges`}
              </p>
              {messagePartage}
              {disponibilite}
              {formulaireOuvert ? formulaire : action}
            </div>
            {prixVente}
            {coutEntree}
          </aside>
        </div>
      </EcranAnnoncePC>
    );
  }

  return (
    <div className="min-h-dvh flex flex-col" style={{ background: "#F0F4FA" }}>
      {/* Photo en grand : passe sous la barre d'état, coins du bas arrondis */}
      <div
        className="relative h-[440px] shrink-0 overflow-hidden"
        style={{ borderRadius: "0 0 32px 32px", background: "#0F2040", boxShadow: "0 18px 36px rgba(15,32,64,0.28)" }}
      >
        <div className="absolute inset-0 motion-safe:animate-photo">
          {/* Pas de lazy : première image visible de la page. La clé relance
              le fondu à chaque changement de photo. */}
          <PhotoAnnonce
            key={indexPhoto}
            url={urlFichier(photos[indexPhoto])}
            tailles={TAILLES_CARROUSEL}
            alt={listing.title}
            width={LARGEUR_REPLI}
            height={HAUTEUR_REPLI}
            className="w-full h-full object-cover motion-safe:animate-fondu"
            decoding="async"
          />
        </div>
        <div
          className="absolute inset-0 pointer-events-none"
          style={{
            background:
              "linear-gradient(180deg, rgba(15,32,64,0.5) 0%, rgba(15,32,64,0) 24%, rgba(15,32,64,0) 42%, rgba(15,32,64,0.92) 100%)",
          }}
        />

        <div
          className="absolute left-4 right-4 flex items-center justify-between"
          style={{ top: "calc(12px + var(--inset-haut))" }}
        >
          <BoutonPhoto libelle="Retour" onClick={() => navigate(-1)}>
            <ArrowLeft size={20} aria-hidden="true" />
          </BoutonPhoto>
          <BoutonPhoto
            libelle={listing.is_favorite ? "Retirer des favoris" : "Ajouter aux favoris"}
            onClick={basculerFavori}
            ressort
          >
            <Heart size={20} fill={listing.is_favorite ? "#EA580C" : "none"} stroke="#EA580C" aria-hidden="true" />
          </BoutonPhoto>
        </div>

        {/* Colonne de droite : partage, vignettes, compteur */}
        <div
          className="absolute right-3.5 flex flex-col items-center gap-2.5 motion-safe:animate-monte"
          style={{ top: "calc(74px + var(--inset-haut))", animationDelay: "250ms" }}
        >
          <button
            type="button"
            onClick={partager}
            aria-label="Partager l'annonce"
            className="appui w-12 h-12 rounded-[14px] flex items-center justify-center text-white"
            style={{ background: "rgba(15,32,64,0.55)", border: "1px solid rgba(255,255,255,0.3)" }}
          >
            <Share2 size={19} aria-hidden="true" />
          </button>
          {vignettes.map((url, i) => (
            <button
              key={i}
              type="button"
              onClick={() => setIndexPhoto(i)}
              aria-label={`Voir la photo ${i + 1}`}
              aria-pressed={indexPhoto === i}
              className="appui w-12 h-12 p-0 rounded-[14px] overflow-hidden"
              style={{
                border: `2px solid ${indexPhoto === i ? "#F97316" : "rgba(255,255,255,0.75)"}`,
                boxShadow: "0 6px 14px rgba(0,0,0,0.3)",
                background: "#0F2040",
              }}
            >
              <PhotoAnnonce
                url={urlFichier(url)}
                tailles="48px"
                alt=""
                width={LARGEUR_REPLI}
                height={HAUTEUR_REPLI}
                className="w-full h-full object-cover"
                loading="lazy"
                decoding="async"
              />
            </button>
          ))}
          {enPlus > 0 && (
            <button
              type="button"
              onClick={() => setIndexPhoto((i) => (i === photos.length - 1 ? 0 : i + 1))}
              aria-label={`+${enPlus} : photo suivante`}
              className="appui w-12 h-12 rounded-[14px] flex items-center justify-center text-white font-bold"
              style={{ background: "rgba(15,32,64,0.6)", border: "1px solid rgba(255,255,255,0.3)", fontSize: 13 }}
            >
              +{enPlus}
            </button>
          )}
          {photos.length > 1 && (
            <span
              className="rounded-full text-white font-bold"
              style={{ padding: "4px 9px", background: "rgba(15,32,64,0.7)", fontSize: 11 }}
              aria-live="polite"
            >
              <span className="sr-only">Photo </span>
              {indexPhoto + 1} / {photos.length}
            </span>
          )}
        </div>

        {/* Titre et prix posés sur la photo */}
        <div
          className="absolute left-5 bottom-6 text-white motion-safe:animate-monte"
          style={{ right: photos.length > 1 ? 84 : 20, animationDelay: "180ms" }}
        >
          <div className="flex flex-wrap gap-2 mb-2.5">
            {listing.is_certified && <BadgeCertifie size="sm" />}
            <PastilleCompatibilite score={listing.score_compatibilite} />
            {listing.est_vente && (
              <span
                className="rounded-full font-bold text-white"
                style={{ padding: "5px 10px", background: "#1D4ED8", fontSize: 12 }}
              >
                {labelTransaction(true)}
              </span>
            )}
          </div>
          <h1 className="m-0 font-extrabold" style={{ fontSize: 27, lineHeight: 1.15, letterSpacing: "-0.3px" }}>
            {listing.title}
          </h1>
          <p className="m-0 mt-1.5 flex items-center gap-1.5" style={{ fontSize: 13, color: "rgba(255,255,255,0.85)" }}>
            <MapPin size={15} className="shrink-0" aria-hidden="true" />
            {lieu}
          </p>
          <p className="m-0 mt-2 font-extrabold" style={{ fontSize: 22 }}>
            {formatMontant(listing.prix, listing.devise)}
            {!listing.est_vente && (
              <span className="font-medium" style={{ fontSize: 13, color: "rgba(255,255,255,0.8)" }}>
                {" "}
                /mois
              </span>
            )}
          </p>
        </div>
      </div>

      <div className="relative grow flex flex-col gap-5 px-5 pt-5 pb-6">
        {messagePartage}
        {chiffres}
        {enBref}
        {description}
        {equipements}
        {compatibilite}
        {disponibilite}
        {localisation}
        {proprietaire}
        {prixVente}
        {coutEntree}
      </div>

      {/* Barre du bas : prix et action, au-dessus de la barre de gestes */}
      <div
        className="sticky bottom-0 z-10 bg-white"
        style={{
          padding: "14px 20px",
          paddingBottom: "calc(14px + var(--inset-bas))",
          borderRadius: "24px 24px 0 0",
          boxShadow: "0 -10px 28px rgba(15,32,64,0.1)",
        }}
      >
        {formulaireOuvert ? (
          formulaire
        ) : (
          <div className="flex items-center gap-3.5">
            <div className="shrink-0">
              <div className="font-extrabold" style={{ fontSize: 18, color: "#C2410C" }}>
                {formatMontantCourt(listing.prix, listing.devise)}
              </div>
              <div style={{ fontSize: 12, color: TEXTE_SECONDAIRE }}>
                {listing.est_vente ? "prix de vente" : "par mois"}
              </div>
            </div>
            <div className="grow min-w-0">{action}</div>
          </div>
        )}
      </div>
    </div>
  );
}

const BOUTON_CLAIR =
  "appui h-11 px-4 rounded-full bg-white inline-flex items-center gap-2 font-semibold transition-colors hover:bg-[#F8FAFC]";
const STYLE_BOUTON_CLAIR = { fontSize: 14, color: "#1E293B", border: "1.5px solid #E2E8F0" };

/** Fiche sur ordinateur : barre du haut du site, contenu centré, pied de page. */
function EcranAnnoncePC({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  return (
    <div className="min-h-screen flex flex-col" style={{ background: "#F0F4FA" }}>
      <BarreSite />
      <main className="pc-page grow pt-6 pb-16 flex flex-col gap-7">
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="self-start h-10 -ml-2 px-2 -mb-5 inline-flex items-center gap-2 rounded-lg font-semibold hover:underline underline-offset-4"
          style={{ fontSize: 14, color: "#475569" }}
        >
          <ArrowLeft size={18} aria-hidden="true" />
          Retour
        </button>
        {children}
      </main>
      <PiedPC />
    </div>
  );
}

/** Grande photo, et jusqu'à quatre vignettes à droite pour en changer. */
function GaleriePC({
  photos,
  titre,
  index,
  onChoisir,
}: {
  photos: (string | undefined)[];
  titre: string;
  index: number;
  onChoisir: (index: number) => void;
}) {
  const plusieurs = photos.length > 1;
  const decaler = (pas: number) => onChoisir((index + pas + photos.length) % photos.length);
  // Quatre vignettes, celle de la photo affichée toujours comprise.
  const debut = Math.max(0, Math.min(index - 1, photos.length - 4));
  const vignettes = photos.slice(debut, debut + 4);
  const fleche =
    "appui absolute top-1/2 -translate-y-1/2 w-12 h-12 rounded-full bg-white flex items-center justify-center";

  return (
    <div className={`h-[min(460px,46vh)] min-h-[300px] grid gap-3 ${plusieurs ? "grid-cols-[minmax(0,1fr)_200px]" : ""}`}>
      <div className="relative min-h-0 overflow-hidden" style={{ borderRadius: 24, background: "#0F2040" }}>
        <PhotoAnnonce
          key={index}
          url={urlFichier(photos[index])}
          tailles="(min-width: 1200px) 924px, 75vw"
          alt={titre}
          width={LARGEUR_REPLI}
          height={HAUTEUR_REPLI}
          className="w-full h-full object-cover motion-safe:animate-fondu"
          decoding="async"
        />
        {plusieurs && (
          <>
            <button
              type="button"
              onClick={() => decaler(-1)}
              aria-label="Photo précédente"
              className={`${fleche} left-4`}
              style={{ color: "#0F2040", boxShadow: "0 8px 20px rgba(15,32,64,0.25)" }}
            >
              <ArrowLeft size={20} aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={() => decaler(1)}
              aria-label="Photo suivante"
              className={`${fleche} right-4`}
              style={{ color: "#0F2040", boxShadow: "0 8px 20px rgba(15,32,64,0.25)" }}
            >
              <ArrowRight size={20} aria-hidden="true" />
            </button>
            <span
              className="absolute right-4 bottom-4 rounded-full text-white font-bold"
              style={{ padding: "6px 12px", background: "rgba(15,32,64,0.75)", fontSize: 13 }}
              aria-live="polite"
            >
              <span className="sr-only">Photo </span>
              {index + 1} / {photos.length}
            </span>
          </>
        )}
      </div>
      {plusieurs && (
        <div className="min-h-0 grid grid-rows-4 gap-3">
          {vignettes.map((url, i) => {
            const rang = debut + i;
            return (
              <button
                key={rang}
                type="button"
                onClick={() => onChoisir(rang)}
                aria-label={`Voir la photo ${rang + 1}`}
                aria-pressed={index === rang}
                className="min-h-0 p-0 overflow-hidden transition-opacity hover:opacity-100"
                style={{
                  borderRadius: 16,
                  background: "#E2E8F0",
                  opacity: index === rang ? 1 : 0.8,
                  outline: index === rang ? "3px solid #EA580C" : "none",
                  outlineOffset: -3,
                }}
              >
                <PhotoAnnonce
                  url={urlFichier(url)}
                  tailles="200px"
                  alt=""
                  width={LARGEUR_REPLI}
                  height={HAUTEUR_REPLI}
                  className="w-full h-full object-cover"
                  loading="lazy"
                  decoding="async"
                />
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

type DetailAnnonce = Awaited<ReturnType<typeof listingsAPI.detail>>;

/** Action de la barre du bas, selon le visiteur et l'état de sa candidature. */
function Action({
  listing,
  connecte,
  estLocataire,
  niveauSuffisant,
  niveauRequis,
  dejaCandidat,
  libelle,
  onOuvrir,
}: {
  listing: DetailAnnonce;
  connecte: boolean;
  estLocataire: boolean;
  niveauSuffisant: boolean;
  niveauRequis: number;
  dejaCandidat: boolean;
  libelle: string;
  onOuvrir: () => void;
}) {
  const bouton = "appui w-full h-[54px] rounded-2xl font-bold text-white flex items-center text-center";

  if (listing.is_owner) {
    return (
      <Link
        to={`/owner/listings/${listing.id}`}
        className={`${bouton} justify-center`}
        style={{ background: "#1E3A5F", fontSize: 15 }}
      >
        Gérer mon annonce
      </Link>
    );
  }
  if (dejaCandidat) {
    const statut = listing.ma_candidature!.status;
    return (
      <div
        role="status"
        className={`${bouton} justify-center gap-2 px-3 leading-tight`}
        style={{ background: statut === "rejected" ? "#64748B" : "#047857", fontSize: 14 }}
      >
        <CheckCircle size={18} className="shrink-0" aria-hidden="true" />
        {LIBELLES_CANDIDATURE[statut]}
      </div>
    );
  }
  if (!connecte) {
    return (
      <Link
        to="/inscription"
        className={`${bouton} justify-center bouton-action px-3 leading-tight`}
        style={{ fontSize: 14 }}
      >
        {listing.est_vente ? "Créer un compte pour contacter le vendeur" : "Créer un compte pour candidater"}
      </Link>
    );
  }
  if (!estLocataire) {
    return (
      <p className="m-0 text-sm text-center" style={{ color: TEXTE_SECONDAIRE }}>
        {listing.est_vente
          ? "Seuls les comptes locataires peuvent contacter le vendeur."
          : "Seuls les comptes locataires peuvent candidater."}
      </p>
    );
  }
  if (!niveauSuffisant) {
    return (
      <Link
        to="/tenant/profile"
        className={`${bouton} justify-center flex-col leading-tight`}
        style={{ background: "#1E3A5F", height: "auto", minHeight: 54, padding: "8px 12px" }}
      >
        <span style={{ fontSize: 14 }}>
          {niveauRequis === 2 ? "Vérifiez votre identité" : "Vérifiez votre téléphone"}
        </span>
        <span className="font-normal" style={{ fontSize: 12, color: "rgba(255,255,255,0.78)" }}>
          {niveauRequis === 2 ? "Les annonces certifiées demandent le niveau 2" : "Requis pour candidater"}
        </span>
      </Link>
    );
  }
  return (
    <button
      type="button"
      onClick={onOuvrir}
      className={`${bouton} bouton-action justify-between px-5`}
      style={{ fontSize: 15 }}
    >
      {libelle}
      <ArrowRight size={19} strokeWidth={2.4} aria-hidden="true" />
    </button>
  );
}

function Ligne({ label, valeur }: { label: string; valeur: string }) {
  return (
    <div className="flex justify-between">
      <span className="text-xs" style={{ color: TEXTE_SECONDAIRE }}>
        {label}
      </span>
      <span className="text-xs font-bold" style={{ color: "#1E293B" }}>
        {valeur}
      </span>
    </div>
  );
}
