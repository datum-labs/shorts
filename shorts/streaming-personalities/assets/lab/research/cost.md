# Cost reference: high-throughput streaming on Datum vs AWS, GCP and hosted services

Researched 2026-11-25. Prices are list, on-demand, USD. AWS prices come from the AWS Price List API files for us-east-1, published 2026-11-17 (MSK), 2026-11-19 (data transfer), and 2026-11-25 (ELB, VPC, S3). Those files sit at `https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/<Service>/current/us-east-1/index.json`. EC2 instance prices come from the AWS pricing-page data feed (`b0.p.awsstatic.com/.../ec2-ondemand-without-sec-sel/US East (N. Virginia)/Linux`). All other prices were fetched from vendor pages on the same day. **Quoted** means copied from the source. **Inference** and **assumption** are marked as such. Nothing was created on Datum.

Short version:
- **Datum publishes prices.** It is **free until 2027-02-01**. After that, intra-region (intra-metro) traffic is free, cross-region (inter-metro) traffic costs **$0.03/GB**, internet egress costs **$0.05→$0.03/GB**, and compute costs **$0.0504 per vCPU-hour plus $0.0162 per GiB-hour**. The one instance type, d1-standard-2 (1 vCPU, 2 GiB), therefore costs **$0.0828/h, about $60/month**.
- On AWS, a cross-AZ GB costs an effective **$0.02** and a US inter-region GB costs **$0.01–0.02**. Datum's inter-metro rate is **1.5×** the AWS cross-AZ rate and 1.5–3× AWS US inter-region. **Datum wins on intra-metro and internet egress. It loses on multi-metro replication bytes and on compute per vCPU and per GiB. Without persistent disks, it cannot hold 24 h of retention at all today.**

---

## 1. Datum Cloud

**Status.** The pricing page says: *"Free during public beta until February 1st, 2027"* and *"Datum Cloud is currently free. Billable usage starts February 1st, 2027."* On automatic charging: *"No. We commit to notifying you well in advance and giving you a grace period to review rates"* ([pricing](https://www.datum.net/pricing), [pricing.md](https://www.datum.net/pricing.md)). Compute and gVPC are **"In preview"**. The ALB, DNS and Connectors are **"Available today"** ([roadmap](https://www.datum.net/docs/platform/roadmap.md)). The NLB is **early access**, has no docs page, and **has no price**. Enhancement [#955](https://github.com/datum-cloud/enhancements/issues/955), which is open, says: *"IPv4 has no price… IPv4 addresses are billed as a paid add-on"*, and lists *"Usage-based IPv4 billing for pay-as-you-go accounts"* as a non-goal. Billing became GA in the portal on 2026-11-04 ([changelog](https://www.datum.net/docs/changelog.md)). [#763](https://github.com/datum-cloud/enhancements/issues/763), "Billing support for Datum Compute" (closed), says Compute was billed first: *"Billing for other metered services (e.g. gVPC usage, bandwidth, Load Balancers, DNS)"* is out of scope there and will follow. The usage docs say: *"free during public beta, with reasonable limits"* ([usage](https://www.datum.net/docs/organizations/usage.md)).

| Item | Quoted price | Notes |
|---|---|---|
| Internet egress | 0–200 GB **free**; 200 GB–10 TB **$0.05/GB**; 10–150 TB **$0.04**; 150–500 TB **$0.03**; 500 TB+ "Contact us" | Listed under "gVPC… Pay only for data transfer fees" |
| Internal data, **same region** | **FREE** | Datum regions are single metros: us-central-1 = Dallas, us-east-1 = Ashburn, us-west-1 = San Jose ([compute docs](https://www.datum.net/docs/llms-full.txt)). There is no AZ concept, so all intra-metro traffic is free **(inference)**. |
| Internal data, **cross-region** | **$0.03/GB** | The page doesn't say whether this is charged once or on each side. This doc assumes **once** **(assumption)**. |
| Ingress | "ALWAYS FREE" | |
| Compute vCPU | **$0.00001400/s = $0.0504/h** | Usage page: Compute *"meters the CPU and memory allocated to your Instances and how long they run"* |
| Compute memory | **$0.00000450/s per GiB = $0.0162/h** | |
| → d1-standard-2 (1 vCPU / 2 GiB) | $0.0504 + 2×$0.0162 = **$0.0828/h = $59.62 per 720 h** (derived) | The only type ([compute limits](https://www.datum.net/docs/compute/limits-and-quotas.md)). Compute runs only in DFW, IAD and SJC. |
| → d1-micro-1 (0.25 vCPU / 512 MiB) | about $0.0207/h, assuming the same per-unit rates (inference) | Not on the pricing page |
| ALB | **$1.00 per million requests** | No per-GB or LCU charge is listed |
| NLB | **Unpublished** | IPv4 will be a paid add-on (#955) |
| DNS | $0.60 per million after the first 500K | |
| Tunnels | $0.01 per endpoint-hour | |
| Object Storage (**"Soon"**) | Standard **$0.0085/GB-month**, Performance **$0.024/GB-month** | **No request or operation prices are published.** These matter most for S2-style or diskless logs. |
| Seats, logs, RBAC, metrics export | Free | |

**Constraints that change the bill:**
- **No persistent disks.** *"Persistent disks aren't available… Files written at runtime are lost when Datum replaces an Instance."*
- **One instance type, 1 vCPU and 2 GiB.** The default quota is 32 vCPU and 50 instances per project ([limits](https://www.datum.net/docs/compute/limits-and-quotas.md)).
- **MTU is 1440** (see datum.md).
- **Result:** 24 h of retention at 100 MB/s is 8.64 TB per replica. At 5 MB/s it is 432 GB. Neither fits in RAM-only instances, so **retention must live in object storage**, either external (paid as internet egress) or Datum Object Storage once it ships **(inference)**.

## 2. AWS (us-east-1 unless noted)

| Item | Quoted price | Source |
|---|---|---|
| Inter-AZ (EC2↔EC2, ELB, EIP) | `DataTransfer-Regional-Bytes` "**$0.010 per GB** - regional data transfer - in/out/between EC2 AZs". An AWS blog (2026-04-02) says *"$0.01 per GB in each direction… Data transfer between AZs costs $0.02 per GB."* | Price List AWSDataTransfer; [AWS NLB cost blog](https://aws.amazon.com/blogs/networking-and-content-delivery/optimizing-data-transfer-costs-when-using-aws-network-load-balancer/) |
| Inter-region | us-east-1→us-west-2 **$0.02/GB**; us-west-2→us-east-1 **$0.02**; us-east-1→us-east-2 **$0.01**. Inbound $0.00. Charged on the sending side only. | Price List AWSDataTransfer |
| Internet egress | First 10 TB **$0.09/GB**; next 40 TB **$0.085**; next 100 TB **$0.07**; over 150 TB **$0.05**. In: $0.00. (Free tier is "beyond the global free tier", which is 100 GB/month.) | Price List AWSDataTransfer |
| NAT gateway | **$0.045 per GB processed** plus **$0.045 per hour** | [Network Firewall pricing](https://aws.amazon.com/network-firewall/pricing/) quotes the $0.045/GB. The $0.045/h rate is cited from [VPC pricing](https://aws.amazon.com/vpc/pricing/) but was not visible in the fetched text. |
| NLB | **$0.0225/h** plus **$0.006 per LCU-hour**. One NLB LCU is 1 GB/h processed for TCP. Cross-AZ client↔NLB and NLB↔target traffic pays $0.01 per side. | Price List AWSELB; [ELB pricing](https://aws.amazon.com/elasticloadbalancing/pricing/) |
| ALB | **$0.0225/h** plus **$0.008 per LCU-hour** | Price List AWSELB |
| Public IPv4 | $0.005/h, in use or idle | Price List AmazonVPC |
| EC2 on-demand Linux | m7g.large (2 vCPU/8 GiB) **$0.0816**; c7g.large (2/4) **$0.0725**; m7g.xlarge **$0.1632**; m7g.2xlarge **$0.3264**; m8g.large $0.08976; c8g.large $0.07976; i4g.large (468 GB NVMe) $0.15444; i8g.large $0.1716; im4gn.large $0.1819 | awsstatic EC2 feed |
| EBS gp3 | **$0.08/GB-month**. 3,000 IOPS and 125 MB/s free; extra throughput $0.04 per MB/s-month. | [EBS gp](https://aws.amazon.com/ebs/general-purpose/) |
| S3 Standard | Storage **$0.023/GB-month** (first 50 TB), $0.022 next 450 TB, $0.021 beyond. **PUT/COPY/POST/LIST $0.005 per 1,000**. **GET $0.0004 per 1,000**. In-region transfer to EC2 is free. | Price List AmazonS3 |
| S3 Express One Zone | Storage **$0.11/GB-month**. **PUT $0.00113 per 1,000**. **GET $0.00003 per 1,000**. **Upload $0.0032/GB**. **Retrieval $0.0006/GB**. Single AZ. | Price List AmazonS3 |
| MSK provisioned (Standard brokers) | kafka.m7g.large **$0.204/h**; .xlarge $0.408; .2xlarge **$0.816**; .4xlarge $1.632; kafka.m5.large $0.21. Storage **$0.10/GB-month**. Tiered storage $0.06/GB-month plus $0.0015/GB retrieval. Provisioned throughput $0.08 per MiB/s-month. | Price List AmazonMSK |
| MSK replication traffic | *"You are not charged for data transfer used for replication between brokers or between metadata nodes and brokers. You will pay standard AWS data transfer charges for data transferred in and out of Amazon MSK clusters."* **Verified:** in-cluster cross-AZ replication is free on MSK, but client↔broker cross-AZ traffic is still billed. | [MSK pricing](https://aws.amazon.com/msk/pricing/) |
| MSK Express brokers | Express.m7g.large **$0.408/h**, .xlarge $0.816, .2xlarge **$1.632**, m8g.large $0.3468. Plus **$0.01/GB written** and **$0.10/GB-month** storage, billed on data stored, apparently counted once (the pricing example bills 1 TB ingested as 1,000 GB-months). Sustained ingress per broker: large 15.6, xlarge 31.2, 2xlarge 62.5 MBps. | Price List; [MSK quotas](https://docs.aws.amazon.com/msk/latest/developerguide/limits.md) |
| MSK Serverless | **$0.75 per cluster-hour**; **$0.0015 per partition-hour**; **$0.10/GB in**; **$0.05/GB out**; **$0.10/GB-month** storage. Maximum 200 MBps ingress and 400 MBps egress per cluster, and 5 MBps per partition. | Price List; [quotas](https://docs.aws.amazon.com/msk/latest/developerguide/limits.md) |
| MSK Replicator | $0.30 per replicator-hour plus **$0.08/GB processed**, plus inter-region transfer. AWS's own example of 50 MB/s from us-west-2 to us-east-1 costs **$13,647/month**. | [MSK pricing](https://aws.amazon.com/msk/pricing/) |

## 3. GCP

| Item | Quoted price | Source |
|---|---|---|
| Inter-zone, same region | **$0.01/GiB**. *"The cost is attributed to the project of the VM that is sending the traffic"*, so it is charged **once**, half of AWS's effective rate. | [VPC network pricing](https://cloud.google.com/vpc/network-pricing) |
| Inter-region | North America↔North America **$0.02/GiB**; NA↔Europe $0.05; NA↔Asia $0.08 | same |
| Internet egress, Premium (from US regions to NA) | 1 GiB free; up to 1 TiB **$0.12**; 1–10 TiB **$0.11**; over 10 TiB **$0.08** | same |
| Internet egress, Standard | First 200 GiB free; up to 10 TiB **$0.085**; 10–150 TiB **$0.065**; over 150 TiB **$0.045**. Contact sales above 500 TiB. | same |
| Managed Service for Apache Kafka | CPU+RAM **$0.09 per DCU-hour** (1-year CUD $0.072, 3-year $0.054). 1 vCPU = 0.6 DCU and 1 GiB = 0.1 DCU. Local storage $0.000232877 per GiB-hour (about $0.17/GiB-month), billed as *"100 GB of local storage per CPU"*. Long-term storage $0.000136986 per GiB-hour (about $0.10/GiB-month), one replica. **Inter-zone replication billed at $0.01/GiB** (*"you pay for inter-zone data transfer for replicating data to 2 out of the 3 zones"*). PSC client cross-zone traffic $0.004–0.01/GiB. | [Kafka pricing](https://cloud.google.com/managed-service-for-apache-kafka/pricing) |
| — Google's own estimate | 10 MiB/s: self-managed on GCE **$0.9K/month**, managed **$1.1K**. 100 MiB/s: **$9.1K** and **$11K**. Assumes RF3 across 3 zones, 24 h storage, **follower fetching**, consumer bandwidth = 1× producer, 50% utilization. *"For clusters with utilization above 20%, the cost of data transfer between zones is the largest component of the total cost."* | same |
| Pub/Sub | Throughput **$40 per TiB** (publish + subscribe; first 10 GiB free). *"There are no zone data transfer fees for Pub/Sub."* Inter-region delivery is charged at VPC rates. Minimum 1 KB per request. Retained-message storage $0.27/GiB-month. | [Pub/Sub pricing](https://cloud.google.com/pubsub/pricing) |

## 4. Hosted and BYOC services

| Service | Quoted price | Source |
|---|---|---|
| **Confluent Cloud** Basic | eCKU: *"First eCKU free, then $0.14/h"*. Data in/out **$0.05/GB**. Storage $0.08/GB-month. Per eCKU: 5 MBps in, 15 MBps out. | [pricing](https://www.confluent.io/confluent-cloud/pricing/), [cluster types](https://docs.confluent.io/cloud/current/clusters/cluster-types.html) |
| Confluent Standard | **$0.75 per eCKU-hour**; **$0.035–0.050/GB** in and out; $0.08/GB-month. Per eCKU: 25 MBps in, 75 out. "Starting ~$385/month". The 99.99% SLA needs 2 eCKU. | same |
| Confluent Enterprise | **$1.75–2.25 per eCKU-hour**; **$0.020–0.050/GB**; $0.08/GB-month. Per eCKU: 60 MBps in, 180 out. Up to 32 eCKU. "~$895/month". | same |
| Confluent Freight | **$2.25 per eCKU-hour (minimum 2)**; **$0.014–0.030/GB**; **$0.03/GB-month**. "~$2,300/month". *"Prices shown are pre-replication."* Volume discounts are applied automatically within each range. | same |
| **Redpanda Serverless** | **$0.10 per cluster-hour**; **$0.0015 per partition-hour**; **$0.045/GB written**; **$0.04/GB read**; **$0.09/GB-month** retention | [serverless page](https://www.redpanda.com/data-streaming/serverless) (search snippet of rendered price breakdown) |
| Redpanda Dedicated / BYOC | **No list price published.** Dedicated bills uptime, ingress, egress (*"varies based on the number of AZs"*) and storage. BYOC bills compute in RPUs (*"1 RPU = 2 vCPU + 8 GB memory"*) plus ingress, egress and storage, and *"The rate decreases as usage increases."* Prices come from the in-console estimator. | [billing docs](https://docs.redpanda.com/redpanda-cloud/billing/billing/) |
| **WarpStream BYOC** | Writes (uncompressed): first 50 TiB **$0.01/GiB**, next 250 TiB $0.0075, next 1,250 TiB $0.0055, next 6,250 TiB $0.004, more $0.003. Storage (uncompressed) $0.01→$0.004 per GiB(-month). Cluster minutes per 15 min: Dev $0.0345, Fundamentals $0.1725, Pro $0.52083, which works out to about **$99, $497 and $1,500 per 720 h**. *"No per-Agent, per-core, or per-partition fees."* You pay your own VMs and S3. | [pricing](https://www.warpstream.com/pricing) |
| **Aiven Kafka** (new model, 2026-08-26) | Compute *"from $235/month"*. Storage *"from $0.10 per GB-month"*. Network: classic topics **$0.02 in / $0.04 out per GB**, diskless topics **$0.01 in / $0.03 out**. *"no surcharge for the replication traffic inside your cluster"*. Legacy plans: Business-4 is $500/month. | [Aiven blog](https://aiven.io/blog/pay-for-what-you-stream-kafka-pricing), [docs](https://aiven.io/docs/products/kafka/concepts/kafka-pricing), [plan finder](https://aiven.io/kafka-plan-finder) |
| **Synadia Cloud** (NATS) | Personal free, Starter **$49/month**, Pro **$199/month**, Enterprise by contact. Included network data: 10 GiB, 100 GiB, 1 TiB and 2 TiB across the plan columns. Overage: **client and leaf egress $0.09/GiB**, **gateway egress $0.02/GiB**, **route ingress and egress $0.01/GiB**. Extra HA storage $0.90 per GiB-month; standard storage $0.20 per GiB-month. | [Synadia pricing](https://docs.synadia.com/cloud/pricing) |
| **S2** (hosted) | Standard write **$0.05/GiB**; Express write **$0.075/GiB**; private read **$0.05/GiB**; internet read **$0.10/GiB**; storage **$0.05/GiB-month**; stream operation $0.001 per 1,000 (*"per-operation charge is waived for subsequent requests within a minute to the same stream over the same connection"*); $0.01 per 1,000 stream-months; $0.01 per basin-month | [s2.dev/pricing.md](https://s2.dev/pricing.md) |
| **AutoMQ BYOC** | Ingress **$0.008–0.02/GiB**; egress **$0.00275–0.0067/GiB**; retention $0.005–0.01/GiB; cluster uptime **$0.411/h**. You pay your own EC2 and S3. | [pricing](https://www.automq.com/pricing) |
| **Bufstream** | *"just $0.002 per uncompressed GiB written (about $2 per TiB). We don't charge any per-core, per-agent, or per-call"*. This was the vendor's statement on HN in 2024-11. buf.build/pricing now lists only BSR, so **the current Bufstream rate is not verified.** | [HN](https://news.ycombinator.com/item?id=42115611), [Buf blog](https://webflow.buf.build/blog/bufstream-kafka-lower-cost) |

---

## 5. Worked examples

### Assumptions (apply to every row unless stated)
- A month is **30 days (720 h)**. **100 MB/s** gives P = **259,200 GB/month** of produce (≈259 TB). Reads are **R = 3P = 777,600 GB**.
- Where providers bill in GiB, GB is converted at 1.0737. AWS "GB" is treated as decimal. This error is under 7% and does not change any conclusion.
- RF = 3 with one replica per AZ (or metro). Clients are spread evenly across the 3 AZs. Without rack awareness, **2/3 of produce bytes and 2/3 of consume bytes cross an AZ**. Replication sends **2P** across AZs.
- Retention is 24 h, which is **8.64 TB per replica** at 100 MB/s. Self-managed disks are provisioned at 1.5× the 3-replica footprint, which is 38.9 TB.
- **Sizing (assumption):** EC2 Kafka uses 6 × m7g.2xlarge brokers plus 3 × m7g.large KRaft controllers. MSK uses 6 × kafka.m7g.2xlarge. Express uses 3 × Express.m7g.2xlarge (62.5 MBps sustained each). WarpStream uses 6 × m7g.2xlarge agents. Datum uses 24 × d1-standard-2, 8 per metro, following Google's rule of thumb of 1 vCPU per 20 MiB/s publish and 80 MiB/s consume, at about 50% utilization.
- Prices exclude support, tax, discounts and committed-use pricing. Hosted options do not include the **customer-side** cross-AZ or PrivateLink charges for reaching the service.

Bytes that cross a zone (or metro) per month at 100 MB/s:

| Flow | Without rack awareness | Follower fetch (KIP-392) | + rack-aware producer (KIP-1123) |
|---|---|---|---|
| Producer→leader (2/3 P) | 172,800 GB | 172,800 | 0 |
| Leader→2 followers (2P) | 518,400 | 518,400 | 518,400 |
| Consumer fetch (2/3 R) | 518,400 | 0 | 0 |
| **Total** | **1,209,600 GB (4.67 P)** | **691,200 (2.67 P)** | **518,400 (2 P)** |

### 5a–5e at 100 MB/s, monthly

| # | Option | Network | Compute and fees | Storage | **Total** | Notes |
|---|---|---|---|---|---|---|
| a | Self-managed Kafka on EC2, 3 AZs, no rack awareness | **$24,192** (1.21 PB × $0.02) | $1,586 | $3,110 gp3 | **$28,889** | Network is **84%** of the bill, which is the "cross-AZ is most of the bill" effect |
| a' | Same, with KIP-392 | $13,824 | $1,586 | $3,110 | **$18,521** | |
| a'' | Same, with KIP-392 and KIP-1123 | $10,368 (replication only) | $1,586 | $3,110 | **$15,065** | This is the floor for classic RF3 across 3 AZs |
| b | MSK provisioned, no rack awareness | $13,824 (client cross-AZ only; replication free) | $3,525 | $3,888 | **$21,237** | |
| b' | MSK with follower fetch | $3,456 | $3,525 | $3,888 | **$10,869** | |
| b'' | MSK with follower fetch and rack-aware producer | ≈$0 | $3,525 | $3,888 | **$7,413** | MSK hides replication, so it **beats self-managed EC2** |
| b-x | MSK Express, 3 × .2xlarge | $13,824 / ≈$0 | $3,525 + $2,592 ($0.01/GB in) | $864 | **$20,805 / $6,981** | Assumes follower fetching works with Express (unverified) |
| b-s | MSK Serverless | – | $25,920 in + $38,880 out + $540 + $324 (300 partitions) | $864 | **$66,528** | Close to the 200 MBps cluster cap |
| c | Confluent Enterprise (2 eCKU) | – | $2,520–3,240 eCKU + $20,736–51,840 data | $691 | **$23.9k–$55.8k** | Data is (P+R) × $0.02–0.05 |
| c | Confluent Freight (2 eCKU) | – | $3,240 + $14,515–31,104 | $259 | **$18.0k–$34.6k** | Relaxed latency |
| c | Confluent Standard (4 eCKU) | – | $2,160 + $36,288–51,840 | $691 | **$39.1k–$54.7k** | |
| c | Redpanda Serverless | – | $72 + $324 + $11,664 write + $31,104 read | $778 | **$43,942** | Throughput limits not checked |
| c | **WarpStream BYOC** (Pro / Fundamentals) | **$0** cross-AZ (agents zone-aligned; S3 transfer in-region is free) | $1,938 writes + $1,500 / $497 cluster + $1,410 agents + about $770 S3 requests* | $199 S3 + $80 WS | **$5,899 / $4,896** | *6 agents × 4 PUT/s = 62 M PUT ($311), GETs about $75, both ×2 for compaction (assumption). Adds about 250–500 ms produce latency. |
| c | AutoMQ BYOC | ≈$0 | $4.3k–10.1k fees + infrastructure (about $2.5k, assumption) | | **about $6.8k–12.6k** | |
| c | Bufstream | ≈$0 | $483 fee (2024 rate) + infrastructure | | **about $3k** (inference) | Rate not verified |
| c | Aiven (new model) | – | network classic $36,288 / diskless $25,920 + compute (unknown, ≥$235) | $864 | **≥$37k / ≥$27k** | |
| c | S2 hosted (Standard / Express) | – | writes $12,070 / $18,105 + reads $36,210 | $402 | **$48.7k / $54.7k** | Per-GiB, priced like serverless |
| c | GCP Managed Kafka (own estimate: 18 vCPU, follower fetch) | $4,828 replication + $1,609 producer | $1,166 | $1,096 | **about $8.7k** | Google's own estimate is **$11K** at 100 MiB/s with 1× fan-out |
| c | GCP Pub/Sub | no zonal fees | 943 TiB × $40 | – | **$37,719** | |
| d | 3 AWS regions, stretched RF3 (1 replica per region), no rack awareness | 1.21 PB × $0.02 (us-east-1↔us-west-2) | | | **$24,192** network (≈$20,160 blended with the $0.01 us-east-2 leg) | Inter-region within the US costs **the same per GB as cross-AZ** ($0.02, sender side only) |
| d' | Same, with follower fetch and rack-aware producer | 2P × $0.02 | | | **$10,368** (≈$8,640 blended) | Plus compute and EBS as in (a), so about **$15k** total |
| d'' | 3 regional RF3 clusters + async mirroring of the full stream to 2 other regions | 3 × 2P × $0.02 cross-AZ + 2P × $0.02 inter-region | | | **$41,472** network | |
| d''' | MSK Replicator to 2 regions | 2P × ($0.08 + $0.02) + $432 | | | **$52,272** on top of 3 MSK clusters | The $0.08/GB processing fee dominates |
| e | **Datum, 3 metros (DFW/IAD/SJC), stretched RF3, no rack awareness** | 1.21 PB × **$0.03** = $36,288 | 24 × $59.62 = $1,431 | **not possible on local disk**; Datum Object Storage at $0.0085/GB-month would be $73 plus unknown request fees | **$37,719** | Free until 2027-02-01 |
| e' | Datum, follower fetch | $20,736 | $1,431 | as above | **$22,167** | |
| e'' | Datum, follower fetch and KIP-1123 | 2P × $0.03 = **$15,552** | $1,431 | as above | **$16,983** | vs AWS 3-AZ (a'') **$15,065** and 3-region (d') about **$15k** |
| e-1 | **Datum, single metro, RF3 across 3 instances** | **$0** (same region is free) | $1,431 | as above | **about $1.5k** | No metro-loss tolerance, and Datum's failure domains within a metro are undocumented |
| e-N | Datum, NATS R3 in one metro + mirrors in 2 other metros | 2P × $0.03 = $15,552 | $1,431 | | **about $17k** | Same bytes as e''. Each remote metro gets one copy. |
| e-Q | Datum, NSQ, consumers stay local | $0 (only remote consumers cost $0.03/GB) | $1,431 | | **about $1.5k** | No replication, so no durability |

**Datum formula** (prices after the beta). Let N = instances, P = produce GB, R = read GB, E = internet-egress GB.

```
monthly = N × 720 × ($0.0504·vCPU + $0.0162·GiB)                       # $59.62 per d1-standard-2
        + $0.03 × [ k·P  + f_p·P + f_c·R ]                             # cross-metro GB (assumed billed once)
        + egress_tiers(E)  (200 GB free, $0.05 → $0.04 → $0.03)
        + $1.00 × ALB_requests/1e6  + NLB (unpriced)  + objstore ($0.0085/GB-month standard; request prices TBD)
k   = remote copies per byte (RF−1 for stretched RF3 = 2; NATS mirrors = #remote metros; NSQ = 0)
f_p = share of producer bytes sent to a remote-metro leader (2/3 without KIP-1123, 0 with)
f_c = share of consumer bytes fetched cross-metro (2/3 leader-only, 0 with KIP-392 or local mirrors)
```

The Datum cross-metro rate at which stretched RF3 with all optimizations matches AWS 3-AZ (a'') is $0.03 × 518,400 GB = $15,552 against AWS network plus disk of $13,478. So Datum is at parity only if cross-metro is **≤ about $0.02/GB** with compute held equal, or if the comparison drops AWS's $3.1k of EBS. Disk is not an option on Datum today **(inference)**.

**Internet fan-out.** If the 3× reads (777.6 TB) go to internet consumers: AWS egress costs **$42,771**, GCP Standard tier **$35,849**, and **Datum $24,918** (assuming the "500 TB+ contact us" band is priced at $0.03). Sending everything (P + R) through an AWS NAT gateway would add **$46,656** in processing alone.

### Same model at 5 MB/s (P = 12,960 GB, R = 38,880 GB, 432 GB per replica per day)

Sizing (assumption): 3 × m7g.large for EC2 (combined KRaft mode), 3 × kafka.m7g.large for MSK, 3 × Express.m7g.large for Express, 3 agents for WarpStream, and 6 × d1-standard-2 for Datum.

| Option | Monthly | Breakdown |
|---|---|---|
| EC2 Kafka, 3 AZs: none / KIP-392 / +KIP-1123 | **$1,541 / $1,023 / $850** | network $1,210 / $691 / $518; compute $176; gp3 $156 |
| MSK: none / follower fetch / +rack-aware producer | **$1,326 / $808 / $635** | brokers $441; storage $194 |
| MSK Express: none / optimized | $1,745 / $1,054 | |
| MSK Serverless | **$3,877** | the $540 cluster-hour floor is large here |
| Confluent Basic / Standard / Enterprise / Freight | **$2.7k / $2.9–3.7k / $3.6–5.9k / $4.0–4.8k** | at this size, $/GB on (P+R) = 51,840 GB dominates |
| Redpanda Serverless | **$2,303** | |
| WarpStream BYOC (Fundamentals / Pro) | **$1,193 / $2,197** | the cluster-minute fee dominates |
| AutoMQ BYOC (fees only) | $494–784 + infrastructure | |
| S2 hosted | **$2,434** | |
| GCP Pub/Sub | **$1,886** | |
| GCP Managed Kafka | about $0.5–1.1K | Google's estimate is $1.1K at 10 MiB/s |
| Aiven new model | ≥ $2.1k (classic) | network $1,814 + compute ≥$235 + storage $43 |
| Synadia Cloud Pro (R3 HA stream) | **about $3.8k** (inference) | $199 + client egress 36,210 GiB × $0.09 + HA storage about $362 |
| **Datum, 3 metros: none / FF / FF+1123** | **$2,172 / $1,394 / $1,135** | network $1,814 / $1,037 / $778; compute $358. 24 h of retention does not fit in RAM. |
| **Datum, single metro** | **about $358** | network $0 |

---

## 6. Architectures that change the bill

| Architecture | Zone/metro bytes per produced byte (fan-out 3) | Other costs it adds | Source / note |
|---|---|---|---|
| Classic Kafka, RF3 across 3 AZs, leader-only | 0.67 + 2 + 2 = **4.67** | – | §5 table |
| + **follower fetching (KIP-392)**, `replica.selector.class=RackAwareReplicaSelector` and `client.rack` | **2.67** (consumer leg goes to 0) | Higher end-to-end latency while the high watermark propagates | [KIP-392](https://cwiki.apache.org/confluence/display/KAFKA/KIP-392:+Allow+consumers+to+fetch+from+closest+replica); 2minutestreaming: *"KIP-392 can basically eliminate ALL of the consumer networking costs"* |
| + **rack-aware producer (KIP-1123)**, Kafka 4.4 `partitioner.rack.aware=true` | **2.0** (keyless records only) | Skewed partitions when producers are unevenly spread | [KIP-1123](https://cwiki.apache.org/confluence/spaces/KAFKA/pages/334760738/KIP-1123+Rack-aware+partitioning+for+Kafka+Producer), kafka.md |
| MSK (any) | Replication is **free**; clients pay cross-AZ | Higher broker-hour price (2.5× EC2 for m7g.2xlarge) | [MSK pricing](https://aws.amazon.com/msk/pricing/) |
| GCP Managed Kafka | Replication is **billed** at $0.01/GiB | | [GMK pricing](https://cloud.google.com/managed-service-for-apache-kafka/pricing) |
| **Diskless / object-store Kafka** (WarpStream, AutoMQ, Bufstream, Aiven diskless, Confluent Freight, KIP-1150) | **≈0** cross-AZ (S3 is multi-AZ and in-region S3↔EC2 transfer is free) | S3 PUT at $0.005 per 1,000: **one writer flushing every 250 ms costs $51.84/month** in PUTs. At a 50 ms flush (s2-lite's S3 default) it costs **$259/month per writer**. On Express One Zone, PUTs are 4.4× cheaper but uploads add $0.0032/GB ($829/month at 100 MB/s). Latency rises to about 250–500 ms p50 / 0.5–1 s p99. | Price List S3; [WarpStream](https://www.warpstream.com/pricing); s2.md |
| **NATS** stream R3 in the home metro + **mirrors** elsewhere | **1 copy per remote metro**, asynchronous | Intra-metro R3 traffic is free on Datum. Mirrors give local reads. | nats.md. Synadia's gateway rate of $0.02/GiB shows the same shape. |
| NATS R3 stretched over 3 metros | 2 (same as Kafka) | WAN RTT on every PubAck | nats.md |
| **NSQ** | **0** replication; only remote consumers cross | No durability, and messages are lost on instance replacement (no disks on Datum) | nsq.md |
| **S2** | Replication is done by the object store (S3 Standard across 3 AZs; hosted Express is a quorum of 3 S3 Express One Zone buckets) | Hosted: per-GiB write and read fees. Self-hosted on Datum: every append goes to an **external** bucket, so it pays Datum internet egress ($0.03–0.05/GB) **plus** the bucket provider's egress on reads (AWS: $0.05–0.09/GB). That is uneconomic until Datum Object Storage ships with request pricing. | [s2 pricing](https://s2.dev/pricing.md), s2.md |
| Pub/Sub | No zonal fees at all | $40/TiB on every byte in and out | [Pub/Sub](https://cloud.google.com/pubsub/pricing) |

---

## 7. Where Datum could win, and where it can't yet

**Could win:**
1. **Within one metro, everything on the network is free.** Datum has no AZ tax. A single-metro RF3 cluster with 3× fan-out pays $0 network, while AWS pays $10.4k–24.2k/month at 100 MB/s (or $0.5–1.2k at 5 MB/s). Edge-local and single-metro topics are where Datum is clearly cheapest.
2. **Internet egress** costs $0.05→$0.03/GB with 200 GB free, against AWS's $0.09→$0.05 and GCP Premium's $0.12→$0.08. For streams consumed over the internet, this saves about **42%** against AWS at 777 TB/month. Ingress is free.
3. **No per-GB load balancer, NAT or PrivateLink fees.** The ALB is $1 per million requests with no GB meter. The NLB is unpriced so far. On AWS, NAT processing alone is $0.045/GB.
4. **Async multi-metro designs** (NATS mirrors, Kafka with local consumers and rack-aware producers, NSQ with local consumers) keep cross-metro bytes at (#remote metros) × P. Those are the only bytes Datum bills.
5. **Free until 2027-02-01**, which suits a lab or benchmark now.

**Can't win yet:**
1. **The inter-metro rate of $0.03/GB is 1.5× AWS cross-AZ ($0.02) and 1.5–3× AWS US inter-region ($0.01–0.02)**, and 1.5× GCP's North America inter-region rate ($0.02/GiB). Synchronous RF3 stretched across metros costs more on Datum than the AWS 3-AZ equivalent: $16,983 against $15,065 at 100 MB/s, even with all client optimizations.
2. **No persistent disks, and only 1 vCPU / 2 GiB instances.** 24 h of retention (8.64 TB per replica) cannot be stored, so every design needs object storage. Datum's own object store is "Soon", with no request prices published. An external store adds egress both ways.
3. **Compute costs more per unit.** A 2 vCPU / 8 GiB shape costs $0.2304/h on Datum against $0.0816 for m7g.large (2.8×). A 2 vCPU / 4 GiB shape costs $0.1656 against $0.0725 for c7g.large (2.3×). For network-bound brokers this is small next to transfer costs, but it adds up at scale.
4. **Preview status.** Compute and gVPC are v1alpha. The NLB is early access with no price and no IPv4 price. There are only three metros and no SLA. It is unclear whether "cross-region" is charged on one side or both. If both, the network part of the 100 MB/s rows (e) doubles, putting those totals at about $32.5k–74k.
5. **Diskless and hosted options already remove AWS's cross-AZ tax.** WarpStream BYOC is about $5–6k/month at 100 MB/s, and MSK with follower fetching is about $7–11k. Datum's multi-metro answer has to beat those, not naive EC2 Kafka.
