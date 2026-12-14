"""Provenant schema -> FIBO (EDM Council Financial Industry Business Ontology) mapping.

Every `verified=True` IRI was read on 2026-12-14 in the module RDF that `verified_in` names, served by
spec.edmcouncil.org. FIBO itself imports some core classes (Organization, LegalEntity, RegulatoryAgency) from OMG
Commons; those keep their omg.org IRI, exactly as FIBO uses it. `iri=None` means no FIBO term fits: the export
then uses `fallback` (schema.org or W3C PROV-O). Nothing here claims a mapping we did not open and read.
"""

from __future__ import annotations

from typing import Any, NamedTuple

FIBO = "https://spec.edmcouncil.org/fibo/ontology/"
_RDF = FIBO + "master/latest/"  # module RDF the IRIs were read from

PREFIXES: dict[str, str] = {
    "fibo-be-le-lp": FIBO + "BE/LegalEntities/LegalPersons/",
    "fibo-be-le-lei": FIBO + "BE/LegalEntities/LEIEntities/",
    "fibo-be-oac-exec": FIBO + "BE/OwnershipAndControl/Executives/",
    "fibo-be-oac-cown": FIBO + "BE/OwnershipAndControl/CorporateOwnership/",
    "fibo-fnd-aap-ppl": FIBO + "FND/AgentsAndPeople/People/",
    "fibo-fnd-org-fm": FIBO + "FND/Organizations/FormalOrganizations/",
    "fibo-fnd-oac-own": FIBO + "FND/OwnershipAndControl/Ownership/",
    "fibo-fnd-rel-rel": FIBO + "FND/Relations/Relations/",
    "fibo-fnd-pas-pas": FIBO + "FND/ProductsAndServices/ProductsAndServices/",
    "cmns-org": "https://www.omg.org/spec/Commons/Organizations/",
    "cmns-rga": "https://www.omg.org/spec/Commons/RegulatoryAgencies/",
    "schema": "https://schema.org/",
    "prov": "http://www.w3.org/ns/prov#",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "pv": "urn:provenant:",
}


class Term(NamedTuple):
    iri: str | None  # FIBO (or FIBO-imported OMG Commons) IRI, None = unmapped
    label: str
    verified: bool
    verified_in: str | None  # module RDF where the IRI was read
    fallback: str | None = None  # schema.org / PROV-O IRI used when iri is None
    note: str = ""


def _t(prefix: str, local: str, module: str, note: str = "") -> Term:
    return Term(PREFIXES[prefix] + local, local, True, _RDF + module + "/", None, note)


def _none(fallback: str | None, note: str) -> Term:
    return Term(None, "", False, None, fallback, note)


_S = PREFIXES["schema"]

# One entry per schema.ENTITY_TYPES name.
ENTITY_TYPES: dict[str, Term] = {
    "Organization": _t(
        "cmns-org", "Organization", "FND/Organizations/FormalOrganizations", "OMG Commons, imported by FIBO"
    ),
    "Publisher": _none(_S + "NewsMediaOrganization", "FIBO has no news-media class"),
    "Person": _t("fibo-fnd-aap-ppl", "Person", "FND/AgentsAndPeople/People"),
    "Product": _t("fibo-fnd-pas-pas", "Product", "FND/ProductsAndServices/ProductsAndServices"),
    "Event": _none(_S + "Event", "no generic news-event class found in FIBO"),
    "Location": _none(_S + "Place", "FND/Places/Locations served no classes when read"),
    "Metric": _none(_S + "QuantitativeValue", "FIBO measures are instrument-specific; no generic metric"),
    "Article": _none(_S + "NewsArticle", "FIBO has no article / news class"),
}

# One entry per schema.RELATION_TYPES type, plus CONTROLS (governance.OWNERSHIP_RELS reads it).
RELATIONS: dict[str, Term] = {
    "OWNS": _t("fibo-fnd-oac-own", "owns", "FND/OwnershipAndControl/Ownership"),
    "CONTROLS": _t("fibo-fnd-rel-rel", "controls", "FND/OwnershipAndControl/Control"),
    "CEO_OF": _t(
        "fibo-be-oac-exec", "isOfficerOf", "BE/OwnershipAndControl/Executives", "role class: ChiefExecutiveOfficer"
    ),
    "WORKS_FOR": _t("fibo-fnd-org-fm", "isEmployedBy", "FND/Organizations/FormalOrganizations"),
    "PLAYS_FOR": _t(
        "fibo-fnd-org-fm", "isEmployedBy", "FND/Organizations/FormalOrganizations", "approximate: athlete contract"
    ),
    "COACHES": _t(
        "fibo-fnd-org-fm", "isEmployedBy", "FND/Organizations/FormalOrganizations", "approximate: coach contract"
    ),
    "ACQUIRED": _none(None, "FIBO models the resulting ownership (owns), not the acquisition event"),
    "INVESTED_IN": _none(None, "FIBO has an Investor class (OwnershipParties); no direct property verified"),
    "SUED": _none(None, "no litigation class or property found in FIBO"),
    "REGULATES": _none(None, "RegulatoryAgency class exists (cmns-rga); no 'regulates party' property verified"),
    "FOUNDED": _none(_S + "founder", "no founder property found in FIBO; schema.org founder is the inverse"),
    "PARTNERED_WITH": _none(None, "no partnership property found in FIBO"),
    "COMPETES_WITH": _none(None, "no competitor property in FIBO"),
    "LAUNCHED": _none(None, "no product-launch property in FIBO"),
    "LOCATED_IN": _none(_S + "location", "FIBO addresses are legal/registered addresses, not news locations"),
    "HAS_STATUS": _none(None, "free-text status, no FIBO equivalent"),
    "HAS_METRIC": _none(None, "no generic metric property in FIBO"),
    "DEFEATED": _none(None, "sports result, outside FIBO scope"),
    "PARTICIPATED_IN": _none(None, "no generic event participation property found in FIBO"),
    "REPORTED": _none(None, "speech act, outside FIBO scope"),
    "PUBLISHED": _none(_S + "publisher", "provenance skeleton; schema.org publisher is the inverse"),
    "MENTIONS": _none(_S + "mentions", "provenance skeleton"),
    "RELATED_TO": _none(None, "untyped link"),
    "CO_MENTIONED": _none(None, "provenance skeleton"),
}

# Classes the object model uses beyond the extraction schema (all read in the named module).
CLASSES: dict[str, Term] = {
    "LegalEntity": _t("cmns-org", "LegalEntity", "BE/LegalEntities/LegalPersons", "OMG Commons, imported by FIBO"),
    "LegalEntityIdentifier": _t("fibo-be-le-lei", "LegalEntityIdentifier", "BE/LegalEntities/LEIEntities"),
    "Supplier": _t("fibo-fnd-pas-pas", "Supplier", "FND/ProductsAndServices/ProductsAndServices"),
    "ChiefExecutiveOfficer": _t("fibo-be-oac-exec", "ChiefExecutiveOfficer", "BE/OwnershipAndControl/Executives"),
    "CorporateOfficer": _t("fibo-be-oac-exec", "CorporateOfficer", "BE/OwnershipAndControl/Executives"),
    "BeneficialOwner": _t("fibo-be-oac-cown", "BeneficialOwner", "BE/OwnershipAndControl/CorporateOwnership"),
    "RegulatoryAgency": _t(
        "cmns-rga", "RegulatoryAgency", "FBC/FunctionalEntities/RegulatoryAgencies", "OMG Commons, imported by FIBO"
    ),
    "SanctionDesignation": _none(_S + "Thing", "no sanctions class found in FIBO (searched 2026-12-14)"),
}


def type_iri(term: Term) -> str:
    """The IRI an export writes: FIBO when mapped, else the fallback, else a Provenant URN."""
    return term.iri or term.fallback or PREFIXES["pv"] + (term.label or "Thing")


def relation_iri(rel: str) -> str:
    t = RELATIONS.get(rel)
    return (t.iri or t.fallback) if t and (t.iri or t.fallback) else PREFIXES["pv"] + "rel/" + rel


def table() -> dict[str, Any]:
    """The mapping as plain JSON, with coverage counts."""

    def rows(d: dict[str, Term]) -> list[dict[str, Any]]:
        return [{"provenant": k, **v._asdict()} for k, v in d.items()]

    mapped = sum(1 for d in (ENTITY_TYPES, RELATIONS) for t in d.values() if t.iri)
    return {
        "entity_types": rows(ENTITY_TYPES),
        "relations": rows(RELATIONS),
        "classes": rows(CLASSES),
        "coverage": {"mapped": mapped, "total": len(ENTITY_TYPES) + len(RELATIONS)},
        "source": "https://spec.edmcouncil.org/fibo/ (FIBO master/latest, read 2026-12-14)",
    }
