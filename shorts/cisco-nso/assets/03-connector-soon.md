# Soon: devices on a LAN, through a Connector

Mermaid version of [03-connector-soon.png](03-connector-soon.png).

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
  subgraph LAN["your lab or site (IPv4)"]
    direction TB
    sw["switch / router<br/>192.168.1.5"]:::cream
    cn["Datum Connect<br/>Connector"]:::soon
  end
  subgraph N["Datum network"]
    nso["NSO<br/>device address =<br/>fd20:db8:4c::a:c0a8:105"]:::lime
  end
  sw --- cn
  cn -.->|"not yet run<br/>TCP and UDP"| nso
  classDef navy fill:#0C1D31,stroke:#0C1D31,color:#F6F5F1
  classDef pink fill:#EBCFD2,stroke:#B5605E,color:#0C1D31
  classDef lime fill:#E6F59B,stroke:#7C8A2E,color:#0C1D31
  classDef cream fill:#F6F5F1,stroke:#8A8E99,color:#0C1D31
  classDef soon fill:#FBFAF7,stroke:#8A8E99,color:#0C1D31,stroke-dasharray:5 4

```

*Planned, not run: the Connector makes a LAN device appear to NSO as an IPv6 address on the Datum network (the docs' own example address). See the reference, section 14.*
