/**
 * MessagesPage.tsx — Messagerie selon l'écran (/messages et /messages/:matchId,
 * une seule route : la page n'est pas remontée quand on ouvre une discussion).
 *
 * Téléphone : la liste, puis la discussion en plein écran. Ordinateur : les
 * deux côte à côte, sous la barre du haut ; la liste reste en place, défilement
 * et pages suivantes compris, et se met à jour quand une discussion est lue ou
 * reçoit un message.
 */
import { MessagesSquare } from "lucide-react";
import { useCallback, useState } from "react";
import { useParams } from "react-router";

import { BarreSite } from "../../components/BarrePC";
import { Layout } from "../../components/Layout";
import { useGrandEcran } from "../../hooks/useGrandEcran";
import { ConversationPage } from "./ConversationPage";
import { MessagesList } from "./MessagesList";

function AucuneDiscussion() {
  return (
    <div
      className="h-full flex flex-col items-center justify-center gap-3 text-center"
      style={{ background: "#F8FAFC" }}
    >
      <span
        className="w-16 h-16 rounded-2xl flex items-center justify-center"
        style={{ background: "var(--orange-pale)" }}
      >
        <MessagesSquare size={28} color="#C2410C" aria-hidden="true" />
      </span>
      <p className="m-0 font-bold" style={{ fontSize: 17, color: "#1E293B" }}>
        Choisissez une discussion
      </p>
      <p className="m-0" style={{ fontSize: 14, color: "#475569" }}>
        Elle s'ouvre ici, à côté de la liste.
      </p>
    </div>
  );
}

export function MessagesPage() {
  const { matchId } = useParams<{ matchId: string }>();
  const pc = useGrandEcran();
  // Avance à chaque lecture ou message : la liste et les compteurs se rechargent.
  const [activite, setActivite] = useState(0);
  const signalerActivite = useCallback(() => setActivite((n) => n + 1), []);

  if (!pc && !matchId) {
    return (
      <Layout>
        <MessagesList />
      </Layout>
    );
  }

  // Mêmes éléments, aux mêmes places, sur téléphone et sur ordinateur : tourner
  // une tablette ou redimensionner la fenêtre garde le brouillon en cours.
  return (
    <div className={pc ? "h-dvh flex flex-col" : undefined} style={{ background: "#F0F4FA" }}>
      {pc && <BarreSite activite={activite} />}
      <main className={pc ? "pc-page grow min-h-0 py-6" : undefined}>
        <div
          className={pc ? "h-full grid grid-cols-[380px_minmax(0,1fr)] overflow-hidden bg-white" : undefined}
          style={pc ? { borderRadius: 24, boxShadow: "var(--ombre-douce)", border: "1px solid #E2E8F0" } : undefined}
        >
          {pc && (
            <div className="min-h-0 overflow-y-auto" style={{ borderRight: "1px solid #E2E8F0" }}>
              <MessagesList volet actif={matchId} activite={activite} />
            </div>
          )}
          <div className={pc ? "min-h-0 min-w-0" : undefined}>
            {matchId ? (
              // Clé : un brouillon ne passe jamais d'une discussion à l'autre.
              <ConversationPage key={matchId} volet={pc} onActivite={signalerActivite} />
            ) : (
              <AucuneDiscussion />
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
