# Traefik integration

The production Compose file joins the existing external Docker network named
`traefik_network`. Traefik routes the hostname in `TRAEFIK_HOST` to the internal
FastAPI port through its `web` entrypoint. Cloudflare Tunnel publishes that
hostname, terminates public TLS, and forwards traffic to `http://traefik:80` over
the shared Docker network.

On `k4nts`, Qdrant already joins this network and is reachable from the agent as
`http://qdrant:6333`. Qdrant authentication remains enabled, and its API key is
provided only through the deployment environment.

The FastAPI port is bound to host loopback for local health checks by the
self-hosted runner. It is not bound to a public host interface. External clients
must use the Cloudflare hostname over HTTPS.

Before deployment, verify:

```bash
docker network inspect traefik_network
docker compose config --quiet
```

Do not commit the production `.env` file or expose Qdrant through an additional
router.
