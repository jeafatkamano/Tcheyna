import { Heart } from "lucide-react";

import { favorisAPI, type Listing } from "../../api";
import { BoutonRetour, EnTetePage } from "../../components/EnTetePage";
import { Erreur, ListeVide, SqueletteCartes } from "../../components/Etats";
import { ListingCard } from "../../components/ListingCard";
import { useApi } from "../../hooks/useApi";
import { useGrandEcran } from "../../hooks/useGrandEcran";

export function FavorisPage() {
  const pc = useGrandEcran();
  const favoris = useApi(() => favorisAPI.liste(), []);

  async function retirer(listing: Listing) {
    // Retrait immédiat de la liste : c'est l'effet attendu sur cette page.
    favoris.muter((p) => ({
      ...p,
      listings: p.listings.filter((l) => l.id !== listing.id),
      total: p.total - 1,
    }));
    try {
      await favorisAPI.retirer(listing.id);
    } catch {
      void favoris.recharger();
    }
  }

  return (
    <div className="pb-8">
      <EnTetePage arrondi gauche={<BoutonRetour repli="/parametres" />} titre="Mes favoris">
        <p className="m-0" style={{ fontSize: 14, color: "rgba(255,255,255,0.8)" }}>
          {favoris.data ? `${favoris.data.total} annonce${favoris.data.total > 1 ? "s" : ""} sauvegardée${favoris.data.total > 1 ? "s" : ""}` : "Vos annonces sauvegardées"}
        </p>
      </EnTetePage>

      <div className={`pc-page px-4 pt-5 lg:pt-8 ${pc && favoris.data?.listings.length ? "grid grid-cols-3 xl:grid-cols-4 gap-5" : "space-y-4"}`}>
        {favoris.chargement ? (
          <SqueletteCartes nombre={2} />
        ) : favoris.erreur ? (
          <Erreur message={favoris.erreur} onReessayer={favoris.recharger} />
        ) : !favoris.data?.listings.length ? (
          <ListeVide
            titre="Aucun favori"
            description="Touchez le cœur sur une annonce pour la retrouver ici."
            icone={<Heart size={26} style={{ color: "#94A3B8" }} />}
            action={{ label: "Parcourir les annonces", to: "/tenant/listings" }}
          />
        ) : (
          favoris.data.listings.map((listing) => (
            <ListingCard key={listing.id} listing={listing} onToggleFavori={retirer} compacte={pc} grille={pc} />
          ))
        )}
      </div>
    </div>
  );
}
