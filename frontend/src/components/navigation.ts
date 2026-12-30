/**
 * navigation.ts — Entrées de navigation de chaque espace, communes à la barre
 * du bas (téléphone) et à la barre du haut (ordinateur).
 */
import { Building2, Home, MessageSquare, Search, Shield, User as UserIcon, Users, type LucideIcon } from "lucide-react";

import type { Role } from "../api";

export interface EntreeNav {
  path: string;
  icon: LucideIcon;
  label: string;
  /** Action principale de l'espace : bouton rond orange de la barre du bas. */
  central?: boolean;
  compteur?: "messages";
}

const NAV_LOCATAIRE: EntreeNav[] = [
  { path: "/tenant/dashboard", icon: Home, label: "Accueil" },
  { path: "/tenant/matches", icon: Users, label: "Candidatures" },
  { path: "/tenant/listings", icon: Search, label: "Annonces", central: true },
  { path: "/messages", icon: MessageSquare, label: "Messages", compteur: "messages" },
  { path: "/parametres", icon: UserIcon, label: "Profil" },
];

const NAV_PROPRIETAIRE: EntreeNav[] = [
  { path: "/owner/dashboard", icon: Home, label: "Accueil" },
  { path: "/owner/matches", icon: Users, label: "Candidats" },
  { path: "/owner/listings", icon: Building2, label: "Mes biens", central: true },
  { path: "/messages", icon: MessageSquare, label: "Messages", compteur: "messages" },
  { path: "/parametres", icon: UserIcon, label: "Profil" },
];

const NAV_ADMIN: EntreeNav[] = [
  { path: "/admin", icon: Shield, label: "Vérification" },
  { path: "/admin/users", icon: Users, label: "Utilisateurs" },
  { path: "/messages", icon: MessageSquare, label: "Messages", compteur: "messages" },
];

export function navigationDuRole(role: Role): EntreeNav[] {
  if (role === "admin") return NAV_ADMIN;
  return role === "tenant" ? NAV_LOCATAIRE : NAV_PROPRIETAIRE;
}

/** Pages ouvertes depuis Paramètres : l'entrée Profil y reste active. */
const PAGES_DU_COMPTE = ["/parametres", "/tenant/profile", "/owner/profile", "/tenant/favoris", "/paiements"];

export function entreeActive(chemin: string, pathname: string): boolean {
  if (chemin === "/admin") return pathname === chemin;
  if (chemin === "/parametres") return PAGES_DU_COMPTE.some((p) => pathname.startsWith(p));
  return pathname.startsWith(chemin);
}
