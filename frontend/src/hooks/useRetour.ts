/**
 * useRetour.ts — Action des flèches retour : page précédente de l'application,
 * ou `repli` quand la page est la première ouverte (lien d'une notification,
 * retour de CinetPay, adresse tapée).
 *
 * La position vient de l'historique (`idx`, tenu par le routeur) et non de
 * `location.key` : après un `replace` (connexion, repli d'une autre flèche), la
 * première page porte une clé ordinaire et `navigate(-1)` n'aurait aucun effet,
 * ou sortirait du site.
 */
import { useLocation, useNavigate } from "react-router";

export function useRetour(repli: string): () => void {
  const navigate = useNavigate();
  const { key } = useLocation();
  return () => {
    const position = (window.history.state as { idx?: number } | null)?.idx;
    const premiere = typeof position === "number" ? position === 0 : key === "default";
    if (premiere) navigate(repli, { replace: true });
    else navigate(-1);
  };
}
