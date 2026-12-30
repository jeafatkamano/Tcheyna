/**
 * Bienvenue.tsx — Écran du premier lancement de l'application.
 *
 * Refonte « photos en grand » (maquette validée le 23/12/2026) : un seul
 * écran au lieu des trois de la présentation du lot 3.13. Photo d'un
 * immeuble d'appartements en plein écran, marque en haut, et une carte bleu
 * nuit en bas avec la promesse et les trois choix (chercher, louer, se
 * connecter).
 *
 * Quitter l'écran par l'un des liens le marque comme vu (lib/presentation.ts) :
 * l'application ne le remontrera plus.
 *
 * Animations (principes d'Emil Kowalski, styles/theme.css) : la photo se pose
 * (léger dézoom), la marque descend, la carte monte, puis les choix
 * arrivent en cascade. Rien ne bouge si le système demande moins d'animations
 * (classes motion-safe:).
 *
 * Photo : Unsplash, images.unsplash.com/photo-1776411156081-9d0c48e02dde
 * (licence Unsplash, usage libre), recadrée en portrait, WebP 480 et 780 px.
 */
import { ArrowRight } from "lucide-react";
import type { CSSProperties } from "react";
import { Link } from "react-router";

// `?no-inline` : l'image reste un fichier, jamais du base64 dans le JS.
import immeuble480 from "../assets/bienvenue/immeuble-480.webp?no-inline";
import immeuble780 from "../assets/bienvenue/immeuble-780.webp?no-inline";
import { Monogramme } from "../components/Marque";
import { marquerPresentationVue } from "../lib/presentation";

const TEXTE_SECONDAIRE = "rgba(255,255,255,0.8)";

/** Délai d'entrée d'un élément de la cascade. */
function delai(ms: number): CSSProperties {
  return { animationDelay: `${ms}ms` };
}

export function Bienvenue() {
  return (
    <main className="relative min-h-dvh overflow-hidden text-white" style={{ background: "#0F2040" }}>
      {/* Photo plein écran : un immeuble d'appartements (décor) */}
      <img
        src={immeuble780}
        srcSet={`${immeuble480} 480w, ${immeuble780} 780w`}
        sizes="100vw"
        alt=""
        width={780}
        height={1688}
        decoding="async"
        className="absolute inset-0 w-full h-full object-cover object-top motion-safe:animate-photo"
        style={{ animationDuration: "1800ms" }}
      />
      <div
        aria-hidden="true"
        className="absolute inset-0"
        style={{
          background:
            "linear-gradient(180deg, rgba(15,32,64,0.6) 0%, rgba(15,32,64,0) 24%, rgba(15,32,64,0) 44%, rgba(15,32,64,0.88) 74%, #0F2040 100%)",
        }}
      />

      <div className="relative min-h-dvh flex flex-col px-4" style={{ paddingBottom: "calc(20px + var(--inset-bas))" }}>
        {/* Marque */}
        <div
          className="flex flex-col items-center gap-2 motion-safe:animate-monte"
          style={{ paddingTop: "calc(44px + var(--inset-haut))", ...delai(150) }}
        >
          <span style={{ textShadow: "0 2px 12px rgba(0,0,0,0.35)" }}>
            <Monogramme taille={40} />
          </span>
          <span className="font-extrabold" style={{ fontSize: 22, letterSpacing: -0.2, textShadow: "0 2px 12px rgba(0,0,0,0.35)" }}>
            tcheyna
          </span>
        </div>

        <div className="grow" />

        {/* Carte du bas : promesse et choix */}
        <div
          className="mx-auto w-full max-w-md flex flex-col items-center text-center motion-safe:animate-flou"
          style={{
            padding: "28px 22px 18px",
            borderRadius: 30,
            background: "rgba(21,40,72,0.92)",
            border: "1px solid rgba(255,255,255,0.08)",
            boxShadow: "0 24px 48px rgba(0,0,0,0.4)",
            ...delai(300),
          }}
        >
          <h1 className="m-0 font-extrabold" style={{ fontSize: 27, lineHeight: 1.22, letterSpacing: -0.4 }}>
            Votre prochain logement, en toute confiance
          </h1>
          <p className="m-0 mt-3" style={{ fontSize: 14, lineHeight: 1.55, color: TEXTE_SECONDAIRE }}>
            Repérez les annonces certifiées et les propriétaires vérifiés à Conakry, puis candidatez depuis votre
            téléphone.
          </p>

          <div className="w-full flex flex-col gap-2.5 mt-6">
            <Link
              to="/inscription?role=tenant"
              onClick={marquerPresentationVue}
              className="bouton-action appui h-14 rounded-[18px] flex items-center justify-center gap-2.5 font-bold no-underline motion-safe:animate-monte"
              style={{ fontSize: 16, ...delai(520) }}
            >
              Je cherche un logement
              <ArrowRight size={18} strokeWidth={2.4} aria-hidden="true" />
            </Link>
            <Link
              to="/inscription?role=landlord"
              onClick={marquerPresentationVue}
              className="appui h-14 rounded-[18px] flex items-center justify-center font-bold text-white no-underline motion-safe:animate-monte"
              style={{
                fontSize: 16,
                background: "rgba(255,255,255,0.08)",
                border: "1.5px solid rgba(255,255,255,0.28)",
                ...delai(580),
              }}
            >
              Je mets en location
            </Link>
            <p className="m-0 motion-safe:animate-monte" style={{ fontSize: 14, color: TEXTE_SECONDAIRE, ...delai(640) }}>
              Déjà un compte ?{" "}
              <Link
                to="/login"
                onClick={marquerPresentationVue}
                className="inline-block py-3 font-bold underline"
                style={{ color: "#FDBA74" }}
              >
                Se connecter
              </Link>
            </p>
          </div>
        </div>
      </div>
    </main>
  );
}
