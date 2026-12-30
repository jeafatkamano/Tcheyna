/**
 * HeroPC.tsx — Première section de la page d'accueil sur ordinateur : la
 * promesse et les deux entrées à gauche, un immeuble en grand à droite, puis
 * les annonces d'exemple (`children`). La photo n'est chargée que là : le
 * téléphone garde le hero léger (Hero.tsx).
 */
import { ArrowRight, BadgeCheck, Home, ShieldCheck, Users } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";

import immeuble from "../assets/bienvenue/immeuble-780.webp?no-inline";

const CARTE_FLOTTANTE = "absolute flex items-center gap-3 bg-white motion-safe:animate-monte";
const STYLE_FLOTTANTE = {
  padding: "14px 18px 14px 14px",
  borderRadius: 18,
  boxShadow: "0 20px 44px rgba(15,32,64,0.28)",
};

function Pastille({ children }: { children: ReactNode }) {
  return (
    <span
      className="w-11 h-11 rounded-xl flex items-center justify-center shrink-0"
      style={{ background: "var(--orange-pale)" }}
    >
      {children}
    </span>
  );
}

export function HeroPC({ connecte, children }: { connecte: boolean; children: ReactNode }) {
  return (
    <>
      <section className="pc-page text-white" style={{ background: "var(--degrade-nuit)" }}>
        <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,440px)] gap-12 xl:gap-16 items-center pt-16 pb-20">
          <div>
            <p className="m-0 mb-6 inline-flex items-center gap-2 rounded-full border border-[#F97316]/30 bg-[#F97316]/15 px-4 py-2 text-[14px] font-semibold text-[#FDBA74]">
              <ShieldCheck size={16} aria-hidden="true" />
              Vérifié des deux côtés
            </p>
            <h1
              className="m-0 font-extrabold motion-safe:animate-monte"
              style={{ fontSize: "clamp(40px, 4.2vw, 60px)", lineHeight: 1.06, letterSpacing: "-1.6px" }}
            >
              <span className="block">Votre prochain</span>{" "}
              <span className="block whitespace-nowrap">chez-vous à Conakry,</span>{" "}
              <span className="block" style={{ color: "#F97316" }}>
                en toute confiance.
              </span>
            </h1>
            <p className="m-0 mt-6 max-w-lg" style={{ fontSize: 18, lineHeight: 1.6, color: "rgba(255,255,255,0.8)" }}>
              Annonces certifiées sur pièces, locataires vérifiés, messagerie intégrée. Vous visitez l'esprit
              tranquille.
            </p>
            <div className="mt-9 flex flex-wrap gap-3.5">
              <Link
                to="/onboarding/tenant"
                className="bouton-action appui h-14 px-5 xl:px-7 rounded-2xl whitespace-nowrap inline-flex items-center gap-3 font-bold no-underline"
                style={{ fontSize: 16 }}
              >
                <Users size={20} aria-hidden="true" />
                Je cherche un logement
                <ArrowRight size={18} aria-hidden="true" />
              </Link>
              <Link
                to="/onboarding/owner"
                className="appui h-14 px-5 xl:px-7 rounded-2xl whitespace-nowrap inline-flex items-center gap-3 font-bold text-white no-underline transition-colors bg-white/[0.08] hover:bg-white/[0.16]"
                style={{ fontSize: 16, border: "1.5px solid rgba(255,255,255,0.28)" }}
              >
                <Home size={20} aria-hidden="true" />
                Je mets en location
              </Link>
            </div>
            {!connecte && (
              <p className="m-0 mt-6" style={{ fontSize: 15, color: "rgba(255,255,255,0.75)" }}>
                Vous avez déjà un compte ?{" "}
                <Link to="/login" className="font-semibold text-[#FDBA74] underline underline-offset-4">
                  Connectez-vous
                </Link>
              </p>
            )}
          </div>

          {/* Photo de décor et deux rappels de la promesse */}
          <div className="relative h-[520px]">
            <div className="absolute inset-0 overflow-hidden" style={{ borderRadius: 32, background: "#15294A" }}>
              <img
                src={immeuble}
                alt=""
                width={780}
                height={1688}
                decoding="async"
                fetchPriority="high"
                className="w-full h-full object-cover motion-safe:animate-photo"
                style={{ objectPosition: "50% 42%" }}
              />
            </div>
            <div
              className={`${CARTE_FLOTTANTE} -left-14 top-12`}
              style={{ ...STYLE_FLOTTANTE, animationDelay: "200ms" }}
            >
              <Pastille>
                <BadgeCheck size={22} color="#C2410C" aria-hidden="true" />
              </Pastille>
              <p className="m-0" style={{ fontSize: 13, color: "#475569" }}>
                <strong className="block" style={{ fontSize: 15, color: "#0F2040" }}>
                  Annonce certifiée
                </strong>
                Contrôlée sur pièces
              </p>
            </div>
            <div
              className={`${CARTE_FLOTTANTE} -left-8 bottom-12`}
              style={{ ...STYLE_FLOTTANTE, animationDelay: "320ms" }}
            >
              <Pastille>
                <ShieldCheck size={22} color="#C2410C" aria-hidden="true" />
              </Pastille>
              <p className="m-0" style={{ fontSize: 13, color: "#475569" }}>
                <strong className="block" style={{ fontSize: 15, color: "#0F2040" }}>
                  Locataire vérifié
                </strong>
                Passeport à quatre niveaux
              </p>
            </div>
          </div>
        </div>
      </section>

      <section aria-labelledby="exemples" className="pc-page py-20" style={{ background: "#F0F4FA" }}>
        <h2
          id="exemples"
          className="m-0 font-extrabold"
          style={{ fontSize: 32, letterSpacing: "-0.6px", color: "#0F2040" }}
        >
          À quoi ressemble une annonce certifiée
        </h2>
        <p className="m-0 mt-2 mb-8" style={{ fontSize: 16, color: "#475569" }}>
          Des exemples, pour vous montrer ce que vous trouverez sur Tcheyna.
        </p>
        {children}
      </section>
    </>
  );
}
