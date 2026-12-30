import { ArrowRight, CheckCircle, ShieldCheck, Smartphone, Star, Zap } from "lucide-react";
import { Link } from "react-router";

import { Hero } from "../components/Hero";
import { BarreSite, PiedPC } from "../components/BarrePC";
import { useAuth } from "../context/AuthContext";
import { useGrandEcran } from "../hooks/useGrandEcran";

const ETAPES = [
  {
    numero: "01",
    icone: ShieldCheck,
    titre: "Vérification des deux côtés",
    description:
      "Le locataire construit son Passeport vérifié, le propriétaire fait certifier son annonce. La confiance est établie avant la première visite.",
    couleur: "#1E3A5F",
  },
  {
    numero: "02",
    icone: Zap,
    titre: "Mise en relation ciblée",
    description:
      "Budget, quartier, type de bien, niveau de confiance : seuls les profils réellement compatibles se rencontrent.",
    couleur: "#F97316",
  },
  {
    numero: "03",
    icone: Smartphone,
    titre: "Visite et accord",
    description:
      "Messagerie intégrée pour organiser la visite et convenir des conditions. Caution et loyer se règlent ensuite directement entre bailleur et locataire.",
    couleur: "#10B981",
  },
];

const NIVEAUX = [
  { niveau: "1", titre: "Basique", critere: "Numéro vérifié par SMS" },
  { niveau: "2", titre: "Identifié", critere: "Pièce d'identité validée" },
  { niveau: "3", titre: "Solvable", critere: "Revenus justifiés" },
  { niveau: "4", titre: "Recommandé", critere: "Avis d'anciens bailleurs" },
];

const GARANTIES = [
  "Annonces certifiées sur pièces de propriété",
  "Passeport Locataire vérifié à quatre niveaux",
  "Services Tcheyna payables par Mobile Money, avec reçu",
  "Avis croisés après chaque location",
];

const ANCRES = [
  { href: "#comment", label: "Comment ça marche" },
  { href: "#passeport", label: "Le Passeport" },
  { href: "#garanties", label: "Garanties" },
] as const;

export function Landing() {
  const { user, accueilDuRole } = useAuth();
  const pc = useGrandEcran();

  return (
    <div className="sous-barre-etat min-h-screen flex flex-col" style={{ background: "#0F2040" }}>
      {pc && <BarreSite ancres={ANCRES} />}
      <Hero />

      {/* Repères du marché — chiffres du recensement RGPH-4 2025 */}
      <div
        className={
          pc
            ? "pc-page py-10 grid grid-cols-3 gap-4"
            : "mx-4 mb-8 md:mx-auto md:w-full md:max-w-xl rounded-2xl px-6 py-5 grid grid-cols-3 gap-4"
        }
        style={pc ? undefined : { background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.1)" }}
      >
        {[
          { valeur: "3,4 M", label: "Habitants à Conakry" },
          { valeur: "89 %", label: "Pénétration mobile" },
          { valeur: "2 faces", label: "Vérifiées, pas une" },
        ].map((stat) => (
          <div key={stat.label} className="flex flex-col items-center text-center">
            <span className="text-white font-bold text-xl lg:text-4xl lg:font-extrabold">{stat.valeur}</span>
            <span className="text-white/50 lg:text-white/75 text-xs lg:text-base mt-0.5 lg:mt-1.5 leading-tight">
              {stat.label}
            </span>
          </div>
        ))}
      </div>

      {/* ─── Comment ça marche ─────────────────────────────── */}
      <section id="comment" className="pc-page px-6 py-16 lg:py-24 scroll-mt-[72px]" style={{ background: "#F0F4FA" }}>
        <h2
          className="text-center mb-3 text-[26px] lg:text-[38px] lg:tracking-tight"
          style={{ color: "#1E3A5F", fontWeight: 800 }}
        >
          Comment ça marche ?
        </h2>
        <p className="text-center text-gray-500 mb-10 lg:mb-14 text-sm lg:text-lg max-w-sm lg:max-w-xl mx-auto">
          Un système de confiance progressive, des deux côtés du marché.
        </p>

        <div className="space-y-5 max-w-md mx-auto lg:max-w-none lg:space-y-0 lg:grid lg:grid-cols-3 lg:gap-6">
          {ETAPES.map((etape) => (
            <div
              key={etape.numero}
              className="flex gap-4 p-5 rounded-2xl lg:flex-col lg:gap-6 lg:p-8 lg:rounded-3xl"
              style={{ background: "white", boxShadow: "0 2px 12px rgba(30,58,95,0.07)" }}
            >
              <div
                className="w-12 h-12 rounded-xl flex items-center justify-center flex-shrink-0"
                style={{ background: `${etape.couleur}12` }}
              >
                <etape.icone size={22} style={{ color: etape.couleur }} />
              </div>
              <div>
                <p className="text-xs font-bold mb-1" style={{ color: etape.couleur }}>
                  ÉTAPE {etape.numero}
                </p>
                <h3 className="font-bold mb-1" style={{ color: "#1E293B", fontSize: pc ? 19 : 15, lineHeight: 1.4 }}>
                  {etape.titre}
                </h3>
                <p className="text-gray-500 text-sm lg:text-base leading-relaxed">{etape.description}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* ─── Les quatre niveaux du Passeport ───────────────── */}
      <section id="passeport" className="pc-page px-6 py-14 lg:py-24 scroll-mt-[72px]" style={{ background: "white" }}>
        <h2
          className="text-center mb-2 text-[24px] lg:text-[38px] lg:tracking-tight"
          style={{ color: "#1E3A5F", fontWeight: 800 }}
        >
          Le Passeport Locataire
        </h2>
        <p className="text-center text-gray-500 mb-8 lg:mb-14 text-sm lg:text-lg max-w-sm lg:max-w-xl mx-auto">
          Plus votre profil est vérifié, plus les propriétaires vous font confiance — et plus vous êtes prioritaire.
        </p>

        <div className="max-w-md mx-auto space-y-2.5 lg:max-w-none lg:space-y-0 lg:grid lg:grid-cols-4 lg:gap-5">
          {NIVEAUX.map((n, i) => (
            <div
              key={n.niveau}
              className="relative flex items-center gap-4 p-4 rounded-2xl lg:flex-col lg:items-start lg:gap-5 lg:p-7 lg:rounded-3xl"
              style={{ background: "#F8FAFC", border: "1px solid #E2E8F0" }}
            >
              <div
                className="w-9 h-9 rounded-full flex items-center justify-center flex-shrink-0 font-bold text-white"
                style={{
                  background: ["#3B82F6", "#8B5CF6", "#10B981", "#F97316"][i],
                  fontSize: "14px",
                }}
              >
                {n.niveau}
              </div>
              <div className="flex-1 min-w-0">
                <p className="font-bold text-sm lg:text-lg" style={{ color: "#1E293B" }}>
                  {n.titre}
                </p>
                <p className="text-xs lg:text-base text-gray-500">{n.critere}</p>
              </div>
              {i === 3 && (
                <Star
                  size={16}
                  className="lg:absolute lg:top-8 lg:right-7"
                  style={{ color: "#F97316", flexShrink: 0 }}
                />
              )}
            </div>
          ))}
        </div>
      </section>

      {/* ─── Garanties ─────────────────────────────────────── */}
      <section
        id="garanties"
        className="pc-page px-6 py-12 lg:py-24 scroll-mt-[72px]"
        style={{ background: "#1E3A5F" }}
      >
        <h2
          className="text-white text-center mb-8 lg:mb-12 text-[22px] lg:text-[38px] lg:tracking-tight"
          style={{ fontWeight: 800 }}
        >
          La confiance, au cœur du produit
        </h2>
        <div className="space-y-3 max-w-md mx-auto lg:max-w-4xl lg:space-y-0 lg:grid lg:grid-cols-2 lg:gap-5">
          {GARANTIES.map((garantie) => (
            <div key={garantie} className="flex items-center gap-3 lg:p-6 lg:rounded-2xl lg:bg-white/[0.07]">
              <CheckCircle size={18} style={{ color: "#F97316", flexShrink: 0 }} />
              <span className="text-white/80 lg:text-white text-sm lg:text-base">{garantie}</span>
            </div>
          ))}
        </div>

        <div className="mt-10 text-center">
          <Link
            to={user ? accueilDuRole() : "/inscription"}
            className="inline-flex items-center gap-2 py-4 px-8 rounded-2xl font-semibold text-white transition-transform active:scale-95"
            style={{ background: "#F97316", fontSize: "16px" }}
          >
            {user ? "Retourner à mon espace" : "Commencer gratuitement"}
            <ArrowRight size={18} />
          </Link>
          {!user && (
            <p className="text-white/50 text-sm mt-4">
              Déjà inscrit ?{" "}
              <Link to="/login" className="font-semibold underline underline-offset-4 text-white/80">
                Se connecter
              </Link>
            </p>
          )}
        </div>
      </section>

      {pc ? (
        <PiedPC />
      ) : (
        <footer className="px-6 py-8 text-center border-t border-white/10" style={{ background: "#0F2040" }}>
          <span className="text-white font-bold text-xl tracking-tight">tcheyna</span>
          <p className="text-white/40 text-xs mt-2">Conakry, République de Guinée</p>
          <p className="text-white/30 text-xs mt-1">
            © {new Date().getFullYear()} Tcheyna — La location immobilière, en toute confiance
          </p>

          <div className="mt-5 flex flex-wrap gap-x-4 gap-y-2 justify-center">
            {[
              { to: "/legal/cgu", label: "Conditions générales" },
              { to: "/legal/confidentialite", label: "Confidentialité" },
              { to: "/legal/mentions", label: "Mentions légales" },
            ].map((lien) => (
              <Link
                key={lien.to}
                to={lien.to}
                className="text-white/45 text-xs underline underline-offset-4 hover:text-white/70"
              >
                {lien.label}
              </Link>
            ))}
          </div>
        </footer>
      )}
    </div>
  );
}
