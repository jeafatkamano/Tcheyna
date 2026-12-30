/**
 * useCompteurs.ts — Messages et notifications non lus, pour les barres de
 * navigation. Rafraîchis à chaque navigation : suffisant sans websocket, et
 * cela évite un sondage permanent.
 */
import { useEffect, useState } from "react";
import { useLocation } from "react-router";

import { messagesAPI, notificationsAPI } from "../api";
import { useAuth } from "../context/AuthContext";

/** `activite` : change quand un message est lu ou envoyé sur place. */
export function useCompteurs(activite = 0) {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const [messagesNonLus, setMessagesNonLus] = useState(0);
  const [notifsNonLues, setNotifsNonLues] = useState(0);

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
  }, [user, pathname, activite]);

  return { messagesNonLus, notifsNonLues };
}
