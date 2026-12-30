/**
 * Layout.tsx — Coque de l'application connectée : barre haute et navigation
 * basse sur téléphone, barre du haut (BarrePC) sur ordinateur. La navigation
 * dépend du rôle réel de l'utilisateur. Pas de menu
 * latéral : favoris, paiements et déconnexion sont dans Paramètres, ouverte
 * par l'avatar et par l'onglet Profil.
 */
import { Bell } from "lucide-react";
import type { ReactNode } from "react";
import { Link, Outlet, useLocation, useMatches } from "react-router";

import { useAuth } from "../context/AuthContext";
import { useCompteurs } from "../hooks/useCompteurs";
import { useGrandEcran } from "../hooks/useGrandEcran";
import { transitionPage } from "../lib/transitions";
import { BarrePC, PiedPC } from "./BarrePC";
import { CoqueContext, type PoigneeRoute } from "./coque";
import { BoutonCompte } from "./EnTetePage";
import { Chargement } from "./Etats";
import { entreeActive, navigationDuRole } from "./navigation";

/** `children` : contenu donné directement, au lieu de la route enfant (messagerie). */
export function Layout({ children }: { children?: ReactNode } = {}) {
  const location = useLocation();
  const { user, chargement } = useAuth();
  // Page qui dessine son propre en-tête (handle de la route) : pas de barre haute.
  const enTetePropre = useMatches().some((m) => (m.handle as PoigneeRoute | undefined)?.enTetePropre);
  const { messagesNonLus, notifsNonLues } = useCompteurs();
  const pc = useGrandEcran();

  if (chargement) {
    return (
      <div className="sous-barre-etat min-h-screen flex items-center justify-center" style={{ background: "#F0F4FA" }}>
        <Chargement texte="Chargement de votre espace…" />
      </div>
    );
  }

  if (!user) return null; // RequireAuth s'occupe de la redirection

  const nav = navigationDuRole(user.role);
  const estActif = (chemin: string) => entreeActive(chemin, location.pathname);

  // Ordinateur : barre du haut en toutes lettres, contenu centré, pied de page.
  if (pc) {
    return (
      <CoqueContext.Provider value={{ notifsNonLues, messagesNonLus }}>
        <div className="min-h-screen flex flex-col" style={{ background: "#F0F4FA" }}>
          <BarrePC messagesNonLus={messagesNonLus} notifsNonLues={notifsNonLues} />
          <main className="flex-1 pb-14">{children ?? <Outlet />}</main>
          <PiedPC />
        </div>
      </CoqueContext.Provider>
    );
  }

  return (
    <CoqueContext.Provider value={{ notifsNonLues, messagesNonLus }}>
      <div className="min-h-screen flex flex-col" style={{ background: "#F0F4FA" }}>
        {/* Barre haute, sauf sur les pages qui ont leur propre en-tête */}
        {!enTetePropre && (
          <header
            className="sticky top-0 z-40 flex items-center justify-between px-4 py-3 shadow-sm"
            // Fond sous la barre d'état (bord à bord, index.css), contenu en dessous.
            style={{ background: "#1E3A5F", paddingTop: "calc(0.75rem + var(--inset-haut))" }}
          >
            <Link to={nav[0].path} className="text-white font-bold tracking-tight" style={{ fontSize: "20px" }}>
              tcheyna
            </Link>

            <div className="flex items-center gap-1">
              <Link
                to="/notifications"
                className="relative p-2 rounded-lg text-white/70 hover:text-white hover:bg-white/10 transition-colors"
                aria-label={`Notifications${notifsNonLues ? ` (${notifsNonLues} non lues)` : ""}`}
              >
                <Bell size={20} />
                {notifsNonLues > 0 && (
                  <span
                    className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] px-1 rounded-full text-white flex items-center justify-center font-bold"
                    style={{ background: "#F97316", fontSize: "10px" }}
                  >
                    {notifsNonLues > 9 ? "9+" : notifsNonLues}
                  </span>
                )}
              </Link>
              <BoutonCompte nom={user.full_name} url={user.avatar_url} taille={32} />
            </div>
          </header>
        )}

        <main className="flex-1" style={{ paddingBottom: "calc(104px + var(--inset-bas))" }}>
          {children ?? <Outlet />}
        </main>

        {/* Navigation basse (refonte) : barre blanche flottante, au-dessus de
            la barre de gestes ; l'action principale en rond orange au centre.
            Icônes seules à l'écran, libellés lus par les lecteurs d'écran. */}
        <div
          className="fixed left-0 right-0 bottom-0 z-30 px-3 pointer-events-none"
          style={{ paddingBottom: "calc(12px + var(--inset-bas))" }}
        >
          <nav
            aria-label="Navigation principale"
            className="pointer-events-auto mx-auto max-w-lg h-[68px] flex items-center bg-white motion-safe:animate-monte"
            style={{ borderRadius: 26, boxShadow: "0 12px 32px rgba(15,32,64,0.16)", animationDelay: "120ms" }}
          >
            {nav.map((item) => {
              const actif = estActif(item.path);
              const badge = item.compteur === "messages" ? messagesNonLus : 0;
              if (item.central) {
                return (
                  <div key={item.path} className="flex-1 flex flex-col items-center">
                    <Link
                      to={item.path}
                      viewTransition={transitionPage()}
                      aria-current={actif ? "page" : undefined}
                      aria-label={item.label}
                      className="bouton-action appui w-[60px] h-[60px] -mt-8 rounded-full flex items-center justify-center"
                      // Actif : anneau bleu nuit autour du rond orange, en plus du point.
                      style={{
                        border: "5px solid #F0F4FA",
                        outline: actif ? "2px solid #0F2040" : "none",
                        outlineOffset: -1,
                      }}
                    >
                      <item.icon size={24} strokeWidth={2.5} aria-hidden="true" />
                    </Link>
                    <span
                      className="w-[5px] h-[5px] mt-1 rounded-full transition-opacity"
                      style={{ background: "#0F2040", opacity: actif ? 1 : 0 }}
                      data-point-actif={actif ? "oui" : "non"}
                      aria-hidden="true"
                    />
                  </div>
                );
              }
              return (
                <Link
                  key={item.path}
                  to={item.path}
                  viewTransition={transitionPage()}
                  aria-current={actif ? "page" : undefined}
                  className="relative flex-1 min-w-0 h-full flex flex-col items-center justify-center gap-1"
                  style={{ color: actif ? "#0F2040" : "#64748B" }}
                >
                  <item.icon size={23} strokeWidth={actif ? 2.4 : 2} aria-hidden="true" />
                  <span
                    className="w-[5px] h-[5px] rounded-full transition-opacity"
                    style={{ background: "#0F2040", opacity: actif ? 1 : 0 }}
                    aria-hidden="true"
                  />
                  <span className="sr-only">{item.label}</span>
                  {badge > 0 && (
                    <span
                      className="absolute min-w-4 h-4 px-1 rounded-full text-white flex items-center justify-center font-extrabold"
                      style={{ top: 10, left: "50%", marginLeft: 4, background: "#C2410C", fontSize: 10 }}
                    >
                      {badge > 9 ? "9+" : badge}
                      <span className="sr-only"> non lus</span>
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>
        </div>
      </div>
    </CoqueContext.Provider>
  );
}
