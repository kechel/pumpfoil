# Network agreement of the Pumpfoil network — version nv-4 (9 Dec 2026)

Every operator of a node accepts this agreement before the node is added to the signed server list. The acceptance is
recorded in the operator manifest (version, SHA-256 of this text in German and English, time), which the node signs with
its key. The German and English versions have the same content.

## 1. Terms

- **Node:** a server running the Pumpfoil software, named after its host name, with its own Ed25519 key.
- **Home:** the node where a rider has their account. **Operator:** whoever runs a node.
- **Server list:** directory of the nodes with their keys, manifest references and blocks. It is only valid with
  signatures of at least two of the three root keys; the issuer keeps them offline.
- **Levels:** 1 leaderboards and figures, 2 session details, 3 encrypted backup, 4 mirror, 5 own standby server of the
  same operator.

## 2. Joining and manifest

1. The operator publishes a complete manifest at `/fed/v1/manifest`: name, privacy contact, jurisdiction, hosting
   country, offered levels, readiness for a data processing agreement and — outside the EU/EEA — the basis for the
   transfer (section 9).
2. The node's key is checked over a second channel before it enters the server list. From then on only the key in the
   list counts for this node.
3. If manifest details change (operator, contact, country), the operator updates the manifest right away; the server
   list is reissued with the new reference.

## 3. Roles

- Each operator is responsible for the data of their own riders. A node that receives data from other nodes (levels 1
  and 2, network-wide events, messages, comments) uses it as a controller of its own only for the purposes in section 4.
- Levels 3 and 4 (backup, mirror) are processing on behalf of the home: between different operators only with a data
  processing agreement (DPA) in place; the node blocks these levels technically without a DPA record.
- Level 5 exists only between nodes of the same operator; if both are in the server list, the operator there must be
  the same.
- Watch fallback: a node that stores recordings for a rider's home does not analyse them, hands them only to the home
  and deletes them afterwards, at the latest after 30 days.

## 4. Purpose and limits

1. Received data is used only for display in the network: leaderboards, records, feed, spot maps, performance board,
   session pages, teams, federation-wide events and interaction between riders.
2. No disclosure to third parties outside the network, no selling, no advertising profiles, no analysis of individual
   riders beyond what the display needs. A node's REST interface serves only that node's own operator (such as its app
   or website), never third parties. It also gives the operator data from other nodes, but only for display to its
   riders under 4.1, for example leaderboards, the performance board or session pages with riders from other nodes.
3. What arrives signed is what counts: entries are not altered and are only accepted with a valid proof from the home.
4. Attribution stays visible: every node shows the supplied fields device and source unchanged on the session page
   (“Recorded with … on …”) and passes them on whenever it passes data on (REST, export, images). Where it shows data
   from a manufacturer's devices, it follows that manufacturer's attribution rules, for Garmin watches for example
   “Garmin [device model]”. No node removes or alters these details.

## 5. Consent and technology

- A rider's data only leaves with their yes; without it there is no interaction across servers.
- Under 16 nothing leaves the node (except to a standby server of the same operator).
- Heart rate only with the rider's explicit tick; location and exact start time as the rider chose. Every node keeps
  to these choices for data it relays or shows as well.

## 6. Deletion

1. Every node applies deletion markers at the next sync, at the latest after 72 hours.
2. If there has been no valid inventory list for an origin for 7 days, the node deletes its data.
3. On leaving, on blocking and on a block via the server list the node deletes all data of the nodes concerned; the
   leaving node deletes all data of other nodes' riders.

## 7. Shared analysis

All nodes compute with the analysis of the version in force (announced in the server list, at least 7 days ahead, not
during a running federation-wide event, 30 days transition). Differing analyses do not count in shared rankings.

## 8. Security and incidents

1. TLS is mandatory; the node follows the hardening checklist (KNOTEN-HAERTEN.md). The private node key never leaves
   the node.
2. Updates only from packages released in the signed package list (paket-pruefen.py).
3. A data breach affecting riders of other nodes is reported by the operator to their homes via the privacy contact in
   their manifest within 24 hours of becoming aware of it.

## 9. Nodes outside the EU/EEA

1. Jurisdiction and hosting country are stated in the manifest. If either is outside the EU/EEA, the basis for the
   transfer is mandatory: adequacy decision, standard contractual clauses, binding corporate rules or another basis
   described in words. Without it the node does not store a manifest and is not added to the server list.
2. The basis must be in place before data flows; the operator keeps the proof ready for the operators of the other
   nodes.
3. Riders see “server in <country>, outside the EU” in the network view and with the recipients of their data.

## 10. Data subjects and moderation

1. Every node has an imprint and a privacy policy with the sections on the federation.
2. Requests about data of other nodes' riders (access, deletion, correction) are forwarded to their home, and its
   deletion markers are applied.
3. Comments and messages are stored on the node where they are posted and are moderated there.

## 11. Block, leaving, changes

1. The issuer of the server list can block a node or key immediately in an emergency. The operator can leave at any
   time (section 6.3).
2. A new version of this agreement is published under a new identifier and applies to a node only once it is accepted
   in its manifest. Nodes that have not accepted it 30 days after publication may be removed from the server list.
