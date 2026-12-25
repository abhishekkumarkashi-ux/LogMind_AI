import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import {
  Activity,
  ArrowLeft,
  ArrowUpRight,
  Boxes,
  Code2,
  KeyRound,
  Layers,
  Plus,
  Server,
  Trash2,
} from "lucide-react";
import type { Profile } from "./api/auth";
import {
  useRegistry,
  type Application,
  type Service,
  type Key,
} from "./api/applications";
import RegistryDialog, { type Action } from "./RegistryDialog";
import "./applications.css";
import RecentLogs from "./RecentLogs";

const date = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  dateStyle: "medium",
  timeStyle: "medium",
});
const time = (val: string | null) =>
  val ? date.format(new Date(val)) + " IST" : "Never";
type Props = { user: Profile; open: (a: Action) => void; path: string };

function Status({ value }: { value: string }) {
  return (
    <span className={"state " + value}>
      <i />
      {value}
    </span>
  );
}

function Pager({
  offset,
  set,
  count,
}: {
  offset: number;
  set: (n: number) => void;
  count: number;
}) {
  if (!offset && count < 20) return null;
  return (
    <div className="pager">
      <button disabled={!offset} onClick={() => set(offset - 20)}>
        Previous
      </button>
      Page {1 + offset / 20}
      <button disabled={count < 20} onClick={() => set(offset + 20)}>
        Next
      </button>
    </div>
  );
}

function Failure({ error, retry }: { error: Error; retry: () => void }) {
  return (
    <div className="blank">
      <p role="alert" className="bad">
        {error.message}
      </p>
      <button className="quiet" onClick={retry}>
        Retry
      </button>
    </div>
  );
}

function Directory({ user, open }: Props) {
  const [offset, set] = useState(0);
  const { data, error, refetch } = useRegistry<Application[]>(
    user.id,
    "?offset=" + offset,
  );
  const create = (
    <button className="refresh" onClick={() => open({ kind: "application" })}>
      <Plus size={17} />
      Register application
    </button>
  );
  return (
    <>
      <div className="heading">
        <div>
          <h1>Applications</h1>
          <p>Manage your applications, services and API keys.</p>
        </div>
        {user.role !== "viewer" && !!data?.length && create}
      </div>
      {error ? (
        <Failure error={error} retry={refetch} />
      ) : !data ? (
        <p role="status">Loading applications…</p>
      ) : !data.length ? (
        <section className="card blank">
          <div className="glyph">
            <Layers />
          </div>
          <h3>{offset ? "No more applications" : "No applications yet"}</h3>
          {!offset && user.role !== "viewer" && (
            <>
              <p>Register an application to connect your first service.</p>
              {create}
            </>
          )}
        </section>
      ) : (
        <div className="app-grid">
          {data.map((item) => (
            <Link
              key={item.id}
              to={"/applications/" + item.id}
              className="card app-tile"
            >
              <div className="row">
                <span className="app-icon">
                  <Boxes />
                </span>
                <Status value={item.status} />
              </div>
              <h3>
                {item.name}
                <ArrowUpRight size={17} />
              </h3>
              <p>
                {[item.environment, item.language, item.framework]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              <div className="last">
                <Activity size={15} />
                Last heartbeat <span>{time(item.last_seen_at)}</span>
              </div>
            </Link>
          ))}
        </div>
      )}
      {data && <Pager offset={offset} set={set} count={data.length} />}
    </>
  );
}

function Services({ path, user, open }: Props) {
  const [offset, set] = useState(0);
  const { data, error, refetch } = useRegistry<Service[]>(
    user.id,
    path + "/services?offset=" + offset,
  );
  const edit = user.role !== "viewer";
  return (
    <section className="card collection">
      <h2>
        <Server />
        Services
        {edit && (
          <button className="quiet" onClick={() => open({ kind: "service" })}>
            <Plus />
            Add service
          </button>
        )}
      </h2>
      {error ? (
        <Failure error={error} retry={refetch} />
      ) : !data ? (
        <p>Loading services…</p>
      ) : !data.length ? (
        <p>
          {offset
            ? "End of list."
            : "No registered services. Service heartbeats require an exact name match."}
        </p>
      ) : (
        data.map((item) => (
          <div className="record" key={item.id}>
            <div>
              <strong>{item.service_name}</strong>
              <p>
                {item.service_type} {item.version}
              </p>
            </div>
            <div>
              <Status value={item.status} />
              <p>Last seen · {time(item.last_seen_at)}</p>
            </div>
            {edit && (
              <div className="actions">
                <button onClick={() => open({ kind: "service", item })}>
                  Edit
                </button>
                <button
                  className="warn"
                  onClick={() => open({ kind: "delete service", item })}
                >
                  Delete
                </button>
              </div>
            )}
          </div>
        ))
      )}
      {data && <Pager offset={offset} set={set} count={data.length} />}
    </section>
  );
}

function Keys({ path, user, open }: Props) {
  const [offset, set] = useState(0);
  const { data, error, refetch } = useRegistry<Key[]>(
    user.id,
    path + "/keys?offset=" + offset,
  );
  const edit = user.role !== "viewer";
  return (
    <section className="card collection">
      <h2>
        <KeyRound />
        API keys
        {edit && (
          <button className="quiet" onClick={() => open({ kind: "generate" })}>
            <Plus />
            Generate API key
          </button>
        )}
      </h2>
      {error ? (
        <Failure error={error} retry={refetch} />
      ) : !data ? (
        <p>Loading API keys…</p>
      ) : !data.length ? (
        <p>
          {offset
            ? "End of list."
            : "No API keys yet. Generate one to send logs and heartbeats."}
        </p>
      ) : (
        data.map((item) => (
          <div className="record" key={item.id}>
            <div>
              <strong>{item.key_name}</strong>
              <p>
                <code>{item.key_prefix}…</code>
              </p>
              <p>Last used · {time(item.last_used_at)}</p>
            </div>
            <div>
              <Status value={item.status} />
              <p>Expires · {time(item.expires_at)}</p>
            </div>
            {edit && item.status === "active" && (
              <div className="actions">
                <button onClick={() => open({ kind: "rotate", item })}>
                  Rotate
                </button>
                <button
                  className="warn"
                  onClick={() => open({ kind: "revoke", item })}
                >
                  Revoke
                </button>
              </div>
            )}
          </div>
        ))
      )}
      {data && <Pager offset={offset} set={set} count={data.length} />}
    </section>
  );
}

function Details(props: Props) {
  const { user, path, open } = props;
  const cache = useQueryClient();
  const {
    data: item,
    error,
    refetch,
  } = useRegistry<Application>(user.id, path);
  if (error) return <Failure error={error} retry={refetch} />;
  if (!item) return <p>Loading application…</p>;
  return (
    <>
      <div className="heading">
        <div>
          <div className="row">
            <h1>{item.name}</h1>
            <Status value={item.status} />
          </div>
          <p>
            {[item.environment, item.language, item.framework]
              .filter(Boolean)
              .join(" · ")}
          </p>
          {item.description && (
            <p className="description">{item.description}</p>
          )}
        </div>
        {user.role !== "viewer" && (
          <div className="actions">
            <button
              className="quiet"
              onClick={() => open({ kind: "application", item })}
            >
              Edit application
            </button>
            <button
              className="quiet warn"
              aria-label="Delete application"
              title="Delete application"
              onClick={() => open({ kind: "delete app", item })}
            >
              <Trash2 size={16} />
            </button>
          </div>
        )}
      </div>
      <div className="pulse card">
        <Activity />
        <div>
          <strong>Last heartbeat · {time(item.last_seen_at)}</strong>
          <p>
            Connected for 90 seconds after a heartbeat. Updates every 15
            seconds.
          </p>
        </div>
        <button
          className="quiet"
          onClick={() =>
            void cache.invalidateQueries({ queryKey: ["registry", user.id] })
          }
        >
          Check now
        </button>
      </div>
      <RecentLogs application={item.id} user={user.id} />
      <Services {...props} />
      <Keys {...props} />
      <section className="card collection integration">
        <h2>
          <Code2 />
          Send a heartbeat
        </h2>
        <p>
          Set LOGMIND_API_KEY in your client environment. Run this in PowerShell
          on the same PC every 30 seconds to stay connected.
        </p>
        <pre>{`Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8010/api/v1/heartbeat' \`
  -Headers @{ 'X-API-Key' = $env:LOGMIND_API_KEY } \`
  -ContentType 'application/json' -Body '{}'`}</pre>
        <p>
          For a registered service, replace the body with{" "}
          <code>{'{"service":"your-service-name"}'}</code>. The key selects the
          application.
        </p>
      </section>
    </>
  );
}

export default function Applications({ user }: { user: Profile }) {
  const { id } = useParams();
  if (id && !/^[1-9][0-9]{0,17}$/.test(id))
    return (
      <main>
        <p role="alert">Invalid application ID.</p>
        <Link to="/applications">All applications</Link>
      </main>
    );
  return <Workspace key={id ?? "list"} user={user} path={id ? "/" + id : ""} />;
}

function Workspace({ user, path }: { user: Profile; path: string }) {
  const [action, open] = useState<Action | null>(null);
  const props = { user, path, open };
  return (
    <main className="registry">
      {path && (
        <Link className="back" to="/applications">
          <ArrowLeft size={16} />
          All applications
        </Link>
      )}
      {user.role === "viewer" && (
        <p className="notice">Viewer access · Read only</p>
      )}
      {path ? <Details {...props} /> : <Directory {...props} />}
      {action && (
        <RegistryDialog action={action} path={path} close={() => open(null)} />
      )}
    </main>
  );
}
