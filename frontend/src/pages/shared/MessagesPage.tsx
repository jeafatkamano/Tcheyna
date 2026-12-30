/**
 * MessagesPage.tsx — Messagerie selon l'écran.
 *
 * Téléphone : la liste, puis la discussion en plein écran. Ordinateur : les
 * deux côte à côte, sous la barre du haut ; la liste reste en place quand on
 * change de discussion.
 */
import { MessagesSquare } from "lucide-react";
import type { ReactNode } from "react";
import { useParams } from "react-router";

import { BarreSite } from "../../components/BarrePC";
import { useGrandEcran } from "../../hooks/useGrandEcran";
import { ConversationPage } from "./ConversationPage";
import { MessagesList } from "./MessagesList";

/** Hauteur de la fenêtre moins la barre du haut (72 px et son filet). */
const HAUTEUR = "calc(100dvh - 73px - var(--inset-haut))";

function DeuxVolets({ actif, children }: { actif?: string; children: ReactNode }) {
  return (
    <div className="pc-page py-6" style={{ height: HAUTEUR }}>
      <div
        className="h-full grid grid-cols-[380px_minmax(0,1fr)] overflow-hidden bg-white"
        style={{ borderRadius: 24, boxShadow: "var(--ombre-douce)", border: "1px solid #E2E8F0" }}
      >
        <div className="min-h-0 overflow-y-auto" style={{ borderRight: "1px solid #E2E8F0" }}>
          <MessagesList volet actif={actif} />
        </div>
        <div className="min-h-0 min-w-0">{children}</div>
      </div>
    </div>
  );
}

/** /messages */
export function MessagesPage() {
  if (!useGrandEcran()) return <MessagesList />;
  return (
    <DeuxVolets>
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
    </DeuxVolets>
  );
}

/** /messages/:matchId */
export function DiscussionPage() {
  const { matchId } = useParams<{ matchId: string }>();
  const pc = useGrandEcran();
  if (!pc) return <ConversationPage />;
  return (
    <div className="h-dvh flex flex-col" style={{ background: "#F0F4FA" }}>
      <BarreSite />
      <main>
        <DeuxVolets actif={matchId}>
          {/* Clé : un brouillon ne passe jamais d'une discussion à l'autre. */}
          <ConversationPage key={matchId} volet />
        </DeuxVolets>
      </main>
    </div>
  );
}
