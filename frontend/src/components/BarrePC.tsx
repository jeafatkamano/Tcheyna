/**
 * BarrePC.tsx — Barre de navigation du site sur ordinateur, et son pied de
 * page. En haut, blanche, toujours visible : marque, entrées en toutes
 * lettres, cloche et compte ; « Se connecter » et « Créer un compte » pour un
 * visiteur. Le téléphone garde la barre du bas (Layout).
 */
import { Bell, Heart, Plus } from "lucide-react";
import { Link, useLocation } from "react-router";

import { useAuth } from "../context/AuthContext";
import { useCompteurs } from "../hooks/useCompteurs";
import { transitionPage } from "../lib/transitions";
import { Avatar } from "./Avatar";
import { entreeActive, navigationDuRole } from "./navigation";

interface Props {
  messagesNonLus?: number;
  notifsNonLues?: number;
  /** Page d'accueil : liens vers ses sections, pour un visiteur. */
  ancres?: readonly { href: string; label: string }[];
}

const LIEN =
  "relative h-10 px-3 xl:px-4 whitespace-nowrap rounded-full inline-flex items-center gap-2 font-semibold no-underline transition-colors";
const ROND =
  "relative w-11 h-11 rounded-full inline-flex items-center justify-center text-[#334155] transition-colors hover:bg-[#F0F4FA]";

export function BarrePC({ messagesNonLus = 0, notifsNonLues = 0, ancres = [] }: Props) {
  const { user, chargement, accueilDuRole } = useAuth();
  const { pathname } = useLocation();

  return (
    <header
      className="pc-page sticky top-0 z-40 bg-white"
      style={{
        // Tablette dans l'application : bande bleu nuit sous la barre d'état,
        // dont les icônes sont claires.
        borderTop: "var(--inset-haut) solid #0F2040",
        borderBottom: "1px solid #E2E8F0",
      }}
    >
      <div className="h-[72px] flex items-center gap-5 xl:gap-8">
        <Link
          to={user ? accueilDuRole() : "/"}
          className="font-extrabold no-underline"
          style={{ fontSize: 24, letterSpacing: "-0.6px", color: "#0F2040" }}
          aria-label="Tcheyna, accueil"
        >
          tcheyna<span style={{ color: "#EA580C" }}>.</span>
        </Link>

        {user ? (
          <>
            <nav aria-label="Navigation principale" className="flex items-center gap-1">
              {navigationDuRole(user.role)
                .filter((e) => e.path !== "/parametres") // le compte est à droite
                .map((e) => {
                  const actif = entreeActive(e.path, pathname);
                  const badge = e.compteur === "messages" ? messagesNonLus : 0;
                  return (
                    <Link
                      key={e.path}
                      to={e.path}
                      viewTransition={transitionPage()}
                      aria-current={actif ? "page" : undefined}
                      className={`${LIEN} ${actif ? "bg-[#FFF1E6] text-[#C2410C]" : "text-[#334155] hover:bg-[#F0F4FA]"}`}
                      style={{ fontSize: 15 }}
                    >
                      {e.label}
                      {badge > 0 && (
                        <span
                          className="min-w-5 h-5 px-1.5 rounded-full text-white inline-flex items-center justify-center font-bold"
                          style={{ background: "#C2410C", fontSize: 11 }}
                        >
                          {badge > 9 ? "9+" : badge}
                          <span className="sr-only"> non lus</span>
                        </span>
                      )}
                    </Link>
                  );
                })}
            </nav>

            <div className="ml-auto flex items-center gap-1.5">
              {(user.role === "landlord" || user.role === "agency") && (
                <Link
                  to="/owner/listings/nouveau"
                  className="bouton-action appui h-11 px-5 mr-2 rounded-full whitespace-nowrap inline-flex items-center gap-2 font-bold no-underline"
                  style={{ fontSize: 14, boxShadow: "none" }}
                >
                  <Plus size={17} strokeWidth={2.6} aria-hidden="true" />
                  <span>
                    Publier<span className="max-xl:sr-only"> une annonce</span>
                  </span>
                </Link>
              )}
              {user.role === "tenant" && (
                <Link to="/tenant/favoris" className={ROND} aria-label="Mes favoris" title="Mes favoris">
                  <Heart size={20} aria-hidden="true" />
                </Link>
              )}
              <Link
                to="/notifications"
                className={ROND}
                aria-label={`Notifications${notifsNonLues ? ` (${notifsNonLues} non lues)` : ""}`}
                title="Notifications"
              >
                <Bell size={20} aria-hidden="true" />
                {notifsNonLues > 0 && (
                  <span
                    className="absolute top-1 right-1 min-w-[18px] h-[18px] px-1 rounded-full text-white flex items-center justify-center font-bold"
                    style={{ background: "#C2410C", fontSize: 10, border: "2px solid #ffffff" }}
                    aria-hidden="true"
                  >
                    {notifsNonLues > 9 ? "9+" : notifsNonLues}
                  </span>
                )}
              </Link>
              <Link
                to="/parametres"
                viewTransition={transitionPage()}
                aria-label="Mon compte et paramètres"
                aria-current={entreeActive("/parametres", pathname) ? "page" : undefined}
                className="h-12 pl-1.5 pr-4 ml-1 rounded-full inline-flex items-center gap-2.5 no-underline transition-colors hover:bg-[#F0F4FA]"
                style={{ border: "1.5px solid #E2E8F0" }}
              >
                <Avatar nom={user.full_name} url={user.avatar_url} taille={34} forme="rond" fond="#C2410C" />
                <span className="max-w-32 truncate font-bold" style={{ fontSize: 14, color: "#1E293B" }}>
                  {user.full_name?.trim().split(/\s+/)[0]}
                </span>
              </Link>
            </div>
          </>
        ) : chargement ? null : ( // session en cours de vérification : ni compte, ni « Se connecter »
          <>
            {ancres.length > 0 && (
              <nav aria-label="Sections de la page" className="flex items-center gap-1">
                {ancres.map((a) => (
                  <a
                    key={a.href}
                    href={a.href}
                    className={`${LIEN} text-[#334155] hover:bg-[#F0F4FA]`}
                    style={{ fontSize: 15 }}
                  >
                    {a.label}
                  </a>
                ))}
              </nav>
            )}
            <div className="ml-auto flex items-center gap-2">
              <Link to="/login" className={`${LIEN} text-[#334155] hover:bg-[#F0F4FA]`} style={{ fontSize: 15 }}>
                Se connecter
              </Link>
              <Link
                to="/inscription"
                className="bouton-action appui h-11 px-5 rounded-full inline-flex items-center font-bold no-underline"
                style={{ fontSize: 14, boxShadow: "none" }}
              >
                Créer un compte
              </Link>
            </div>
          </>
        )}
      </div>
    </header>
  );
}

/** Barre des pages hors de l'espace connecté (accueil, fiche, légal, discussion) : charge ses compteurs. */
export function BarreSite({ ancres, activite }: Pick<Props, "ancres"> & { activite?: number }) {
  return <BarrePC {...useCompteurs(activite)} ancres={ancres} />;
}

const LIENS_PIED = [
  { to: "/legal/cgu", label: "Conditions générales" },
  { to: "/legal/confidentialite", label: "Confidentialité" },
  { to: "/legal/mentions", label: "Mentions légales" },
];

export function PiedPC() {
  return (
    <footer className="pc-page bg-white" style={{ borderTop: "1px solid #E2E8F0", paddingBottom: "var(--inset-bas)" }}>
      <div className="py-6 flex items-center justify-between gap-6" style={{ fontSize: 13, color: "#475569" }}>
        <span>© {new Date().getFullYear()} Tcheyna · Conakry, République de Guinée</span>
        <nav aria-label="Informations légales" className="flex gap-6">
          {LIENS_PIED.map((l) => (
            <Link
              key={l.to}
              to={l.to}
              className="no-underline hover:underline underline-offset-4"
              style={{ color: "#475569" }}
            >
              {l.label}
            </Link>
          ))}
        </nav>
      </div>
    </footer>
  );
}
