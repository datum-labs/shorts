# Datum Cloud capabilities for stateful pub/sub brokers across metros

Researched 2026-11-25. Sources: Datum docs (`https://www.datum.net/docs/llms-full.txt`, fetched today), the docs changelog (`/docs/changelog.md`), local skills under `~/.claude/skills/`, live `datumctl` v0.25.0 (`api-resources`, `explain`, and read-only `get` against project `demos-md21mk`), and `datum-cloud` GitHub repos and issues. Nothing was created or changed.

**Status of the products:** Compute and gVPC are in **preview** (`v1alpha`). The ALB is GA ("available today"). The NLB is **early access** and has no docs page yet. Sources: [roadmap](https://www.datum.net/docs/platform/roadmap.md), [changelog 2026-10-30](https://www.datum.net/docs/changelog.md).

> **Docs are behind the platform in three places. Trust the API and the changelog over these pages:**
> 1. The [Compute](https://www.datum.net/docs/compute/limitations-and-roadmap.md), [gVPC](https://www.datum.net/docs/galactic-vpc/networks/traffic.md) and [ALB](https://www.datum.net/docs/alb/limitations-and-roadmap.md) docs say "raw TCP and UDP exposure isn't available". A **NetworkLoadBalancer API does exist and serves production traffic** (see section 1).
> 2. The [ALB request-handling](https://www.datum.net/docs/alb/request-handling.md) page and the ALB limitations page say responses are cut at **15 s** and that `HTTPProxy` has no timeout field. The changelog (2026-11-19) and `datumctl explain httpproxies.spec.rules.timeouts` say the default is now **1 h**, set per rule with `timeouts.request`.
> 3. The `networks` skill says private DNS names are unavailable. The docs and changelog say Private DNS for Instances works today (preview).

---

## 1. Public non-HTTP ingress: what exists

### 1a. NetworkLoadBalancer (L4 TCP/UDP), early access

Evidence:
- **API:** `datumctl api-resources` lists `networkloadbalancers` and `networkloadbalancerroutes` (`networking.datumapis.com/v1alpha`). `explain` says: *"NetworkLoadBalancer reserves public IPs and accepts TCP or UDP traffic on named listeners. Route objects attach backends to those listeners."*
- **Changelog (2026-10-30), "Network load balancers":** *"Publish a network service on a public TCP or UDP port… each location gets a public IPv6 address and a generated hostname you can point a CNAME at. IPv4 is available for single-port listeners where Datum has enabled it… NLBs actively check backends… NLBs are early access. TLS listeners aren't supported yet, but a TCP listener forwards TLS traffic unchanged to your backend. Each route serves one backend."*
- **Design doc:** [network-services-operator `docs/enhancements/network-load-balancers.md`](https://github.com/datum-cloud/network-services-operator/blob/main/docs/enhancements/network-load-balancers.md) (status: provisional).
- **Enhancements:** [#884](https://github.com/datum-cloud/enhancements/issues/884) (closed, shipped: per-region NLB in us-central-1, us-east-1 and us-west-1), [#955](https://github.com/datum-cloud/enhancements/issues/955) (open: "market-ready NLB", IPv4 in the portal and billing, a public guide), [#944](https://github.com/datum-cloud/enhancements/issues/944) (open: static public IPv4).
- **Live objects in project `demos-md21mk`:** six NLBs (`bb-proxy` TCP 8080, `bb-fwd` TCP 8080, several `moq-*` UDP 443), all `Ready=True`. Example status: `moq-relay` holds `67.14.168.3` and `2607:ed40:10d:1000::4` in us-east-1, with `canonicalHostname: us-east-1.<alb-host>.datumproxy.net`. So IPv4 is already handed out to some projects.

**Schema** (`datumctl explain networkloadbalancers --recursive`):
```yaml
spec:
  networkRef: {name: <gVPC network>}          # required, immutable
  exposure:
    addresses:
    - name: public
      families: [IPv6]                         # or [IPv4, IPv6] where enabled
      locations: {from: Backends|All|Names, names: [...]}  # default follows backend interfaces
  listeners:
  - name: kafka
    addressRefs: [public]
    protocol: TCP | UDP | TLS                  # TLS is rejected today
    port: 9092                                 # or portRange {start,end} (capability-gated)
    tls: {mode: Passthrough|Terminate, certificateRef}   # modelled, not served yet
---
kind: NetworkLoadBalancerRoute
spec:
  parentRefs: [{name: <nlb>, listener: kafka}]
  backends:
  - networkService: {name: <svc>, port: <port name>}
    healthCheck: {protocol: TCP|HTTP|HTTPS, port: <port name>, path: /healthz}
    transport: {protocol: TCP|TLS, serverName, caBundleRef}
  sniHostnames: [...]      # "SNI routing is capability-gated until TLS listeners are served"
```

**Behaviour** (from the design doc and #884):
- **Per-location unicast, not anycast.** Each selected location gets its own IP per address family, and its own hostname `<location>.<label>.datumproxy.net`. Non-goal: *"Anycast or another single public IP shared across locations. A future Global Services Load Balancer will own global entry points."* #884: *"regional unicast edge routing to the regional NLB VIP."*
- **No cross-location fallback in the first release.** A location with no healthy backend withdraws its announcement and DNS record but keeps its IP. Backend locality (PreferLocal or Global) is a future option.
- **Load balancing:** a consistent per-flow Maglev hash over the healthy endpoints in the ingress location. A flow keeps its endpoint while the healthy set doesn't change. There are no per-backend weights. Client affinity is listed as future work.
- **Client IP is preserved** (DSR or encapsulation, not a proxy) ([#955](https://github.com/datum-cloud/enhancements/issues/955): *"preserve the client's IP"*). For IPv4 clients, the workload sees the source as `64:ff9b::/96`-mapped.
- **Health checks** are active TCP, HTTP or HTTPS probes. Custom intervals and thresholds are rejected for now. The platform sweeps every ~5 s plus probe time (2 s timeout), and health stays fresh for up to 39 s. UDP backends need a TCP or HTTP health port.
- **Limits:** at most 16 listener descriptors per NLB, and `maxExposedPorts` defaults to 1024. Per-project quota exists.
- **Gotcha, [galactic#1424](https://github.com/datum-cloud/galactic/issues/1424) (open):** *"Today one port can't be served both through a network load balancer and to private peers."* Replies to gVPC peers on an NLB-exposed backend port are rewritten to the public VIP and lost. **Use separate ports for public (NLB) and internal (gVPC) traffic.**
- **Portal:** NLBs can be created there (changelog), and traffic metrics show there (changelog 2026-11-23). There is no `datumctl nlb` plugin; use manifests with `datumctl apply`.

### 1b. Gateway API TCPRoute, TLSRoute, UDPRoute and GRPCRoute: not available
`datumctl api-resources --api-group=gateway.networking.k8s.io` lists only `gateways`, `gatewayclasses`, `httproutes` and `backendtlspolicies`. The only GatewayClass is `datum-external-global-proxy`. The NLB design says a *future* Gateway API adapter may translate TCPRoute and UDPRoute, and later TLSRoute. gRPC goes through HTTPRoute or HTTPProxy (see 1c).

### 1c. ALB (Envoy, anycast L7)
- **Anycast:** ALB hostnames are anycast, and each request lands at the nearest Datum location's shared Envoy fleet ([ALB overview](https://www.datum.net/docs/alb/overview.md), [Envoy](https://www.datum.net/docs/platform/envoy.md)). This is the **only anycast ingress**, and it is HTTP-only.
- **Protocols** ([request-handling](https://www.datum.net/docs/alb/request-handling.md)): HTTP/1.1, HTTP/2 (including h2c on port 80), HTTP/3 (ends at the edge), WebSockets and gRPC.
  - To Compute origins, Envoy speaks plain HTTP/1.1, or h2c when the NetworkService port has `appProtocol: kubernetes.io/h2c` (or `deploy --http2`). gRPC needs h2c, or every call fails with a 502.
  - WebSockets need a separate HTTP/1.1 port.
  - TLS always ends at the edge. Backend TLS to Instances isn't supported.
- **Long-lived connections:**
  - WebSockets aren't cut. One was tested through 2-minute idle gaps over 6 minutes, and no idle limit has been measured.
  - HTTP responses, including SSE and streams, are bounded by the per-rule `timeouts.request`: **default 1 h, max 1 h, can't be disabled** (`explain httpproxies.spec.rules.timeouts`; changelog 2026-11-19). The rule value overrides a `BackendTrafficPolicy` requestTimeout.
  - gRPC bidi streams of 45 s weren't cut in testing. Assume the same 1 h cap applies.
  - **Long-polling consumers or SSE tails must reconnect at least hourly.**
- **ClientTrafficPolicy:** not available in projects. It isn't in `api-resources`, and the ALB limitations page says so. Client-side idle timeouts, HTTP/2 stream windows and connection limits can't be tuned, even though the `client-traffic` skill documents them.
- **BackendTrafficPolicy** (`gateway.envoyproxy.io/v1alpha1`) is available, but only one per Gateway, and it must target the **Gateway**, not the generated HTTPRoute. Use it for rate limits, circuit breaking and (formerly) timeouts.
- **Load balancing** ([load-balancing](https://www.datum.net/docs/alb/configuration/load-balancing.md)): `spec.loadBalancer.type` is `LeastRequest` (the default), `RoundRobin`, `Random` or `ConsistentHash`. Consistent hash uses `SourceIP`, or `Header` with a header name (e.g. `--hash-header x-stream-id`). The algorithm applies to the whole ALB, not per route.
  - Passive outlier detection (consecutive 5xx) is opt-in. There are no active probes.
  - Weights run 0 to 1,000,000, and weight 0 drains an origin.
  - Failover to a fallback origin is possible with Envoy Gateway `Backend` and `BackendTrafficPolicy` ([failover](https://www.datum.net/docs/alb/configuration/failover.md)).
- **Limits** ([ALB limits](https://www.datum.net/docs/alb/limits-and-quotas.md)): 16 hostnames, 16 rules, 64 matches per rule (128 in total) and 16 backends per rule. Rules can match on path, method, header or query.
- **Undocumented:** `HTTPProxy.spec.rules.backends.instance {name, port}` targets "an EndpointSlice published by galactic-cni for a pod", which is a per-instance backend. It isn't in the docs and looks internal, so don't rely on it.

## 2. How the ALB picks among origins in several metros
- A Compute origin is a `networkService` backend. **NetworkService `trafficDistribution.strategy: Nearest`** is the only value: *"each edge prefers the service's location closest to itself and falls back down its own ranking when that location cannot serve."* (`explain networkservices.spec.trafficDistribution.strategy`; [network services](https://www.datum.net/docs/galactic-vpc/networks/network-services.md): "Nearest location first… If that location has none, the request goes to the next nearest.")
- Only **ready** Instances get traffic. Readiness means the container is running; there are no app health probes on Compute ([compute limitations](https://www.datum.net/docs/compute/limitations-and-roadmap.md)). Turn on ALB passive health checks to eject endpoints that return 5xx.
- Within a location, the ALB algorithm (least-request by default, or a consistent hash) picks the endpoint. *Inference:* Envoy applies locality priority before the hash, so a header hash keeps a key on one endpoint **only within the chosen location**. It is not global owner routing.
- **Per-location backends:** yes. Create one NetworkService per location (select on the interface labels `compute.datumapis.com/location` or `networking.datumapis.com/location`), or use one workload per location, as `moq-edge-us-west-1` does in the demo project. Then point separate ALB rules or hostnames, or weighted backends, at them. Weights split traffic regardless of health; health only acts inside one origin.

## 3. gVPC
Sources: [overview](https://www.datum.net/docs/galactic-vpc/overview.md), [limits](https://www.datum.net/docs/galactic-vpc/limits-and-quotas.md), [limitations](https://www.datum.net/docs/galactic-vpc/limitations-and-roadmap.md), [traffic](https://www.datum.net/docs/galactic-vpc/networks/traffic.md), [addressing](https://www.datum.net/docs/galactic-vpc/networks/addressing.md), [configuration](https://www.datum.net/docs/galactic-vpc/configuration.md).

- **One network spans every location.** Instances talk any-to-any (all ports, TCP and UDP) within and **across metros** over Datum's SRv6 backbone. Networks are isolated from each other.
- **Addressing:** IPv6 only, ULA `fd00::/8`. Each network gets a `/48`, each location a `/64`, and each Instance a `/96` on `eth0`. There is no IPv4 inside the network. **Apps must bind `::`**; binding `0.0.0.0` is unreachable.
- **MTU** defaults to 1440. *"A larger MTU can cause connections between locations to stall."*
- **Latency:** no numbers are published. Regions are defined by more than ~5 ms RTT apart ([locations](https://www.datum.net/docs/locations.md)). Latency-aware SRv6 path steering is still "being worked on" ([segment routing](https://www.datum.net/docs/platform/segment-routing.md)). *Assume* typical US public-path RTTs: DFW to IAD ~30 ms, DFW to SJC ~35–40 ms, IAD to SJC ~60–70 ms. **Measure this in the lab.**
- **Private DNS:** `<instance>.instances.datum.internal` gives AAAA records with a 30 s TTL, resolvable only inside the same network ([compute/private-dns](https://www.datum.net/docs/compute/private-dns.md)).
  - A record is published only while the Instance and its interface are ready.
  - Old answers disappear 1–2 s after deletion, and a replacement answers about 4 s after it is ready (changelog).
  - Read the exact name from `Instance.status.dns`: names over 63 characters are hashed.
- **NetworkService has no VIP and no DNS name of its own.** Its status shows only membership and health per location (`explain networkservices.status`). It is a selector plus named ports that the ALB or NLB consume. It is **not an internal load balancer**. East-west traffic goes to Instance names or addresses directly.
- **Internet:** egress is always on and can't be disabled. Egress uses NAT66, and NAT64/DNS64 for IPv4-only names; connecting to an IPv4 literal fails. Egress addresses are shared and unpublished.
- **Security:** no firewall. `networkPolicy` has no effect, and any Instance on the network can reach any port. Use separate networks or app-level auth.
- **Other limits:** one network and one interface per workload, and a workload can't change networks.
- **Address stability:** an address is kept across rollout or restart replacement. **`reclaimPolicy: Retain`** (set at create time, immutable) keeps it across scale-down too: *"The kept interface holds the addresses until an Instance with the same name returns."* Release kept interfaces with `datumctl network interface release`.

## 4. Compute: instances, names, placement, storage
Sources: [placement](https://www.datum.net/docs/compute/placement-and-scaling.md), [limits](https://www.datum.net/docs/compute/limits-and-quotas.md), [configuration](https://www.datum.net/docs/compute/configuration.md), [limitations](https://www.datum.net/docs/compute/limitations-and-roadmap.md).

- **Locations for Compute:** us-central-1 (DFW), us-east-1 (IAD) and us-west-1 (SJC) only. The global PoP list (16 regions, including Frankfurt, London, Tokyo and others) is for edge, ALB and DNS, not Compute.
- **Instance types:** the docs list only `datumcloud/d1-standard-2` (1 vCPU, 2 GiB). Live `datumctl get instancetypes` also shows `datumcloud-d1-micro-1` (250m, 512Mi).
  - Default quota: 10 workloads, 50 instances, 32 vCPU, 64 GiB.
  - Every Instance is its own VM (`general-purpose` runs containers; `unikernel` also exists).
  - One container per workload.
- **Placement:** `spec.placements[]`, each with `locations` or `locationSelector` and `scaleSettings.minReplicas` (1–1000 per location).
  - No autoscaling and no scale-to-zero.
  - Rollouts and restarts delete the **highest index first**, then recreate it and wait for ready, one at a time per location.
  - No surge and no readiness or liveness probes.
- **Stable names:** `<workload>-<placement>-<location>-<index>`, e.g. `kafka-default-us-east-1-0`. The index is reused across replacement, and interfaces are named `<instance>-eth0`. The private DNS name follows.
  - Interface labels include `compute.datumapis.com/instance-index`, `.../location`, `.../placement-name` and `.../workload-name` (seen live). So *in principle* a NetworkService can select one instance (inference, untested).
- **Storage: no persistent disks.** The `disk` volume type exists in the schema (ext4 populator, size request) but every runtime class rejects it: `disk-backed volumes are not supported by the "CLASS" runtime class`.
  - *"Files written at runtime are lost when Datum replaces an Instance"* (rollout, restart, image or env change, host move).
  - The `general-purpose` RuntimeClass says *"Storage lives with the instance: durable disks… are not offered yet."* The unikernel root filesystem is in memory.
  - The size of the writable root disk isn't documented.
  - Instances can be recreated on another host (changelog 2026-11 "Moved instances keep DNS"). Project suspension stops Instances and loses their files.
- **Config:** ConfigMaps and Secrets are limited to 256 KiB each and 1 MiB per location. Running Instances don't pick up changes until a restart.

## 5. Limits and gotchas, collected
- Preview APIs (`v1alpha`) can change. The NLB is early access, its design is "provisional", and it has no public docs.
- There is no anycast TCP. NLBs are per-location unicast IPs and hostnames with no cross-location failover. Anycast exists only on the HTTP ALB.
- No persistent storage, so every broker's log is ephemeral and every rollout loses one replica's data per location at a time.
- No app readiness probes. An Instance is "ready" when its process is running, so a broker that is still catching up will get traffic.
- With one Instance per location, a rollout leaves that location with zero Instances.
- No firewall, internet egress is always on, IPv6 only, MTU 1440.
- ALB: 1 h maximum response time; no ClientTrafficPolicy; plain HTTP to origins; 16 rules and 16 hostnames; one BackendTrafficPolicy per Gateway.
- NLB: one port can't serve both NLB clients and gVPC peers ([galactic#1424](https://github.com/datum-cloud/galactic/issues/1424)). No TLS listeners yet. "Each route serves one backend."

---

## Implications for brokers

**Common to all four brokers:**
- **No disks:** any durability must come from replication across Instances and metros (RF ≥ 3, and acks or quorum that span Instances), or from an object-store tier (S2, Kafka tiered storage).
- **Every rollout is a rolling data loss** of one replica per location. Brokers must re-replicate from peers on start. Run at least 2 per location, and use `reclaimPolicy: Retain` so the replacement comes back on the same IP and name.
- **No readiness probes:** gate client traffic yourself, for example with an NLB HTTP health check on a "caught up" endpoint.
- **IPv6 only:** bind `[::]`, and make advertised and listener addresses IPv6 or private DNS names.
- **MTU 1440.**
- **Inter-broker traffic:** use gVPC with `*.instances.datum.internal` names. Names are stable across restarts, the 30 s TTL is fine, and replacement DNS appears about 4 s after the Instance is ready.
- **External clients need per-broker addresses**, which the ALB can't provide for TCP. The NLB is the only L4 path.

**Kafka** needs a per-broker address that is reachable by clients and reported in `advertised.listeners`. Bootstrap returns broker metadata, and clients then dial each broker directly.
- *Internal clients* (same gVPC): advertise `broker-N.instances.datum.internal:9092`. This works natively.
- *External clients:*
  - Create **one NLB per broker**, backed by a NetworkService that selects that single instance (labels: workload name, location and `instance-index`). Each broker gets a stable per-location hostname and IP.
  - Advertise those hostnames on a separate EXTERNAL listener port, distinct from the INTERNAL and REPLICATION ports, because of galactic#1424.
  - The quotas allow this: a 3×3 cluster needs 9 NLBs.
  - TLS: terminate on the broker; a TCP listener passes TLS through.
  - Risks: the NLB is early access, IPv4 is not generally available, and selecting a single instance is an untested inference.
- There is no persistent log, so KRaft controller metadata is also ephemeral. Losing a quorum of controllers loses the cluster.

**NATS** gossips cluster URLs (`cluster` and `routes`), and with `connect_urls` it tells clients the other servers' addresses.
- Routes over gVPC private DNS work well. Use `cluster.advertise` with the instance name, and the gateway or leafnode between metros over gVPC.
- For external clients:
  - Set `no_advertise: true` (otherwise clients receive `fd..` ULA addresses they can't reach).
  - Give clients a per-location NLB hostname (TCP 4222), or NATS-over-WebSocket through the anycast ALB. Upgraded WebSockets aren't cut by the 1 h response cap; the cap applies only to plain HTTP responses.
- JetStream file storage is ephemeral, so rely on R3 replicas. Replacing a server means a full catch-up.

**NSQ:** consumers discover every `nsqd` through `nsqlookupd` and connect to **all** of them. Each nsqd broadcasts `--broadcast-address`.
- Internally, broadcast the instance's private DNS name, and NSQ works as-is over gVPC.
- Externally, every nsqd needs its own NLB (TCP 4150, HTTP 4151) and must broadcast that hostname. NSQ has a single broadcast address, so it can't advertise internal and external addresses at the same time. Run consumers inside gVPC, or run a proxy.
- nsqd has no replication, so messages queued on disk are lost on every replacement. Keep `--mem-queue-size` large, and accept at-most-once on restart, or avoid NSQ for durable workloads.

**S2** is HTTP (REST plus SSE or streaming reads), so it can use the **anycast ALB**.
- Set `timeouts.request` up to 1 h on read-session rules. Clients must resume tailing within the hour.
- Use `ConsistentHash` on a header (e.g. a basin or stream id) to keep a stream on one endpoint **within a location**. For strict owner routing across metros, use header or path match rules to per-owner (per-instance or per-location) NetworkServices, within the 16-rule and 128-match budget, or have the receiving node proxy or redirect to the owner over gVPC.
- Plain h2c to Instances requires `appProtocol: kubernetes.io/h2c` on the port if S2 uses HTTP/2.
- The data plane is ephemeral, so S2 should be backed by external object storage (reachable through NAT64 or NAT66 egress; hostnames only).
