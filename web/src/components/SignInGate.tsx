import { Button, FormControl, Input, Stack, Typography } from "@adsk/weave-shadcn";
import { useState, type FormEvent } from "react";
import { signIn } from "@/api/client";
import { APP_NAME } from "@/brand";

/** Shown only when the server requires a token and this browser has no session yet. */
export default function SignInGate({ onSignedIn }: { onSignedIn: () => void }) {
  const [token, setToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const ok = await signIn(token);
    setBusy(false);
    if (ok) onSignedIn();
    else setError("That token was not accepted. Copy it again from the terminal running the server.");
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center p-6">
      <form onSubmit={(e) => void submit(e)}>
        <Stack gap="md">
          <Typography variant="headline">{APP_NAME}</Typography>
          <Typography variant="body">
            This server needs an API token. It was printed in the terminal where you ran{" "}
            <code>apiripple serve</code>.
          </Typography>
          <FormControl label="API token" htmlFor="api-token" error={error !== null} errorText={error ?? undefined}>
            <Input
              id="api-token"
              type="password"
              autoComplete="off"
              autoFocus
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
          </FormControl>
          <Button type="submit" disabled={busy || token.trim() === ""}>
            Sign in
          </Button>
        </Stack>
      </form>
    </main>
  );
}
