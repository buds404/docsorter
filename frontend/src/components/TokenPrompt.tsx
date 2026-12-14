import { KeyRound } from "lucide-react";
import { useState } from "react";

import { setApiToken } from "../lib/api";
import { Button, Input } from "./ui";

/** Shown when the server requires an API token (DOCUFLOW_API_TOKEN). */
export function TokenPrompt({ onSaved }: { onSaved: () => void }) {
  const [token, setToken] = useState("");
  return (
    <div className="grid min-h-screen place-items-center bg-canvas p-6">
      <form
        className="w-full max-w-sm rounded-xl bg-surface p-6 shadow-card"
        onSubmit={(event) => {
          event.preventDefault();
          setApiToken(token.trim());
          onSaved();
        }}
      >
        <div className="mb-4 flex size-9 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
          <KeyRound className="size-4" />
        </div>
        <h1 className="text-[16px] font-semibold">Sign in to DocuFlow AI</h1>
        <p className="mt-1 mb-4 text-[13px] text-ink-3">
          This server is protected with an access token. Ask your administrator for it. It is kept
          only for this browser tab.
        </p>
        <Input
          type="password"
          autoFocus
          autoComplete="off"
          placeholder="Access token"
          value={token}
          onChange={(e) => setToken(e.target.value)}
        />
        <Button type="submit" variant="primary" className="mt-3 w-full" disabled={!token.trim()}>
          Continue
        </Button>
      </form>
    </div>
  );
}
