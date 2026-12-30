/**
 * ParametresPage.tsx — « Paramètres », ouverte par l'avatar et par l'onglet
 * Profil. Remplace le menu latéral, qui donnait à l'application l'allure d'un
 * site : une page de réglages en groupes de lignes, comme dans une application
 * de téléphone.
 *
 * Tout ce que le menu donnait est ici : profil, favoris, paiements,
 * déconnexion ; plus le mot de passe et les pages légales, qui étaient en bas
 * des pages de profil.
 */
import {
  Bell,
  ChevronRight,
  FileText,
  Heart,
  KeyRound,
  LogOut,
  Mail,
  Phone,
  Receipt,
  Scale,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";

import { Avatar } from "../components/Avatar";
import { BadgeVerification } from "../components/BadgeVerification";
import { ChangementMotDePasse } from "../components/ChangementMotDePasse";
import { useCoque } from "../components/coque";
import { BoutonRetour, EnTetePage } from "../components/EnTetePage";
import { FeuilleBas } from "../components/FeuilleBas";
import { useAuth } from "../context/AuthContext";
import { transitionPage } from "../lib/transitions";

const LIBELLES_ROLE = {
  tenant: "Locataire",
  landlord: "Propriétaire",
  agency: "Agence",
  admin: "Administrateur",
} as const;

/** Groupe de lignes sur une carte blanche, avec son titre au-dessus. */
function Groupe({ titre, delai, children }: { titre: string; delai: number; children: ReactNode }) {
  return (
    <section className="motion-safe:animate-monte" style={{ animationDelay: `${delai}ms` }}>
      <h2 className="m-0 mb-2 px-1 font-bold" style={{ fontSize: 13, color: "#475569" }}>
        {titre}
      </h2>
      <div
        className="bg-white overflow-hidden divide-y divide-slate-100"
        style={{ borderRadius: 20, boxShadow: "var(--ombre-douce)" }}
      >
        {children}
      </div>
    </section>
  );
}

function ContenuLigne({
  icone: Icone,
  label,
  valeur,
  badge = 0,
  fleche = true,
}: {
  icone: LucideIcon;
  label: string;
  valeur?: string;
  badge?: number;
  fleche?: boolean;
}) {
  return (
    <>
      <span
        className="w-9 h-9 shrink-0 rounded-[11px] flex items-center justify-center"
        style={{ background: "var(--orange-pale)" }}
      >
        <Icone size={18} color="#C2410C" aria-hidden="true" />
      </span>
      <span className="grow min-w-0 text-left">
        <span className="block font-semibold truncate" style={{ fontSize: 15, color: "#1E293B" }}>
          {label}
        </span>
        {valeur && (
          <span className="block truncate" style={{ fontSize: 13, color: "#475569" }}>
            {valeur}
          </span>
        )}
      </span>
      {badge > 0 && (
        <span
          className="min-w-5 h-5 px-1.5 shrink-0 rounded-full text-white font-bold flex items-center justify-center"
          style={{ background: "#C2410C", fontSize: 11 }}
        >
          {badge > 9 ? "9+" : badge}
          <span className="sr-only"> non lues</span>
        </span>
      )}
      {fleche && <ChevronRight size={18} color="#94A3B8" className="shrink-0" aria-hidden="true" />}
    </>
  );
}

const LIGNE = "w-full min-h-[60px] flex items-center gap-3 px-4 py-2.5 no-underline";

function LigneLien({
  to,
  ...contenu
}: {
  to: string;
  icone: LucideIcon;
  label: string;
  valeur?: string;
  badge?: number;
}) {
  return (
    <Link
      to={to}
      viewTransition={transitionPage()}
      className={`${LIGNE} transition-colors hover:bg-slate-50 active:bg-slate-50`}
    >
      <ContenuLigne {...contenu} />
    </Link>
  );
}

function LigneInfo(contenu: { icone: LucideIcon; label: string; valeur: string }) {
  return (
    <div className={LIGNE}>
      <ContenuLigne {...contenu} fleche={false} />
    </div>
  );
}

export function ParametresPage() {
  const navigate = useNavigate();
  const { user, deconnecter } = useAuth();
  const { notifsNonLues } = useCoque();
  const [confirmation, setConfirmation] = useState(false);

  if (!user) return null; // RequireAuth s'occupe de la redirection

  const estLocataire = user.role === "tenant";
  const estAdmin = user.role === "admin";

  const identite = (
    <>
      <Avatar nom={user.full_name} url={user.avatar_url} taille={56} forme="rond" fond="#C2410C" />
      <span className="grow min-w-0">
        <span className="block font-extrabold line-clamp-2 leading-snug" style={{ fontSize: 17, color: "#1E293B" }}>
          {user.full_name}
        </span>
        <span className="block" style={{ fontSize: 13, color: "#475569" }}>
          {LIBELLES_ROLE[user.role]}
          {!estAdmin && (estLocataire ? " · Voir mon dossier" : " · Modifier mon profil")}
        </span>
        {!estAdmin && (
          <span className="block mt-1.5">
            <BadgeVerification level={user.trust_level} size="sm" />
          </span>
        )}
      </span>
    </>
  );
  const styleCarte = { borderRadius: 22, padding: 16, boxShadow: "0 12px 28px rgba(15,32,64,0.14)" };

  return (
    <div className="pb-6">
      <EnTetePage arrondi chevauchement={48} titre="Paramètres" />

      <div
        className="pc-page px-5 flex flex-col gap-5 lg:grid lg:grid-cols-[360px_minmax(0,1fr)] lg:grid-rows-[auto_1fr] lg:gap-6 lg:items-start"
        style={{ marginTop: -48 }}
      >
        {/* Identité : ouvre le profil à compléter ou à modifier */}
        {estAdmin ? (
          <div className="flex items-center gap-3.5 bg-white" style={styleCarte}>
            {identite}
          </div>
        ) : (
          <Link
            to={estLocataire ? "/tenant/profile" : "/owner/profile"}
            viewTransition={transitionPage()}
            className="appui flex items-center gap-3.5 bg-white no-underline"
            style={styleCarte}
          >
            {identite}
            <ChevronRight size={20} color="#94A3B8" className="shrink-0" aria-hidden="true" />
          </Link>
        )}

        {/* Ordinateur : réglages à droite, identité et déconnexion à gauche */}
        <div className="flex flex-col gap-5 lg:col-start-2 lg:row-start-1 lg:row-span-2 lg:pt-[76px]">
          <Groupe titre="Activité" delai={60}>
            {estLocataire && <LigneLien to="/tenant/favoris" icone={Heart} label="Mes favoris" />}
            {!estAdmin && (
              <LigneLien to="/paiements" icone={Receipt} label="Mes paiements" valeur="Historique et reçus" />
            )}
            <LigneLien to="/notifications" icone={Bell} label="Notifications" badge={notifsNonLues} />
          </Groupe>

          <Groupe titre="Compte et sécurité" delai={110}>
            <LigneInfo icone={Mail} label="Adresse e-mail" valeur={user.email ?? "Non renseignée"} />
            <LigneInfo
              icone={Phone}
              label="Téléphone"
              valeur={
                user.phone ? `${user.phone} · ${user.phone_verified ? "vérifié" : "non vérifié"}` : "Non renseigné"
              }
            />
            <LigneLien to="/parametres/mot-de-passe" icone={KeyRound} label="Changer mon mot de passe" />
          </Groupe>

          <Groupe titre="Informations légales" delai={160}>
            <LigneLien to="/legal/cgu" icone={FileText} label="Conditions générales" />
            <LigneLien to="/legal/confidentialite" icone={ShieldCheck} label="Confidentialité" />
            <LigneLien to="/legal/mentions" icone={Scale} label="Mentions légales" />
          </Groupe>
        </div>

        <button
          type="button"
          onClick={() => setConfirmation(true)}
          className="appui h-14 bg-white flex items-center justify-center gap-2 font-bold"
          style={{ borderRadius: 20, boxShadow: "var(--ombre-douce)", fontSize: 15, color: "#B91C1C" }}
        >
          <LogOut size={18} aria-hidden="true" />
          Se déconnecter
        </button>
      </div>

      {confirmation && (
        <FeuilleBas
          titre="Se déconnecter ?"
          onFermer={() => setConfirmation(false)}
          pied={
            <div className="flex gap-3">
              <button
                type="button"
                onClick={() => setConfirmation(false)}
                className="appui flex-1 h-[54px] rounded-2xl font-bold"
                style={{ background: "#F0F4FA", color: "#334155" }}
              >
                Annuler
              </button>
              <button
                type="button"
                onClick={() => {
                  deconnecter();
                  navigate("/");
                }}
                className="appui flex-1 h-[54px] rounded-2xl font-bold text-white"
                style={{ background: "#B91C1C" }}
              >
                Me déconnecter
              </button>
            </div>
          }
        >
          {/* Révocation de toutes les sessions côté serveur ; hors ligne, seul cet
              appareil est déconnecté (AuthContext). */}
          <p className="m-0" style={{ fontSize: 14, lineHeight: 1.55, color: "#475569" }}>
            Avec une connexion internet, vos autres appareils seront aussi déconnectés. Votre compte et vos échanges
            sont conservés.
          </p>
        </FeuilleBas>
      )}
    </div>
  );
}

/** Sous-page « Mot de passe ». */
export function MotDePassePage() {
  return (
    <div className="pb-6">
      <EnTetePage arrondi etroit gauche={<BoutonRetour repli="/parametres" />} titre="Mot de passe" />
      <div className="pc-etroit px-5 pt-5 lg:pt-8">
        <div
          className="bg-white lg:max-w-lg"
          style={{ borderRadius: 20, padding: 18, boxShadow: "var(--ombre-douce)" }}
        >
          <ChangementMotDePasse />
        </div>
      </div>
    </div>
  );
}
