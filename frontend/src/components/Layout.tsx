/**
 * Layout.tsx — Coque de l'application connectée : barre haute, menu latéral et
 * navigation basse. La navigation dépend du rôle réel de l'utilisateur.
 */
import {
  Bell,
  Building2,
  ChevronRight,
  Heart,
  Home,
  LogOut,
  Menu,
  MessageSquare,
  Receipt,
  Search,
  Settings,
  Shield,
  User as UserIcon,
  Users,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Outlet, useLocation, useMatches, useNavigate } from "react-router";

import { messagesAPI, notificationsAPI } from "../api";
import { useAuth } from "../context/AuthContext";
import { enregistrerFermable } from "../lib/fermables";
import { transitionPage } from "../lib/transitions";
import { Avatar } from "./Avatar";
import { BadgeVerification } from "./BadgeVerification";
import { CoqueContext, type PoigneeRoute } from "./coque";
import { Chargement } from "./Etats";

// `central` : l'action principale de l'espace, en bouton rond orange au
// milieu de la barre du bas (refonte « photos en grand »).
const NAV_LOCATAIRE = [
  { path: "/tenant/dashboard", icon: Home, label: "Accueil" },
  { path: "/tenant/matches", icon: Users, label: "Candidatures" },
  { path: "/tenant/listings", icon: Search, label: "Annonces", central: true },
  { path: "/messages", icon: MessageSquare, label: "Messages", compteur: "messages" as const },
  { path: "/tenant/profile", icon: UserIcon, label: "Profil" },
];

const NAV_PROPRIETAIRE = [
  { path: "/owner/dashboard", icon: Home, label: "Accueil" },
  { path: "/owner/matches", icon: Users, label: "Candidats" },
  { path: "/owner/listings", icon: Building2, label: "Mes biens", central: true },
  { path: "/messages", icon: MessageSquare, label: "Messages", compteur: "messages" as const },
  { path: "/owner/profile", icon: UserIcon, label: "Profil" },
];

const NAV_ADMIN = [
  { path: "/admin", icon: Shield, label: "Vérification" },
  { path: "/admin/users", icon: Users, label: "Utilisateurs" },
  { path: "/messages", icon: MessageSquare, label: "Messages", compteur: "messages" as const },
];

const LIENS_SECONDAIRES_LOCATAIRE = [
  { path: "/tenant/favoris", icon: Heart, label: "Mes favoris" },
  { path: "/paiements", icon: Receipt, label: "Mes paiements" },
];

const LIENS_SECONDAIRES_PROPRIETAIRE = [{ path: "/paiements", icon: Receipt, label: "Mes paiements" }];

export function Layout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, chargement, deconnecter } = useAuth();
  // Le menu est ouvert « sur » une page : changer de page le referme sans
  // effet (l'état est dérivé du chemin au lieu d'être remis à zéro après coup).
  const [menuOuvertSur, setMenuOuvertSur] = useState<string | null>(null);
  const menuOuvert = menuOuvertSur === location.pathname;
  const setMenuOuvert = (ouvert: boolean) => setMenuOuvertSur(ouvert ? location.pathname : null);
  // Page qui dessine son propre en-tête (handle de la route) : pas de barre haute.
  const enTetePropre = useMatches().some((m) => (m.handle as PoigneeRoute | undefined)?.enTetePropre);
  const [messagesNonLus, setMessagesNonLus] = useState(0);

  // Menu ouvert : le bouton retour d'Android le ferme avant de changer de page.
  useEffect(() => {
    if (!menuOuvert) return;
    return enregistrerFermable(() => setMenuOuvertSur(null));
  }, [menuOuvert]);
  const [notifsNonLues, setNotifsNonLues] = useState(0);

  // Les compteurs sont rafraîchis à chaque navigation : suffisant sans
  // websocket, et cela évite un sondage permanent.
  useEffect(() => {
    if (!user) return;
    let vivant = true;
    void messagesAPI
      .nonLus()
      .then((d) => vivant && setMessagesNonLus(d.non_lus))
      .catch(() => undefined);
    void notificationsAPI
      .compteur()
      .then((d) => vivant && setNotifsNonLues(d.non_lues))
      .catch(() => undefined);
    return () => {
      vivant = false;
    };
  }, [user, location.pathname]);

  if (chargement) {
    return (
      <div className="sous-barre-etat min-h-screen flex items-center justify-center" style={{ background: "#F0F4FA" }}>
        <Chargement texte="Chargement de votre espace…" />
      </div>
    );
  }

  if (!user) return null; // RequireAuth s'occupe de la redirection

  const estLocataire = user.role === "tenant";
  const estAdmin = user.role === "admin";
  const nav = estAdmin ? NAV_ADMIN : estLocataire ? NAV_LOCATAIRE : NAV_PROPRIETAIRE;
  const liensSecondaires = estAdmin
    ? []
    : estLocataire
      ? LIENS_SECONDAIRES_LOCATAIRE
      : LIENS_SECONDAIRES_PROPRIETAIRE;

  const libelleRole = {
    tenant: "Locataire",
    landlord: "Propriétaire",
    agency: "Agence",
    admin: "Administrateur",
  }[user.role];

  const estActif = (chemin: string) =>
    chemin === "/admin" ? location.pathname === chemin : location.pathname.startsWith(chemin);

  return (
    <CoqueContext.Provider value={{ ouvrirMenu: () => setMenuOuvert(true), notifsNonLues, messagesNonLus }}>
      <div className="min-h-screen flex flex-col" style={{ background: "#F0F4FA" }}>
        {/* Barre haute, sauf sur les pages qui ont leur propre en-tête */}
        {!enTetePropre && (
          <header
            className="sticky top-0 z-40 flex items-center justify-between px-4 py-3 shadow-sm"
            // Fond sous la barre d'état (bord à bord, index.css), contenu en dessous.
            style={{ background: "#1E3A5F", paddingTop: "calc(0.75rem + var(--inset-haut))" }}
          >
            <div className="flex items-center gap-2">
              <button
                className="p-2 rounded-lg text-white/70 hover:text-white hover:bg-white/10 transition-colors"
                onClick={() => setMenuOuvert(true)}
                aria-label="Ouvrir le menu"
              >
                <Menu size={20} />
              </button>
              <Link to={nav[0].path} className="text-white font-bold tracking-tight" style={{ fontSize: "20px" }}>
                tcheyna
              </Link>
            </div>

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
              <Link
                to={estAdmin ? "/admin" : estLocataire ? "/tenant/profile" : "/owner/profile"}
                className="ml-1"
                aria-label="Mon profil"
              >
                <Avatar nom={user.full_name} url={user.avatar_url} taille={32} forme="rond" surFonce />
              </Link>
            </div>
          </header>
        )}

        {/* Menu latéral */}
        {menuOuvert && (
          <div className="fixed inset-0 z-50 flex">
            <div className="absolute inset-0 bg-black/50" onClick={() => setMenuOuvert(false)} />
            <div
              className="relative w-72 max-w-full h-full flex flex-col shadow-xl"
              style={{
                background: "#1E3A5F",
                paddingTop: "var(--inset-haut)",
                paddingBottom: "var(--inset-bas)",
              }}
            >
              <div className="flex items-center justify-between px-5 py-4 border-b border-white/10">
                <span className="text-white font-bold text-xl tracking-tight">tcheyna</span>
                <button
                  className="p-2 rounded-lg text-white/70 hover:text-white hover:bg-white/10"
                  onClick={() => setMenuOuvert(false)}
                  aria-label="Fermer le menu"
                >
                  <X size={20} />
                </button>
              </div>

              <div className="px-5 py-4 border-b border-white/10">
                <div className="flex items-center gap-3">
                  <Avatar nom={user.full_name} url={user.avatar_url} taille={48} forme="rond" surFonce />
                  <div className="min-w-0">
                    <p className="text-white font-semibold truncate">{user.full_name}</p>
                    <p className="text-white/60 text-sm">{libelleRole}</p>
                  </div>
                </div>
                {!estAdmin && (
                  <div className="mt-3">
                    <BadgeVerification level={user.trust_level} size="sm" />
                  </div>
                )}
              </div>

              <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
                {[...nav, ...liensSecondaires].map((item) => {
                  const actif = estActif(item.path);
                  return (
                    <Link
                      key={item.path}
                      to={item.path}
                      className="flex items-center gap-3 px-4 py-3 rounded-xl transition-colors"
                      style={{
                        background: actif ? "rgba(249,115,22,0.2)" : "transparent",
                        color: actif ? "#F97316" : "rgba(255,255,255,0.7)",
                      }}
                    >
                      <item.icon size={20} />
                      <span className="font-medium">{item.label}</span>
                      {actif && <ChevronRight size={16} className="ml-auto" />}
                    </Link>
                  );
                })}
              </nav>

              <div className="px-3 py-4 border-t border-white/10 space-y-1">
                <Link
                  to={estLocataire ? "/tenant/profile" : "/owner/profile"}
                  className="w-full flex items-center gap-3 px-4 py-3 rounded-xl text-white/70 hover:text-white hover:bg-white/10 transition-colors"
                >
                  <Settings size={20} />
                  <span className="font-medium">Paramètres du compte</span>
                </Link>
                <button
                  onClick={() => {
                    deconnecter();
                    navigate("/");
                  }}
                  className="w-full flex items-center gap-3 px-4 py-3 rounded-xl text-white/70 hover:text-white hover:bg-white/10 transition-colors"
                >
                  <LogOut size={20} />
                  <span className="font-medium">Déconnexion</span>
                </button>
              </div>
            </div>
          </div>
        )}

        <main className="flex-1" style={{ paddingBottom: "calc(104px + var(--inset-bas))" }}>
          <Outlet />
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
              if ("central" in item && item.central) {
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
