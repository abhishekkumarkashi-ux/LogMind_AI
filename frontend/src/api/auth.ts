import { z } from "zod";

const profile = z.object({
  id: z.number(),
  full_name: z.string(),
  email: z.string(),
  role: z.enum(["admin", "developer", "viewer"]),
});
export type Profile = z.infer<typeof profile>;

export class SessionExpired extends Error {}

async function request(path: string, body?: object, signal?: AbortSignal) {
  const result = await fetch("/api/v1/auth/" + path, {
    method: body ? "POST" : "GET",
    credentials: "same-origin",
    cache: "no-store",
    signal: signal ?? AbortSignal.timeout(12000),
    headers: body
      ? { "Content-Type": "application/json", "X-LogMind-Request": "1" }
      : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (result.status === 401 && path === "change-password")
    throw new SessionExpired();
  if (result.status === 401 && (path === "me" || path === "logout"))
    return null;
  if (result.status === 204) return null;
  if (!result.headers.get("content-type")?.includes("application/json")) {
    throw new Error(
      "Cannot reach the account service. Check the local server.",
    );
  }
  const data = await result.json();
  if (!result.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Request failed. Try again.",
    );
  return profile.parse(data);
}

export const getProfile = (signal: AbortSignal) =>
  request("me", undefined, signal);
export const submitAccount = (
  path: "login" | "register" | "logout" | "logout-all" | "change-password",
  body: object,
) => request(path, body);
