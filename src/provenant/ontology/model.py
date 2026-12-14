"""Object, link and action types: the typed layer an analyst (or a host AI) sees over the Provenant graph.

Object types and link types only DESCRIBE data that already lives in HydraDB, the sanctions namespace and the
tickets table. Action types are the only writes, and each one delegates to Harness.record_disposition (which
writes the ticket and the hash-chained audit record). Permission rule for every action: a human reviewer only,
never an AI host. Actions are not exposed as MCP tools.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from ..harness import _AI_REVIEWER, HarnessError
from . import fibo

if TYPE_CHECKING:
    from ..harness import Harness

MIN_REASON_CHARS = 10  # same floor as Harness.record_disposition
PERMISSION = "human reviewer only; never an AI host (reviewer id must not name an AI, human_confirmed must be true)"


@dataclass(frozen=True)
class ObjectType:
    name: str
    fibo_class: str  # key into fibo.ENTITY_TYPES or fibo.CLASSES
    backed_by: str
    properties: tuple[str, ...]


@dataclass(frozen=True)
class LinkType:
    name: str
    source: str
    target: str
    relations: tuple[str, ...]  # schema.RELATION_TYPES names that realise it; () = not a graph relation
    inverse: bool = False  # True: the graph edge points target -> source


@dataclass(frozen=True)
class ActionType:
    name: str
    disposition: str  # store.DISPOSITIONS value written
    description: str
    parameters: tuple[str, ...] = ("ticket_id", "reviewer_id", "reason", "human_confirmed")
    permission: str = PERMISSION


OBJECT_TYPES: tuple[ObjectType, ...] = (
    ObjectType(
        "LegalEntity",
        "LegalEntity",
        "HydraDB Entity (Organization)",
        ("canonical_name", "aliases", "lei", "facts", "ownership_chain", "officers"),
    ),
    ObjectType("Person", "Person", "HydraDB Entity (Person)", ("canonical_name", "aliases", "facts")),
    ObjectType(
        "Vendor",
        "Supplier",
        "LegalEntity named in the tenant critical_vendors list (governance)",
        ("canonical_name", "critical"),
    ),
    ObjectType(
        "SanctionDesignation",
        "SanctionDesignation",
        "HydraDB namespace `sanctions` (OpenSanctions)",
        ("listed_name", "lists", "programs", "score"),
    ),
    ObjectType(
        "NewsEvent",
        "Event",
        "HydraDB relation with event_time, read with its Evidence nodes",
        ("relation", "event_time", "current", "lineage"),
    ),
    ObjectType(
        "Decision",
        "Decision",
        "SQLite tickets table + audit chain",
        ("ticket_id", "status", "disposition", "reviewer", "rules", "audit_record_hash"),
    ),
    ObjectType(
        "EvidenceRecord",
        "Article",
        "SelfGraph Evidence node -> source article (manifest)",
        ("source_id", "title", "url", "published_at", "quote"),
    ),
)

LINK_TYPES: tuple[LinkType, ...] = (
    LinkType("owns", "LegalEntity", "LegalEntity", ("OWNS",)),
    LinkType("controls", "LegalEntity", "LegalEntity", ("CONTROLS",)),
    LinkType("officer_of", "Person", "LegalEntity", ("CEO_OF",)),
    LinkType("employed_by", "Person", "LegalEntity", ("WORKS_FOR", "PLAYS_FOR", "COACHES")),
    LinkType("sued_by", "LegalEntity", "LegalEntity", ("SUED",), inverse=True),
    LinkType("acquired", "LegalEntity", "LegalEntity", ("ACQUIRED",)),
    LinkType("regulated_by", "LegalEntity", "LegalEntity", ("REGULATES",), inverse=True),
    LinkType("designated_on", "LegalEntity", "SanctionDesignation", ()),
    LinkType("evidenced_by", "NewsEvent", "EvidenceRecord", ()),
    LinkType("decided_in", "LegalEntity", "Decision", ()),
)

ACTION_TYPES: tuple[ActionType, ...] = (
    ActionType("approve_release", "APPROVE_RELEASE", "Approve the held answer for release."),
    ActionType("escalate", "ESCALATE_REGULATORY_LEGAL", "Send the case to regulatory / legal review."),
    ActionType("keep_watching", "ENHANCED_MONITORING", "Keep the subject under enhanced monitoring."),
    ActionType("close_false_alarm", "CLOSE_FALSE_POSITIVE", "Close the ticket as a false positive."),
    ActionType("reject", "REJECT_OR_EXIT", "Reject the relationship or exit it."),
)
_ACTIONS = {a.name: a for a in ACTION_TYPES}
LINK_OF_RELATION = {r: lt for lt in LINK_TYPES for r in lt.relations}


def validate_action(action: str, ticket_id: str, reviewer_id: str, reason: str, human_confirmed: bool) -> ActionType:
    """Raise HarnessError on any broken rule; return the action type when every rule holds."""
    at = _ACTIONS.get(action)
    if at is None:
        raise HarnessError(f"unknown action {action!r}; one of {sorted(_ACTIONS)}")
    if not str(ticket_id or "").strip():
        raise HarnessError("ticket_id is required")
    if not str(reviewer_id or "").strip() or _AI_REVIEWER.search(reviewer_id):
        raise HarnessError("reviewer_id must identify a human reviewer, not an AI host")
    if len(str(reason or "").strip()) < MIN_REASON_CHARS:
        raise HarnessError(f"reason must be at least {MIN_REASON_CHARS} characters")
    if human_confirmed is not True:
        raise HarnessError("human_confirmed must be true: a human reviewer must sign off")
    return at


def apply_action(
    h: Harness, action: str, ticket_id: str, reviewer_id: str, reason: str, human_confirmed: bool = False
) -> dict[str, Any]:
    """Validate, then write through the one existing path (ticket update + audit record)."""
    at = validate_action(action, ticket_id, reviewer_id, reason, human_confirmed)
    return {"action": at.name, **h.record_disposition(ticket_id, at.disposition, reviewer_id, reason, True)}


def _fibo_of(key: str) -> dict[str, Any]:
    t = fibo.ENTITY_TYPES.get(key) or fibo.CLASSES.get(key)
    if t is None:
        return {"iri": None, "verified": False, "fallback": fibo.PREFIXES["prov"] + "Activity"}
    return {"iri": t.iri, "label": t.label, "verified": t.verified, "fallback": t.fallback}


def describe() -> dict[str, Any]:
    """The whole ontology as JSON: object, link and action types plus the FIBO table."""
    return {
        "object_types": [{**asdict(o), "fibo": _fibo_of(o.fibo_class)} for o in OBJECT_TYPES],
        "link_types": [
            {**asdict(lt), "fibo_property": [fibo.relation_iri(r) for r in lt.relations]} for lt in LINK_TYPES
        ],
        "action_types": [asdict(a) for a in ACTION_TYPES],
        "fibo_mapping": fibo.table(),
        "note": "Actions write only through Harness.record_disposition; they are not callable over MCP.",
    }
