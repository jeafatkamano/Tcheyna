/**
 * PageLegale.tsx — Coquille commune aux pages légales.
 *
 * Ces pages sont consultables sans compte : on ne peut pas exiger d'accepter
 * des conditions qu'il faudrait un compte pour lire.
 */
import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { champsACompleter, EDITEUR, renseigne, type ChampEditeur } from "../../lib/editeur";

export const DERNIERE_MAJ = "15 septembre 2026";

export function PageLegale({
  titre,
  sousTitre,
  children,
}: {
  titre: string;
  sousTitre: string;
  children: ReactNode;
}) {
  const navigate = useNavigate();
  const premiere = useLocation().key === "default";
  return (
    <div className="min-h-screen" style={{ background: "#F0F4FA" }}>
      <div
        className="px-4 pt-6 pb-6"
        // Fond sous la barre d'état (bord à bord, index.css), contenu en dessous.
        style={{ background: "#1E3A5F", paddingTop: "calc(1.5rem + var(--inset-haut))" }}
      >
        {/* Page précédente (Paramètres, inscription) ; accueil si ouverte directement. */}
        <button
          type="button"
          onClick={() => (premiere ? navigate("/") : navigate(-1))}
          className="min-h-11 inline-flex items-center gap-2 text-white/80 text-sm mb-2"
        >
          <ArrowLeft size={17} aria-hidden="true" />
          Retour
        </button>
        <h1 className="text-white font-bold" style={{ fontSize: "22px" }}>
          {titre}
        </h1>
        <p className="text-white/60 text-sm mt-1">{sousTitre}</p>
        <p className="text-white/40 text-xs mt-3">Dernière mise à jour : {DERNIERE_MAJ}</p>
      </div>

      <div className="px-4 py-6 max-w-2xl mx-auto">
        <div
          className="rounded-2xl p-6 space-y-6"
          style={{ background: "white", boxShadow: "0 2px 12px rgba(30,58,95,0.07)" }}
        >
          {children}
        </div>

        <div className="mt-5 flex flex-wrap gap-x-4 gap-y-2 justify-center text-xs">
          <Link to="/legal/cgu" className="underline underline-offset-2" style={{ color: "#64748B" }}>
            Conditions générales
          </Link>
          <Link to="/legal/confidentialite" className="underline underline-offset-2" style={{ color: "#64748B" }}>
            Confidentialité
          </Link>
          <Link to="/legal/mentions" className="underline underline-offset-2" style={{ color: "#64748B" }}>
            Mentions légales
          </Link>
        </div>
      </div>
    </div>
  );
}

export function Section({ titre, children }: { titre: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="font-bold" style={{ color: "#1E3A5F", fontSize: "16px" }}>
        {titre}
      </h2>
      <div className="space-y-2 text-sm leading-relaxed" style={{ color: "#334155" }}>
        {children}
      </div>
    </section>
  );
}

export function Liste({ items }: { items: ReactNode[] }) {
  return (
    <ul className="space-y-1.5 pl-1">
      {items.map((item, i) => (
        <li key={i} className="flex gap-2.5">
          <span style={{ color: "#F97316", flexShrink: 0 }}>•</span>
          <span className="flex-1">{item}</span>
        </li>
      ))}
    </ul>
  );
}

/**
 * Élément d'identité juridique tiré de `editeur.ts`. Tant qu'il n'est pas
 * renseigné, le manque s'affiche au lieu d'être masqué : une mention légale
 * incomplète qui aurait l'air complète expose plus qu'un trou signalé.
 */
export function ACompleter({ champ, quoi }: { champ: ChampEditeur; quoi: string }) {
  if (renseigne(champ)) {
    return <span data-champ={champ}>{EDITEUR[champ]}</span>;
  }
  return (
    <span
      data-champ={champ}
      data-a-completer=""
      className="inline-block px-2 py-0.5 rounded font-semibold"
      style={{ background: "#FEF3C7", color: "#92400E", fontSize: "12.5px" }}
    >
      [à compléter : {quoi}]
    </span>
  );
}

/**
 * Désignation de l'éditeur dans le texte : le nom commercial, suivi de la
 * dénomination sociale (ou de son repère « à compléter »), qui seule
 * l'identifie juridiquement. La dénomination n'est pas répétée si elle se
 * confond avec le nom commercial.
 */
export function NomEditeur() {
  const nom = EDITEUR.nomCommercial.trim();
  const denomination = EDITEUR.denomination.trim();
  if (!nom) {
    return <ACompleter champ="denomination" quoi="dénomination sociale de l'éditeur" />;
  }
  if (denomination === nom) {
    return <span>{nom}</span>;
  }
  return (
    <span>
      {nom} (<ACompleter champ="denomination" quoi="dénomination sociale" />)
    </span>
  );
}

/** Vrai tant qu'au moins un champ d'identité manque. */
export function identiteIncomplete(): boolean {
  return champsACompleter().length > 0;
}
