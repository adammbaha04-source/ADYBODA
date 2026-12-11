import { useEffect, useRef } from "react";

// Sawa na api.ts: cast inazuia kosa la TS2339 wakati wa `tsc --noEmit`
const GOOGLE_CLIENT_ID =
  (import.meta as unknown as { env?: { VITE_GOOGLE_CLIENT_ID?: string } }).env
    ?.VITE_GOOGLE_CLIENT_ID;

type Props = { onCredential: (idToken: string) => void };

export default function GoogleSignInButton({ onCredential }: Props) {
  const btnRef = useRef<HTMLDivElement>(null);
  // Callback kwenye ref ili useEffect isiendeshe kila render
  const cbRef = useRef(onCredential);
  cbRef.current = onCredential;

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) {
      console.error("VITE_GOOGLE_CLIENT_ID haijawekwa kwenye Cloudflare Pages");
      return;
    }

    let timer: number | undefined;
    let initialized = false;

    const init = () => {
      const google = (window as any).google;
      if (!google?.accounts || !btnRef.current) {
        timer = window.setTimeout(init, 200);
        return;
      }
      if (initialized) return;
      initialized = true;

      google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: (res: { credential: string }) => cbRef.current(res.credential),
      });
      google.accounts.id.renderButton(btnRef.current, {
        theme: "outline",
        size: "large",
        text: "signin_with",
        width: 300,
      });
    };

    init();
    return () => {
      if (timer) window.clearTimeout(timer);
    };
  }, []);

  return <div ref={btnRef} className="lg-google" />;
}
