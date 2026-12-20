# Gospel Lens on a shared domain

**Design and local tests only.** Follow the [Cursor task](CURSOR_PROMPT.md) and [release safeguards](DEPLOYMENT.md). No VPS access or changes to DNS, TLS, firewall rules, nginx, Docker or other applications are authorized. Do not use a working-tree deployment script.

## Routing contract

The intended browser origin is one dedicated HTTPS hostname under `resonancehub.app`. Confirm the exact hostname and upstreams independently before any future release. These are repository defaults only.

| Traffic | Expected destination |
|---|---|
| Web pages and assets | Gospel Lens web on `127.0.0.1:3000` |
| Approved public API routes under `/api/v1/` | Gospel Lens API on `127.0.0.1:8000` by default. The API host port is configurable. |
| PostgreSQL | Private application network on container port 5432. The current published host address defaults to `127.0.0.1:5433`. Remove that mapping if no local dependency requires it. |
| Admin, schema setup, ingest, map rebuild, internal diagnostics and database traffic | No public route. Keep maintenance outside the HTTP service. |

Reject port conflicts and unexplained overrides. Never reuse another service's listener, broaden a bind, register a wildcard hostname, change the default vhost or enable a parent-domain policy affecting sibling sites. Limit any future proposal to Gospel Lens. A necessary shared infrastructure change requires its own review.

## Acceptance tests using local fixtures

1. **Routing.** Use a disposable proxy, a fake Gospel Lens origin and a sibling test origin on a reserved test domain. Verify exact host and path handling at both proxy and app. Reject unknown hosts, admin paths and ambiguous routing. Verify that no request falls through to another app. Test the direct API boundary too. A loopback listener may be reachable by other processes on the same machine.
2. **Client identity.** At the trusted boundary, discard untrusted forwarding headers and set the verified host, scheme and client address. Trust only explicit proxy peers in the app. Test two distinct readers and conflicting forwarded values. Use a configured canonical origin for links, checkout callbacks and redirects. A request header cannot select a destination.
3. **Browser isolation.** Build with an empty `NEXT_PUBLIC_API_URL` for relative same-origin requests. Inspect the built app because Next.js embeds the value at build time. Reject unexpected browser API targets. Disable unnecessary CORS or match exact approved origins. Sibling subdomains are different origins but may be same-site. Require exact Origin checks and CSRF protection for cookie-authenticated changes. A payment webhook must rely on the verified provider signature and use no browser session. For future sessions use host-only `__Host-` cookies with Secure, HttpOnly, SameSite and Path=/, without Domain. Test that a sibling cannot access a session or authorize a change.
4. **Private content.** Use no-store responses and bypass shared caches for reflections, private downloads, billing and links. Suppress sensitive referrers. Log only approved fields such as route templates, status and elapsed time. Exclude raw URLs, query strings, tokens, cookies, request headers and bodies from proxy and application logs. Apply a restrictive content security policy, framing protection and MIME sniffing protection. Verify with synthetic markers in success and failure cases. Keep public assets free of private issues.
5. **Outbound traffic.** Separate the database network from any permitted outbound path. Deny host services, metadata, sibling apps and unrelated private networks, including through redirected requests or changed address resolution. Restrict external destinations to the required service and purpose. During local tests allow only controlled doubles. Use synthetic destinations and policy tests. Never try real neighboring apps or metadata endpoints. Do not change host-wide firewall rules.
6. **Availability.** Bound request bodies, connection counts, upstream waits and response sizes. Use shared app-level limits for paid work. Confirm local maintenance and overload responses do not consume provider calls or affect the sibling fixture. Separate minimal liveness from verified readiness. Health checks must never run migrations, generate content or call a provider.

Document the tested policy, sanitized evidence and anything the local test cannot establish. An unverified proxy chain, effective network boundary or host capacity keeps the [release hold](SECURITY_REVIEW.md) in place.
