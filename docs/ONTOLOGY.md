# Provenant ontology layer

## What this is

The owner asked: "use ontology, reverse-engineer all its capabilities and integrate it in the harness".
We read this request in two parts:

1. Ground the Provenant graph schema in FIBO. FIBO is the Financial Industry Business Ontology of the
   EDM Council (https://spec.edmcouncil.org/fibo/).
2. Take the proven capabilities of commercial ontology platforms and build each one on Provenant. We read the
   public Palantir Foundry Ontology documentation to get the capability list. We copy no text from it.
   Provenant has no affiliation with Palantir or with the EDM Council.

The layer adds a typed view over data that already exists. It does not add a new store. It never writes to
HydraDB. It uses 0 LLM tokens.

Code: `src/provenant/ontology/` (`fibo.py`, `model.py`, `entity360.py`, `export.py`) and
`src/provenant/mcp_ontology.py`. Tests: `tests/test_ontology.py`.

## FIBO mapping

We read each IRI below in the module RDF on spec.edmcouncil.org on 2026-12-14
(`https://spec.edmcouncil.org/fibo/ontology/master/latest/<module>/`). FIBO imports some core classes from
OMG Commons. Those classes keep their omg.org IRI, as FIBO uses them. `fibo.py` stores the module for each IRI.

### Entity types

| Provenant type | FIBO term | Status |
|---|---|---|
| Organization | `cmns-org:Organization` (OMG Commons, imported by FIBO FND/Organizations/FormalOrganizations) | verified |
| Person | `fibo-fnd-aap-ppl:Person` | verified |
| Product | `fibo-fnd-pas-pas:Product` | verified |
| Publisher | none. Fallback `schema:NewsMediaOrganization` | unmapped |
| Event | none. Fallback `schema:Event` | unmapped |
| Location | none. Fallback `schema:Place` | unmapped |
| Metric | none. Fallback `schema:QuantitativeValue` | unmapped |
| Article | none. Fallback `schema:NewsArticle` | unmapped |

### Relations

| Provenant relation | FIBO property | Status |
|---|---|---|
| OWNS | `fibo-fnd-oac-own:owns` | verified |
| CONTROLS | `fibo-fnd-rel-rel:controls` (read in FND/OwnershipAndControl/Control) | verified |
| CEO_OF | `fibo-be-oac-exec:isOfficerOf` (role class `ChiefExecutiveOfficer`) | verified |
| WORKS_FOR | `fibo-fnd-org-fm:isEmployedBy` | verified |
| PLAYS_FOR, COACHES | `fibo-fnd-org-fm:isEmployedBy` | verified, approximate |
| ACQUIRED | none. FIBO models the resulting ownership, not the deal | unmapped |
| INVESTED_IN | none. FIBO has the class `Investor`, but we did not verify a property | unmapped |
| SUED | none. We found no litigation term | unmapped |
| REGULATES | none. `cmns-rga:RegulatoryAgency` exists, but no "regulates party" property | unmapped |
| FOUNDED | none. Fallback `schema:founder` (inverse) | unmapped |
| LOCATED_IN | none. Fallback `schema:location` | unmapped |
| PUBLISHED, MENTIONS | none. Fallback `schema:publisher`, `schema:mentions` | unmapped |
| PARTNERED_WITH, COMPETES_WITH, LAUNCHED, HAS_STATUS, HAS_METRIC, DEFEATED, PARTICIPATED_IN, REPORTED, RELATED_TO, CO_MENTIONED | none | unmapped |

Coverage: 9 of 32 terms map to a verified FIBO term. That is 3 of 8 entity types and 6 of 24 relations
(the 23 schema relations plus CONTROLS). `fibo.table()["coverage"]` reports the same count. The test suite fails if a schema term is missing from the table.

### Extra classes the object model uses

`cmns-org:LegalEntity`, `fibo-be-le-lei:LegalEntityIdentifier`, `fibo-fnd-pas-pas:Supplier`,
`fibo-be-oac-exec:ChiefExecutiveOfficer`, `fibo-be-oac-exec:CorporateOfficer`,
`fibo-be-oac-cown:BeneficialOwner`, `cmns-rga:RegulatoryAgency`. All verified.
Sanctions: we found no sanctions class in FIBO. `SanctionDesignation` stays unmapped.

## Capabilities from ontology platforms

| Capability | Provenant implementation | Status |
|---|---|---|
| Object types | `model.OBJECT_TYPES`: LegalEntity, Person, Vendor, SanctionDesignation, NewsEvent, Decision, EvidenceRecord. Each names its FIBO class and its backing store. | done |
| Properties | Each object type lists its properties. The entity card fills them from HydraDB. | done |
| Shared properties / interfaces | Not built. All object types share one card shape. | not yet |
| Link types | `model.LINK_TYPES`: owns, controls, officer_of, employed_by, sued_by, acquired, regulated_by, designated_on, evidenced_by, decided_in. Each lists the graph relations that realise it. | done |
| Action types with parameters | approve_release, escalate, keep_watching, close_false_alarm, reject. Parameters: ticket_id, reviewer_id, reason, human_confirmed. | done |
| Action validation (submission criteria) | `model.validate_action`: known action, ticket id present, reason of 10+ characters, human_confirmed true. | done |
| Action permissions | Rule: a human reviewer only, never an AI host. An AI-like reviewer id is rejected. Actions are not MCP tools. | done |
| Action writeback and log | Each action calls `Harness.record_disposition`. That call updates the ticket and appends a hash-chained audit record. | done |
| Action side effects (notify, webhook) | Not built. | not yet |
| Functions | Read-only functions: `entity_card`, `to_jsonld`, `describe`. The governance engine runs as a function inside the card (adverse rules). | done |
| Object view (360 page) | `entity_card(name)`: canonical name, FIBO type, aliases, current and superseded facts with dates, ownership chain (3 hops up), officers, adverse rules, sanctions result, decisions. | done |
| Time travel / versioned facts | Current vs superseded facts. Each superseded fact names the fact that replaced it. | done |
| Lineage / provenance | Each fact carries its relation id, revision and source articles (title, url, date, publisher, quote). Each decision carries its audit record hash. JSON-LD export uses `prov:wasDerivedFrom`. | done |
| Roles over the whole ontology | Not built. Tenants separate data, but they are not access control. | not yet |
| Standard export | JSON-LD with FIBO IRIs. schema.org and PROV-O cover the gaps. | done (Turtle not built) |

## How to call it

MCP tools (all read-only, 0 LLM tokens):

- `provenant_entity_card(name)`
- `provenant_ontology()`
- `provenant_export_entity(name, format="jsonld")`

## Limits

- Lineage needs SelfGraph Evidence nodes. A fact with no stored Evidence node has an empty lineage list. The card
  then sets `lineage_complete` to false. The card does not invent a source.
- Audit hashes exist for decisions only. The audit chain does not record single graph facts.
- The ownership chain follows current OWNS and CONTROLS edges upward only. It stops after 3 hops. The news graph
  rarely holds ownership edges, so most chains are short or empty.
- Entity lookup uses SelfGraph search. A name with no exact match returns the top-ranked entity.
- The card reads names and Evidence nodes for at most 60 linked ids.
- The LEI property exists in the model, but Provenant has no LEI data yet. The value is always empty.
- Decisions match on the ticket summary text. A ticket that does not name the entity is not found.
- Sanctions screening is name-based. A strong match always needs a human decision.
- Nine schema terms map to FIBO. The rest are unmapped on purpose: FIBO covers finance, not news events.
