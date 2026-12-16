# Sprint 04.1 — Access layer & deployment profiles

## Scope and status

One shared access layer for local and private LAN use, designed as a base for future commercial hosting. The existing lab manifests, Docker isolation rules, session lifecycle, group data and SQLite database are unchanged. Two additive SQLite tables are used for participant access (existing) and gateway grants (new). No new user account model is required. The default remains the original `local-demo` if no deployment file exists. `local` activates the new gateway. `lan` is a **conditional pilot**, not a production-ready deployment. `online` is intentionally refused at startup.

The gateway uses separate application origins (virtual hosts) instead of rewriting application paths: useful for applications with absolute asset URLs, root-relative endpoints and WebSockets. The endpoint identity is derived from the session UUID and service/container port, not the changing Docker host port. The portal produces a one-use launch ticket (60 seconds), exchanged for a host-only HttpOnly cookie. Tickets and cookies are stored as hashes. Each request checks the grant, current session state and stored endpoint; live runtime verification is cached for up to 2 seconds. WebSocket connections are checked periodically (2-second polling plus runtime verification latency). In-flight HTTP responses are not forcibly interrupted by revocation. The gateway is a pilot; it is not a security boundary for malicious containers or a substitute for network isolation. Never expose this pilot to Internet.

## Install in Windows (existing repository)

Stop both dashboard and participant portal first. Back up `runtime/` and any local code changes. Archive contents are relative to the repository root; they exclude `.venv`, `.git`, runtime and private configuration. Extract into the existing directory, then:

```powershell
cd C:\dev\ghde_labs
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e '.[test]'
& $py -m unittest discover -s tests/unit -v
```

Use your existing approved proxy option if required. Python 3.15 is not tested here; Python 3.13.5 was used in the test environment. Dependencies include httpx and websockets (required by the gateway).

## Step 1: local gateway test (recommended first)

Create a profile, only if you do not already have one:

```powershell
Copy-Item .\config\deployment.local.example.yaml .\config\deployment.yaml
```

In separate terminals, from the root, start both processes with the same config:

```powershell
& .\.venv\Scripts\python.exe -m ghde_labs dashboard
```

```powershell
& .\.venv\Scripts\python.exe -m ghde_labs participant-portal
```

Open `http://127.0.0.1:8765/participant-access`, renew the invitation for a running session, then open the invitation in a private browser window. The public portal remains `http://localhost:8766/participant/`. Click each application. The application URL should resemble `http://s<session>-<endpoint>.localhost:8766/...`; no dynamic Docker port should be visible. Most modern browsers resolve `*.localhost` locally; configure proxy bypass for localhost and its subdomains if your managed network requires it. Use a fresh browser profile if an old service worker exists. Verify ttyd typing, Juice Shop assets/login, WebGoat login and exercises, WebWolf navigation. Direct cross-origin redirects and service workers are intentionally restricted in this pilot. Cross-application flows (especially WebGoat/WebWolf) may require later app-specific adapters. No live Docker/browser exercise validation was possible in the build environment.

Test two participants in separate browser profiles, verify that copying one app origin into the other profile does not give access. Revoke one invitation and check both HTTP (on next request) and terminal connection (after polling). Reprovision a session, refresh the portal and relaunch: the logical hostname remains the same, even if the Docker host port changes. Existing session identity and invitations are retained unless revoked/renewed. Do not send real invitation tokens in logs.

Return to legacy local-only mode by removing/renaming `config/deployment.yaml` and restarting both servers. This does not undo the additive DB table.

## Step 2: private LAN (conditional)

`config/deployment.lan.example.yaml` documents the configuration. **Do not set `lan_isolation_verified: true` simply to bypass the check.** The flag is a manual attestation, not a technical test. The present labs contain intentionally vulnerable applications and a terminal with networking tools. Verify containment of container-to-host/LAN, inter-session access, outbound traffic and Docker management endpoints before using them with trainees. Use a dedicated training Wi-Fi/VLAN disconnected from sensitive corporate systems; use a trusted local network with approved firewall policies. HTTP invitations and cookies are not encrypted, so this pilot is not appropriate for a shared/untrusted LAN or sensitive data. HTTPS and stronger isolation will be required before wider use. No real LAN validation has been performed.

After those checks, configure a private IPv4 address assigned to the host, e.g. 192.168.50.10, and local DNS records via the training router/DNS resolver (addresses are examples):

```
portal.ghde.test       A 192.168.50.10
*.apps.ghde-labs.test  A 192.168.50.10
```

The portal and app suffix use separate DNS sites to reduce cookie scope/cross-origin risk. All clients must use this resolver (typically distributed by the dedicated router's DHCP). A hosts file cannot provide a wildcard entry; using managed local DNS avoids any software installation on participants' machines. Example dnsmasq rules on a dedicated training router: `address=/portal.ghde.test/192.168.50.10` and `address=/apps.ghde-labs.test/192.168.50.10`. Adapt to actual equipment. Do not modify a customer's corporate DNS/firewall without authorization. DNS-over-HTTPS or corporate proxies may require approved configuration. Verify resolution from a second device first. Configure a firewall rule for the participant port on the specific private training network only; do not open 8765 or Docker dynamic ports. The dashboard stays bound to 127.0.0.1. There is no automatic firewall/DNS modification in this release.

Copy the LAN profile to `config/deployment.yaml`, adjust the real address and DNS names, and set the verification flag only after successful isolation checks. Restart both services, renew invitations (old local URLs remain local). No lab manifest changes are needed. Validate with two independent devices and verify all application interactions; network reachability alone is not proof of isolation.

## Future commercial deployment

Reuse the same application identity, access API, authorization, transport and portal. Future work: trusted HTTPS ingress and wildcard DNS/TLS, secure cookie configuration and trusted proxy handling, runtime isolation (including egress), tenant/organization isolation, stronger authentication and audit, capacity/load testing, PostgreSQL adapter if required, Proxmox adapter for high-risk labs. `online` is reserved and intentionally not executable. No online readiness is claimed. Learning events and results will be implemented outside the runtime in Sprint 05, so reprovisioning can preserve educational history.
