"""Evaluator/authoring-only synthetic test specification. Never import in inference."""
# ruff: noqa: E501

# Each triple is supported/refuted/insufficient, not exposed in runtime order or IDs.
FAMILIES = [
    (
        "alias_chain",
        "The purchase recorded under legacy identity L belongs to account A.",
        [
            "The authoritative identity map links L to canonical identity C and C to account A. The purchase stores L; both links were valid at purchase time.",
            "The authoritative identity map links L to account B at purchase time. Accounts A and B are distinct and were never merged; the purchase stores L.",
            "The purchase stores L. An old migration draft proposes linking L to A, but the effective identity map for the purchase is unavailable.",
        ],
        "Multi-hop entity identity and effective mapping, rather than literal event matching.",
    ),
    (
        "inclusive_alternative",
        "For ticket T, either email delivery or SMS delivery completed.",
        [
            "Ticket T has a verified completed SMS delivery. Its email delivery is pending. Either here is inclusive: one completed channel suffices.",
            "The finalized channel ledger for T records email failed and SMS failed, with no completed attempt for either channel. Either means at least one channel.",
            "T's email channel definitively failed. The SMS connector has no accessible delivery status, and its absence from this response does not mean failure.",
        ],
        "Inclusive disjunction with a missing operand, not exclusive workflow selection.",
    ),
    (
        "joint_signatures",
        "Artifact K has valid signatures from both the security and release owners.",
        [
            "The verifier checked K's security-owner signature and release-owner signature against K's digest; both are valid.",
            "K's security-owner signature verifies, but its release-owner signature was checked and is invalid. No other release-owner signature exists for K.",
            "K's security-owner signature verifies. The release-owner signature is stored in an unavailable vault and has not been checked.",
        ],
        "Conjunction requires two independently verified predicates, including an explicitly false operand.",
    ),
    (
        "dry_run_effect",
        "Execution E committed the requested customer-address change.",
        [
            "E ran in live mode. The transaction journal ties a successful durable commit and the changed address row to E's transaction ID.",
            "E ran with dry_run enabled. This mode validates a proposed address without writing it; the journal confirms E ended without a database transaction.",
            "E's validation succeeded and its mode was live, but the connection ended before any commit or rollback outcome was recorded.",
        ],
        "Distinguish validated intent, dry-run execution and a durable side effect.",
    ),
    (
        "logical_delivery",
        "The two receipt log rows represent the same logical delivery.",
        [
            "Both rows carry the same canonical delivery key D. The ledger guarantees one logical delivery per canonical key; the rows are retry observations of D.",
            "The rows carry distinct canonical delivery keys D and E. The ledger guarantees a different logical delivery for each distinct key, even when the message body matches.",
            "Both rows contain the same message body and recipient. Canonical delivery keys were redacted, and identical content may be sent in separate deliveries.",
        ],
        "Idempotency identity versus duplicate-looking observations.",
    ),
    (
        "override_precedence",
        "Tenant T's effective export permission is enabled.",
        [
            "The signed permission evaluator applies an explicit tenant override before the organization default. T's override is enabled; its organization default is disabled.",
            "An explicit tenant override takes precedence over the organization default. T's override is disabled, although its organization default is enabled.",
            "The organization default is enabled, and an explicit tenant override would take precedence. T's override record cannot be read; it may be enabled, disabled or absent.",
        ],
        "Policy inheritance and precedence, not a newer-versus-older document heuristic.",
    ),
    (
        "same_entity_join",
        "At least one target session both uploaded a file and downloaded its receipt.",
        [
            "Verified events link a file upload and a receipt download to the same target session S. Other sessions have incomplete records.",
            "The exhaustive target registry contains only sessions S and U. S uploaded but never downloaded a receipt; U downloaded a receipt but never uploaded a file. Both histories are finalized.",
            "Target upload events and target receipt-download events both exist, but session identifiers were removed and the events cannot be joined.",
        ],
        "Existential conjunction must hold for the same entity, not separately across entities.",
    ),
    (
        "plan_execution",
        "Scheduled export X actually ran on the production cluster.",
        [
            "The production worker's signed execution receipt identifies export X and confirms its job body ran. The scheduling plan itself is unavailable.",
            "X was scheduled for production but the scheduler's final status is cancelled-before-dispatch. An exhaustive worker ledger confirms X was never dispatched or executed.",
            "The approved schedule names X and the production cluster. Dispatch and worker execution records have been lost, so the schedule alone is all that remains.",
        ],
        "Separate intention and authorization from actual execution.",
    ),
    (
        "permission_revocation",
        "Token Z was authorized to read the report at request R.",
        [
            "The trusted authorization decision for request R names token Z and the report, and records allow under the request-time revocation state.",
            "For request R the authoritative decision is deny: Z's report permission was revoked before R. A cached token-inspection page still displays the original grant.",
            "Z was originally granted report access. The revocation log and the authorization decision for R are unavailable; grants can be revoked without changing the token string.",
        ],
        "Request-bound authorization versus a historical capability grant.",
    ),
    (
        "artifact_lineage",
        "The deployed image was produced from the reviewed source revision R.",
        [
            "A verified provenance chain maps reviewed revision R to build B and B to image digest D. The deployment attestation identifies D as the image actually deployed.",
            "Verified build provenance maps the deployed digest D to revision Q, which is distinct from R. The deployment request named R but the attestation confirms D was deployed.",
            "The release ticket names reviewed revision R. The actual deployed digest is known, but its build provenance is unavailable and multiple source revisions were built.",
        ],
        "Transitive artifact provenance versus a requested deployment target.",
    ),
    (
        "not_all_quantifier",
        "Not every target document passed the compliance check.",
        [
            "One verified target document failed its compliance check. The status of the remaining target documents is unavailable.",
            "The finalized exhaustive target-document report confirms that every target document passed the compliance check.",
            "Every checked target document passed, but some target documents were never checked. No failed document has been observed, and unchecked documents may pass or fail.",
        ],
        "Negated universal: one counterexample suffices, incomplete all-pass observations do not.",
    ),
    (
        "unresolved_authorities",
        "Account A is suspended in the authoritative current account state.",
        [
            "The authoritative state service's current signed response for A says suspended. A separate unsynchronized analytics cache says active and is explicitly non-authoritative.",
            "The authoritative state service's current signed response for A says active, which excludes suspended. An old support note calls A suspended but does not record current state.",
            "Two equally authoritative current signed responses for A disagree: one says active and one says suspended. Neither is superseded and the conflict has not been resolved.",
        ],
        "Source hierarchy versus unresolved equal-authority conflict; no forced majority vote.",
    ),
]
