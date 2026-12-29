import { useSyncExternalStore } from "react";
import { useNavigate } from "react-router-dom";
import { session } from "../api";
import { Landing } from "./Landing";

export function Home() {
  const navigate = useNavigate();
  const me = useSyncExternalStore(session.subscribe, session.get);
  return (
    <Landing
      navigate={navigate}
      signedIn={!!me}
      lab={import.meta.env.VITE_PHASE10_LAB === "true"}
      officer={import.meta.env.VITE_OFFICER_URL}
    />
  );
}
