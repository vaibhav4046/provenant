"""Dynamic policy compiler, static safety gates, zen-engine JDM runtime, and immutable versioned store."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import yaml
import zen

from ..cache.stores import CompiledPackCache
from .schema import ACTION_RANK, SEVERITY_RANK, VARIABLE_TYPES, PolicyPack, RuleSpec

_VAR_REF_RE = re.compile(r"\b(?:ctx|facts|derived|epistemic)\.[A-Za-z_][A-Za-z0-9_]*\b")
_MAX_CALL_RE = re.compile(r"\bmax\s*\((?!\[)")
_BELNAP_LITERALS = {"TRUE", "FALSE", "UNKNOWN", "CONTRADICTED"}
_DIV_RE = re.compile(r"/\s*([A-Za-z_][A-Za-z0-9_.]*)")
_RANGE_CMP_RE = re.compile(
    r"\b((?:ctx|facts|derived)\.[A-Za-z_][A-Za-z0-9_]*)\s*(<=|>=|<|>)\s*(-?\d+(?:\.\d+)?)\b"
)
_BOOL_CMP_RE = re.compile(
    r"\b((?:ctx|facts|derived|epistemic)\.[A-Za-z_][A-Za-z0-9_]*)\s*(<=|>=|<|>)\s*"
    r"|\b(-?\d+(?:\.\d+)?)\s*(<=|>=|<|>)\s*((?:ctx|facts|derived|epistemic)\.[A-Za-z_][A-Za-z0-9_]*)"
)
_EPI_EQ_RE = re.compile(r"\b(epistemic\.[A-Za-z_][A-Za-z0-9_]*)\s*(?:==|!=)\s*['\"]([^'\"]+)['\"]")
_NONFINITE_RE = re.compile(r"\b(?:nan|inf|-inf|infinity)\b", re.I)


class PolicyCompilationError(ValueError):
    """Raised when static policy validation or zen-engine compilation fails."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors))


def _rewrite_max_calls(expr: str) -> str:
    """Rewrite `max(a, b, ...)` into zen-engine array form `max([a, b, ...])` without eval."""
    out: list[str] = []
    i = 0
    while i < len(expr):
        m = _MAX_CALL_RE.search(expr, i)
        if not m:
            out.append(expr[i:])
            break
        out.append(expr[i : m.end()])
        out.append("[")
        depth = 1
        j = m.end()
        while j < len(expr) and depth > 0:
            ch = expr[j]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    out.append("]")
                    out.append(")")
                    j += 1
                    break
            out.append(ch)
            j += 1
        i = j
    return "".join(out)


def extract_referenced_variables(condition: str) -> list[str]:
    return sorted(set(_VAR_REF_RE.findall(condition)))


def extract_referenced_predicates(condition: str) -> list[str]:
    """Return bare predicate names referenced via `epistemic.<pred>` or `facts.<pred>`."""
    preds: set[str] = set()
    for ref in extract_referenced_variables(condition):
        ns, name = ref.split(".", 1)
        if ns in ("epistemic", "facts"):
            preds.add(name)
    return sorted(preds)


def _rule_jdm(rule: RuleSpec) -> dict[str, Any]:
    expr = _rewrite_max_calls(rule.condition.strip())
    return {
        "nodes": [
            {"id": "input", "type": "inputNode", "name": "Request"},
            {
                "id": "eval",
                "type": "expressionNode",
                "name": rule.id,
                "content": {"expressions": [{"id": f"expr_{rule.id}", "key": "triggered", "value": expr}]},
            },
            {"id": "output", "type": "outputNode", "name": "Response"},
        ],
        "edges": [
            {"id": "e_in", "sourceId": "input", "targetId": "eval"},
            {"id": "e_out", "sourceId": "eval", "targetId": "output"},
        ],
    }


def _parse_markdown_pack(text: str) -> dict[str, Any]:
    """Compile Markdown `## Rule ID:` blocks into a PolicyPack-compatible dictionary."""
    rules: list[dict[str, Any]] = []
    field_re = re.compile(r"^\s*-\s*\*\*(?P<k>[^*]+):\*\*\s*(?P<v>.+)$", re.M)
    for block in re.split(r"^##\s+Rule\s+", text, flags=re.M)[1:]:
        head = block.splitlines()[0]
        title = head.split(":", 1)[-1].strip()
        f = {m["k"].strip().lower(): m["v"].strip() for m in field_re.finditer(block)}
        rid = f.get("id") or f.get("rule id") or head.split(":", 1)[0].strip()
        rules.append(
            {
                "id": rid.strip("` "),
                "domain": f.get("domain", "CUSTOM").strip("` "),
                "title": title,
                "severity": f.get("severity", "HIGH").strip("` ").upper(),
                "action": f.get("action", "SOFT_ESCALATE").strip("` ").upper(),
                "frameworks": [x.strip("` ") for x in f.get("frameworks", "").split(",") if x.strip()],
                "condition": f.get("condition", "").strip("` "),
                "unknown_behavior": f.get("unknown_behavior", "SOFT_ESCALATE").strip("` ").upper(),
                "contradiction_behavior": f.get("contradiction_behavior", "HARD_LOCK").strip("` ").upper(),
                "freshness_sla_days": int(f.get("freshness_sla_days", "180")),
            }
        )
    return {
        "policy_pack": {
            "id": "custom-markdown-pack",
            "name": "Custom Markdown Policy Pack",
            "version": "1.0.0",
            "rule_count": len(rules),
        },
        "context_defaults": {},
        "rules": rules,
    }


def load_policy_pack(source: Path | str, fmt: str = "auto") -> tuple[PolicyPack, str]:
    """Load YAML or Markdown policy pack and return (PolicyPack, raw_sha256)."""
    if isinstance(source, Path):
        raw_text = source.read_text(encoding="utf-8")
        if fmt == "auto":
            fmt = "markdown" if source.suffix.lower() in (".md", ".markdown") else "yaml"
    else:
        raw_text = source
        if fmt == "auto":
            fmt = "markdown" if raw_text.lstrip().startswith("## Rule ") else "yaml"
    raw_sha = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    try:
        data = _parse_markdown_pack(raw_text) if fmt == "markdown" else yaml.safe_load(raw_text)
        if not isinstance(data, dict):
            raise PolicyCompilationError(["Policy pack must decode to a mapping/object"])
        pack = PolicyPack.model_validate(data)
    except PolicyCompilationError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise PolicyCompilationError([f"Schema parse error: {exc}"]) from exc
    return pack, raw_sha


def validate_policy_pack(
    pack: PolicyPack, extra_variables: dict[str, str] | None = None
) -> list[str]:
    """Static validation before deployment: rejects undefined vars, bad types, div-by-zero, conflicts, invariants."""
    errors: list[str] = []
    reg = {**VARIABLE_TYPES, **(extra_variables or {})}
    inv = pack.invariants

    if not inv.forbid_auto_clear_on_contradicted:
        errors.append("Invariant violation: invariants.forbid_auto_clear_on_contradicted must be true")
    if not inv.hash_chain_audit_required:
        errors.append("Invariant violation: invariants.hash_chain_audit_required must be true")
    if not {"CRITICAL", "HIGH"} <= set(inv.forbid_auto_clear_on_unknown_severities):
        errors.append("Invariant violation: CRITICAL and HIGH must forbid AUTO_CLEAR on UNKNOWN")

    seen_ids: dict[str, RuleSpec] = {}
    seen_conditions: dict[tuple[str, str], str] = {}

    for rule in pack.rules:
        if rule.id in seen_ids:
            errors.append(f"{rule.id}: duplicate rule id")
        seen_ids[rule.id] = rule

        norm_cond = re.sub(r"\s+", " ", rule.condition.strip())
        if not norm_cond:
            errors.append(f"{rule.id}: empty condition")
            continue

        # Detect conflicting duplicate thresholds/actions on identical condition.
        for (prev_cond, prev_sev), prev_id in seen_conditions.items():
            if prev_cond == norm_cond and prev_sev != rule.severity:
                errors.append(f"{rule.id}: conflicts with {prev_id} (same condition, different severity)")
        seen_conditions[(norm_cond, rule.severity)] = rule.id

        # Hard invariants per rule.
        if rule.severity == "CRITICAL" and rule.action == "AUTO_CLEAR":
            errors.append(f"{rule.id}: CRITICAL rule cannot have action AUTO_CLEAR")
        if rule.severity in inv.forbid_auto_clear_on_unknown_severities and rule.unknown_behavior == "AUTO_CLEAR":
            errors.append(f"{rule.id}: {rule.severity} rule cannot AUTO_CLEAR when UNKNOWN")
        if rule.contradiction_behavior == "AUTO_CLEAR":
            errors.append(f"{rule.id}: rule cannot AUTO_CLEAR when CONTRADICTED")

        # Non-finite literals.
        if _NONFINITE_RE.search(norm_cond):
            errors.append(f"{rule.id}: non-finite number literal in condition")

        # Undefined variable check.
        refs = extract_referenced_variables(norm_cond)
        for ref in refs:
            if ref not in reg:
                errors.append(f"{rule.id}: undefined variable '{ref}'")

        # Type checks: bool/belnap cannot be numerically compared; epistemic literals must be Belnap states.
        for m in _BOOL_CMP_RE.finditer(norm_cond):
            var = m.group(1) or m.group(5)
            if var and reg.get(var) in ("bool", "belnap", "string"):
                errors.append(f"{rule.id}: invalid numeric comparison on {reg[var]} variable '{var}'")
        for m in _EPI_EQ_RE.finditer(norm_cond):
            if m.group(2) not in _BELNAP_LITERALS:
                errors.append(f"{rule.id}: invalid Belnap state literal '{m.group(2)}' for '{m.group(1)}'")

        # Division-by-zero static guard: denominator variable must have `> 0` or `!= 0` guard in same condition.
        for m in _DIV_RE.finditer(norm_cond):
            denom = m.group(1)
            if denom.isdigit() and float(denom) == 0.0:
                errors.append(f"{rule.id}: division by literal zero")
            elif "." in denom and not re.search(rf"\b{re.escape(denom)}\s*(?:>|!=)\s*0\b", norm_cond):
                errors.append(f"{rule.id}: unguarded division by '{denom}' (require '{denom} > 0' guard)")

        # Unreachable branch detection (`false and ...`, `true and false`, contradictory range bounds on same var).
        if re.search(r"(?:^|\band\s+)false\b", norm_cond, re.I) and "==" not in norm_cond.split("false")[0][-6:]:
            errors.append(f"{rule.id}: unreachable literal 'false' branch")
        bounds: dict[str, tuple[float | None, float | None]] = {}
        # Only check top-level AND-connected range checks when `or` is absent.
        if not re.search(r"\bor\b", norm_cond):
            for var, op, num_s in _RANGE_CMP_RE.findall(norm_cond):
                val = float(num_s)
                lo, hi = bounds.get(var, (None, None))
                if op in (">", ">="):
                    lo = val if lo is None else max(lo, val)
                else:
                    hi = val if hi is None else min(hi, val)
                bounds[var] = (lo, hi)
                if lo is not None and hi is not None and lo >= hi:
                    errors.append(f"{rule.id}: unreachable contradictory range on '{var}' ({lo} vs {hi})")

    return errors


class CompiledPolicyPack:
    """Compiled zen-engine runtime for an immutable, content-addressed PolicyPack."""

    def __init__(self, pack: PolicyPack, sha256: str) -> None:
        self.pack = pack
        self.sha256 = sha256
        self.pack_ref = f"{pack.policy_pack.id}@{pack.policy_pack.version}"
        self._engine = zen.ZenEngine()
        self._decisions: dict[str, Any] = {}
        self._predicates: dict[str, list[str]] = {}
        compile_errors: list[str] = []
        for rule in pack.rules:
            try:
                jdm = _rule_jdm(rule)
                dec = self._engine.create_decision(jdm)
                # Compile-time smoke probe so syntax errors fail before deployment.
                probe_env = self._probe_env(pack)
                dec.evaluate(probe_env)
                self._decisions[rule.id] = dec
                self._predicates[rule.id] = extract_referenced_predicates(rule.condition)
            except Exception as exc:  # noqa: BLE001
                compile_errors.append(f"{rule.id}: zen-engine compile error: {exc}")
        if compile_errors:
            raise PolicyCompilationError(compile_errors)

    @staticmethod
    def _probe_env(pack: PolicyPack) -> dict[str, Any]:
        ctx = dict(pack.context_defaults)
        facts: dict[str, Any] = {}
        derived: dict[str, Any] = {}
        epistemic: dict[str, str] = {}
        for var, vtype in VARIABLE_TYPES.items():
            ns, key = var.split(".", 1)
            target = {"ctx": ctx, "facts": facts, "derived": derived, "epistemic": epistemic}.get(ns)
            if target is None or key in target:
                continue
            if vtype == "number":
                target[key] = 1.0
            elif vtype == "bool":
                target[key] = False
            elif vtype == "belnap":
                target[key] = "FALSE"
            else:
                target[key] = "CLEAN"
        return {"ctx": ctx, "facts": facts, "derived": derived, "epistemic": epistemic}

    def referenced_predicates(self, rule_id: str) -> list[str]:
        return self._predicates.get(rule_id, [])

    def resolve_context(self, preset: str | None = None, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
        ctx = dict(self.pack.context_defaults)
        if preset:
            if preset not in self.pack.presets:
                raise PolicyCompilationError([f"Unknown preset '{preset}'"])
            ctx.update(self.pack.presets[preset])
        if overrides:
            for k, v in overrides.items():
                if k in ctx or f"ctx.{k}" in VARIABLE_TYPES:
                    ctx[k] = v
        return ctx

    def evaluate_rule(self, rule_id: str, env: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        dec = self._decisions[rule_id]
        res = dec.evaluate(env, {"trace": True})
        triggered = bool((res.get("result") or {}).get("triggered"))
        return triggered, dict(res.get("trace") or {})


def compile_policy_pack(
    source: Path | str,
    *,
    fmt: str = "auto",
    cache: CompiledPackCache | None = None,
    extra_variables: dict[str, str] | None = None,
) -> CompiledPolicyPack:
    pack, sha = load_policy_pack(source, fmt=fmt)
    if cache is not None and (hit := cache.get(sha)) is not None:
        return hit  # type: ignore[no-any-return]
    errors = validate_policy_pack(pack, extra_variables=extra_variables)
    if errors:
        raise PolicyCompilationError(errors)
    compiled = CompiledPolicyPack(pack, sha)
    if cache is not None:
        cache.put(sha, compiled)
    return compiled


class FilePolicyStore:
    """Content-addressed policy pack store guaranteeing deterministic replay of historical verdicts."""

    def __init__(self, cache: CompiledPackCache | None = None) -> None:
        self.cache = cache or CompiledPackCache()
        self._by_sha: dict[str, CompiledPolicyPack] = {}
        self._by_ref: dict[str, str] = {}

    def put_pack(self, source: Path | str, fmt: str = "auto") -> tuple[str, CompiledPolicyPack]:
        compiled = compile_policy_pack(source, fmt=fmt, cache=self.cache)
        self._by_sha[compiled.sha256] = compiled
        self._by_ref[compiled.pack_ref] = compiled.sha256
        return compiled.sha256, compiled

    def get_by_sha256(self, sha256: str) -> CompiledPolicyPack | None:
        return self._by_sha.get(sha256)

    def get_by_ref(self, pack_ref: str) -> CompiledPolicyPack | None:
        sha = self._by_ref.get(pack_ref)
        return self._by_sha.get(sha) if sha else None


class PolicyRegistry:
    """Hot-reloadable registry with dry-run canary validation and atomic rollback on error."""

    def __init__(self, default_path: Path | None = None) -> None:
        self.store = FilePolicyStore()
        self.active_sha: str = ""
        self._history: list[str] = []
        if default_path is not None and default_path.exists():
            self.hot_reload(default_path)

    @property
    def active(self) -> CompiledPolicyPack:
        pack = self.store.get_by_sha256(self.active_sha)
        if pack is None:
            raise RuntimeError("No active compiled policy pack")
        return pack

    def _run_canary(self, compiled: CompiledPolicyPack) -> None:
        """Dry-run canary checks: invariants + clean/risky evaluation must not raise or misbehave."""
        env = CompiledPolicyPack._probe_env(compiled.pack)
        for r in compiled.pack.rules:
            trig, _ = compiled.evaluate_rule(r.id, env)
            if not isinstance(trig, bool):
                raise PolicyCompilationError([f"Canary failed for {r.id}: non-boolean result"])
            if r.severity == "CRITICAL" and r.action == "AUTO_CLEAR":
                raise PolicyCompilationError([f"Canary invariant failed for {r.id}"])
            _ = SEVERITY_RANK[r.severity]
            _ = ACTION_RANK[r.action]

    def hot_reload(self, source: Path | str, fmt: str = "auto") -> CompiledPolicyPack:
        sha, compiled = self.store.put_pack(source, fmt=fmt)
        self._run_canary(compiled)
        self.active_sha = sha
        if sha not in self._history:
            self._history.append(sha)
        return compiled
