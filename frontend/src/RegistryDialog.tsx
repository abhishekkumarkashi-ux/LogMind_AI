import { useEffect, useRef, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Copy, X } from "lucide-react";
import {
  request,
  type Application,
  type Service,
  type Key,
} from "./api/applications";

export type Action =
  | { kind: "application"; item?: Application }
  | { kind: "service"; item?: Service }
  | { kind: "generate" }
  | { kind: "rotate" | "revoke"; item: Key }
  | { kind: "delete app"; item: Application }
  | { kind: "delete service"; item: Service };

function Field({
  name,
  title,
  value = "",
  max = 100,
  optional = false,
}: {
  name: string;
  title: string;
  value?: string;
  max?: number;
  optional?: boolean;
}) {
  return (
    <div>
      <label htmlFor={name}>{title}</label>
      <input
        name={name}
        id={name}
        maxLength={max}
        required={!optional}
        defaultValue={value}
        pattern={optional ? undefined : ".*\\S.*"}
      />
    </div>
  );
}

function Fields({ action }: { action: Action }) {
  if (action.kind === "application")
    return (
      <>
        <Field name="name" title="Application name" value={action.item?.name} />
        <Field
          name="environment"
          title="Environment"
          value={action.item?.environment ?? "development"}
        />
        <div className="pair">
          <Field
            name="language"
            title="Language"
            value={action.item?.language}
            max={80}
            optional
          />
          <Field
            name="framework"
            title="Framework"
            value={action.item?.framework}
            max={80}
            optional
          />
        </div>
        <Field
          name="description"
          title="Description"
          value={action.item?.description}
          max={500}
          optional
        />
      </>
    );
  if (action.kind === "service")
    return (
      <>
        <Field
          name="service_name"
          title="Service name"
          value={action.item?.service_name}
        />
        <Field
          name="service_type"
          title="Service type"
          value={action.item?.service_type ?? "backend"}
        />
        <Field
          name="version"
          title="Version"
          max={80}
          value={action.item?.version}
          optional
        />
      </>
    );
  if (action.kind === "generate" || action.kind === "rotate")
    return (
      <>
        {action.kind === "generate" ? (
          <Field name="key_name" title="Key name" />
        ) : (
          <p>
            The current key for {action.item.key_name} will stop working
            immediately. Update your client with the replacement.
          </p>
        )}
        <div>
          <label htmlFor="days">Lifetime in days (1–365)</label>
          <input
            required
            type="number"
            id="days"
            name="expires_in_days"
            min={1}
            max={365}
            defaultValue={90}
          />
        </div>
      </>
    );
  if (action.kind === "revoke")
    return (
      <p>
        Revoke {action.item.key_name} ({action.item.key_prefix}…)? Clients using
        this key will lose access immediately.
      </p>
    );
  if (action.kind === "delete service")
    return (
      <p>
        Delete {action.item.service_name}? Future heartbeats for this service
        will be rejected.
      </p>
    );
  if (action.kind === "delete app")
    return (
      <p>
        Permanently delete {action.item.name}, all its logs, services and API
        keys? This cannot be undone.
      </p>
    );
}

function operation(action: Action, path: string) {
  switch (action.kind) {
    case "application":
      return action.item
        ? ["Edit application", path, "PATCH", "Save changes"]
        : ["Register application", "", "POST", "Register"];
    case "service":
      return action.item
        ? [
            "Edit service",
            path + "/services/" + action.item.id,
            "PATCH",
            "Save changes",
          ]
        : ["Add service", path + "/services", "POST", "Add service"];
    case "generate":
      return ["Generate API key", path + "/keys", "POST", "Generate key"];
    case "rotate":
      return [
        "Rotate API key",
        path + "/keys/" + action.item.id + "/rotate",
        "POST",
        "Rotate key",
      ];
    case "revoke":
      return [
        "Revoke API key",
        path + "/keys/" + action.item.id,
        "DELETE",
        "Revoke key",
      ];
    case "delete app":
      return ["Delete application", path, "DELETE", "Delete application"];
    case "delete service":
      return [
        "Delete service",
        path + "/services/" + action.item.id,
        "DELETE",
        "Delete service",
      ];
  }
}

export default function RegistryDialog({
  action,
  path,
  close,
}: {
  action: Action;
  path: string;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [secret, setSecret] = useState("");
  const [revealed, setRevealed] = useState(false);
  useEffect(() => {
    if (!revealed) return;
    const hide = () => setRevealed(false);
    const timer = window.setTimeout(hide, 30000);
    window.addEventListener("blur", hide);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("blur", hide);
    };
  }, [revealed]);
  const [copied, setCopied] = useState(false);
  const cache = useQueryClient();
  const navigate = useNavigate();
  const [title, target, method, button] = operation(action, path);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    setError("");
    setBusy(true);
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    const data = fields.expires_in_days
      ? { ...fields, expires_in_days: Number(fields.expires_in_days) }
      : fields;
    try {
      // Keep issued credentials out of the shared query and mutation caches.
      const result = await request<
        { id: number; api_key?: string } | undefined
      >(target, method, method === "DELETE" ? undefined : data);
      if (action.kind === "delete app")
        navigate("/applications", { replace: true });
      if (action.kind === "application" && !action.item && result)
        navigate("/applications/" + result.id);
      void cache.invalidateQueries({
        queryKey: ["registry"],
        refetchType: action.kind === "delete app" ? "none" : "active",
      });
      if (result?.api_key) setSecret(result.api_key);
      else close();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed.");
    } finally {
      setBusy(false);
    }
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(secret);
      setCopied(true);
      setError("");
    } catch {
      setError("Clipboard unavailable. Select and copy the key manually.");
    }
  }
  return (
    <dialog
      ref={dialog}
      className="reg-modal card"
      aria-labelledby="reg-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy && !secret) close();
      }}
    >
      <h2 id="reg-title">
        {secret ? "Save your API key" : title}
        {!secret && (
          <button aria-label="Close" disabled={busy} onClick={close}>
            <X />
          </button>
        )}
      </h2>
      {secret ? (
        <div className="issued">
          <p>Shown once. Save this key in a secret manager before closing.</p>
          <code data-testid="issued-key">{revealed ? secret : "••••••••••••"}</code>
          <button className="quiet" onClick={() => setRevealed(!revealed)}>
            {revealed ? "Hide key" : "Show key"}
          </button>
          <div className="actions">
            <button className="quiet" onClick={copy}>
              <Copy size={15} />
              {copied ? "Copied" : "Copy key"}
            </button>
            <button className="refresh" onClick={close}>
              Done
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={submit}>
          <Fields action={action} />
          <div className="actions">
            <button
              type="button"
              className="quiet"
              disabled={busy}
              onClick={close}
            >
              Cancel
            </button>
            <button
              className={method === "DELETE" ? "refresh danger" : "refresh"}
              disabled={busy}
            >
              {busy ? "Saving…" : button}
            </button>
          </div>
        </form>
      )}
      {error && (
        <p className="bad problem" role="alert">
          {error}
        </p>
      )}
    </dialog>
  );
}
