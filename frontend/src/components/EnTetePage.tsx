/**
 * EnTetePage.tsx — En-tête bleu nuit des pages de l'espace connecté
 * (maquettes Accueil et Annonces, lot 3.15a).
 *
 * Le fond passe sous la barre d'état ; le contenu commence en dessous
 * (--inset-haut). `chevauchement` agrandit le bas pour qu'une carte remonte
 * dessus (marge négative côté page), `arrondi` arrondit les coins du bas.
 */
import { ArrowLeft, Bell } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { useGrandEcran } from "../hooks/useGrandEcran";
import { useRetour } from "../hooks/useRetour";
import { transitionPage } from "../lib/transitions";
import { Avatar } from "./Avatar";
import { useCoque } from "./coque";

interface Props {
  titre?: ReactNode;
  /** Élément à gauche du titre (avatar, retour). */
  gauche?: ReactNode;
  /** Élément à droite (cloche, action). */
  droite?: ReactNode;
  /** Contenu sous la ligne du titre (sélecteur, recherche). */
  children?: ReactNode;
  arrondi?: boolean;
  chevauchement?: number;
  /** Ordinateur : aligné sur une page de lecture (800 px) plutôt que sur 1136 px. */
  etroit?: boolean;
}

export function EnTetePage({
  titre,
  gauche,
  droite,
  children,
  arrondi = false,
  chevauchement = 0,
  etroit = false,
}: Props) {
  const pc = useGrandEcran();
  const ligne = titre !== undefined || gauche || droite;
  return (
    <header
      className={`px-5 text-white ${etroit ? "pc-etroit" : "pc-page"}`}
      style={{
        // Refonte : bleu nuit en dégradé, coins du bas arrondis et ombre portée.
        // Le fond part du haut de l'écran, sous la barre d'état : ses icônes
        // sont claires (capacitor.config.ts) et doivent rester sur du sombre.
        background: "var(--degrade-nuit)",
        // Ordinateur : bandeau droit sous la barre du haut, qui porte déjà la
        // marge de la barre d'état.
        paddingTop: pc ? 32 : "calc(var(--inset-haut) + 16px)",
        paddingBottom: (pc ? 32 : 20) + chevauchement,
        borderRadius: arrondi && !pc ? "0 0 28px 28px" : undefined,
        boxShadow: arrondi && !pc ? "0 16px 32px rgba(15,32,64,0.22)" : undefined,
      }}
    >
      {ligne && (
        <div className="min-h-11 flex items-center gap-3">
          {gauche}
          <div className="grow min-w-0">
            {typeof titre === "string" ? (
              <h1 className="m-0 font-extrabold truncate" style={{ fontSize: pc ? 30 : 24 }}>
                {titre}
              </h1>
            ) : (
              titre
            )}
          </div>
          {droite}
        </div>
      )}
      {children && <div className={`flex flex-col gap-3.5 ${ligne ? "mt-3.5" : ""}`}>{children}</div>}
    </header>
  );
}

/** Cloche des notifications, avec un point quand il y en a de non lues. */
export function BoutonNotifications() {
  const { notifsNonLues } = useCoque();
  if (useGrandEcran()) return null; // déjà dans la barre du haut
  return (
    <Link
      to="/notifications"
      aria-label={`Notifications${notifsNonLues ? ` (${notifsNonLues} non lues)` : ""}`}
      className="appui relative w-11 h-11 shrink-0 rounded-full flex items-center justify-center bg-white"
      style={{ color: "#EA580C" }}
    >
      <Bell size={20} aria-hidden="true" />
      {notifsNonLues > 0 && (
        <span
          className="absolute rounded-full"
          style={{ top: 9, right: 10, width: 9, height: 9, background: "#EA580C", border: "2px solid #ffffff" }}
          aria-hidden="true"
        />
      )}
    </Link>
  );
}

/** Avatar de l'utilisateur : ouvre la page Paramètres. */
export function BoutonCompte({ nom, url, taille = 44 }: { nom?: string | null; url?: string | null; taille?: number }) {
  if (useGrandEcran()) return null; // déjà dans la barre du haut
  return (
    <Link
      to="/parametres"
      viewTransition={transitionPage()}
      aria-label="Mon compte et paramètres"
      className="appui w-11 h-11 shrink-0 rounded-full flex items-center justify-center"
    >
      <span className="block rounded-full" style={{ boxShadow: "0 0 0 2px rgba(255,255,255,0.3)" }}>
        <Avatar nom={nom} url={url} taille={taille} forme="rond" fond="#C2410C" />
      </span>
    </Link>
  );
}

/** Flèche retour des pages secondaires (voir `useRetour` pour `repli`). */
export function BoutonRetour({ repli }: { repli: string }) {
  const retour = useRetour(repli);
  return (
    <button
      type="button"
      onClick={retour}
      aria-label="Retour"
      className="appui w-11 h-11 -ml-2 shrink-0 rounded-full flex items-center justify-center text-white"
    >
      <ArrowLeft size={22} aria-hidden="true" />
    </button>
  );
}
