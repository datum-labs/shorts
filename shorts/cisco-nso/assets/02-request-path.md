# The path from a browser to a device

Mermaid version of [02-request-path.png](02-request-path.png).

```mermaid
---
config:
  theme: base
  flowchart:
    wrappingWidth: 300
    padding: 10
    subGraphTitleMargin:
      top: 8
      bottom: 14
  themeVariables:
    fontFamily: "DejaVu Sans, Verdana, sans-serif"
    fontSize: "16px"
    primaryColor: "#F6F5F1"
    primaryTextColor: "#0C1D31"
    primaryBorderColor: "#0C1D31"
    lineColor: "#2F3F48"
    clusterBkg: "#FBFAF7"
    clusterBorder: "#B9B5AC"
    labelBackground: "#F6F5F1"
    edgeLabelBackground: "#F6F5F1"
    mainBkg: "#F6F5F1"
---
flowchart TB
  you["you<br/>browser or curl"]:::cream
  alb["HTTPS URL<br/>HTTPProxy + WAF"]:::navy
  subgraph N[" "]
    direction LR
    nso["NSO 6.7 · cnso-lab<br/>us-east-1<br/>(inside one Datum network)"]:::lime
    d1["simulated Cisco IOS<br/>us-east-1"]:::cream
    d2["simulated Cisco IOS<br/>us-west-1"]:::cream
  end
  you -->|"① HTTPS"| alb
  alb -->|"② HTTP :8080"| nso
  nso -->|"③ name → private IPv6<br/>④ SSH :10022 · 7 ms"| d1
  nso -->|"③ name → private IPv6<br/>④ SSH :10022 · 73 ms"| d2
  classDef navy fill:#0C1D31,stroke:#0C1D31,color:#F6F5F1
  classDef pink fill:#EBCFD2,stroke:#B5605E,color:#0C1D31
  classDef lime fill:#E6F59B,stroke:#7C8A2E,color:#0C1D31
  classDef cream fill:#F6F5F1,stroke:#8A8E99,color:#0C1D31
  classDef soon fill:#FBFAF7,stroke:#8A8E99,color:#0C1D31,stroke-dasharray:5 4

```

*Numbers match the walk-through in the story. NSO answers on one HTTPS URL; the devices have no public address.*
