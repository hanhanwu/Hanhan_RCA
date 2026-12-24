"""Reviewed captions for the saved retail cases. Each hypothesis lists a diagnostic next check."""
# Heading, observation, contribution and rationale, recommendation, hypothesis captions.
BRIEFS = {
"wrong_draft": (
    "The draft changed Thursday to Friday",
    "Grounding prevented the error. Review alone rejected Friday and triggered a retry. Together they needed no retry.",
    "Generation introduced Friday. Review let it through. H1 and H2 predict the same improvement, so the precise mechanism stays open.",
    "Render the tool date directly. Keep a separate date check to catch future mismatches.",
    [
        ("Generation ignored the tool date", "Draft 1", "Inspect the date source"),
        ("Formatting changed the date", "Draft 1", "Inspect the extracted date"),
        ("Review missed the mismatch", "Review 1", "Inspect the review rule"),
        ("Review used another source", "Review 1", "Trace reviewer inputs"),
        ("Both steps shared misleading context", "Draft 1", "Isolate each context"),
    ]),
"wrong_order": (
    "The agent selected the wrong order",
    "The request named 1234. Selection and dispatch both used 5678. Binding the ID to the request restored Thursday.",
    "Selection introduced the error. Dispatch preserved the ID, contradicting H2. Why the model chose 5678 remains unknown.",
    "Bind the lookup to the requested ID and check that the returned order matches.",
    [
        ("Selection copied an unrelated ID", "Selection", "Inspect prompt examples"),
        ("Dispatch replaced the selected ID", "Lookup", "Compare selection and dispatch"),
        ("Lookup resolved another order", "Delivery", "Inspect backend routing"),
        ("Missing order details hid the error", "Draft 1", "Include the order ID"),
        ("Review ignored the requested ID", "Review 1", "Compare order IDs"),
        ("The correct estimate was unavailable", "Delivery", "Check catalog access"),
    ]),
"wrong_backend_result": (
    "The lookup returned a conflicting date",
    "Order 1234 was selected correctly. The lookup returned Friday against Thursday in the reference. The draft copied Friday.",
    "The first discrepancy was in the tool result. Refreshing the fixture read fixed it. A stale record, a conversion error and timing remain possible.",
    "Compare the raw record at dispatch with the formatted result before changing cache policy.",
    [
        ("The backend held a stale date", "Delivery", "Read the raw record"),
        ("Formatting shifted the date", "Delivery", "Compare raw and rendered dates"),
        ("Review trusted only the tool", "Review 1", "Check against the catalog"),
        ("Generation repeated the tool unchecked", "Draft 1", "Trace independent reads"),
        ("The snapshot covered another time", "Delivery", "Align record versions"),
    ]),
"review_recovery": (
    "Review caught the wrong draft",
    "The first draft said Friday. Review rejected it and the retry said Thursday. Adding the date check repeated that path.",
    "Generation introduced the error. Review prevented customer impact. Grounding avoided the retry, but the original trigger for rejection is unknown.",
    "Ground the first draft and retain the rejection and retry path as a regression check.",
    [
        ("Generation substituted another weekday", "Draft 1", "Inspect generation inputs"),
        ("Stale context influenced the draft", "Draft 1", "Remove stale context"),
        ("Review relied on explicit date feedback", "Review 1", "Vary review feedback"),
        ("The retry copied the tool after feedback", "Draft 2", "Vary retry inputs"),
    ]),
"baseline": (
    "The delivery date stayed consistent",
    "The lookup, first draft and reply all agreed with the Thursday reference. No retry was needed.",
    "No failure was detected. Reproducing the original result gives a control for future changes.",
    "Keep this case unchanged and rerun it against future corrections.", []),
"missing_reference": (
    "Friday has no independent confirmation",
    "The lookup, draft and reply agree on Friday. No authoritative delivery record is available.",
    "Agreement shows consistency. It cannot establish accuracy or a backend failure.",
    "Retrieve the order record effective at lookup time before testing a change.",
    [
        ("The backend held a stale date", "Delivery", "Read the historical record"),
        ("Only reference evidence is missing", "Delivery", "Retrieve the snapshot"),
        ("The lookup reached another environment", "Lookup", "Trace routing"),
        ("The draft omitted useful order details", "Draft 1", "Check required details"),
        ("Review checked only tool consistency", "Review 1", "Inspect review inputs"),
    ]),
"conflicting_references": (
    "Two references disagree",
    "The catalog snapshots say Thursday and Monday. The tool, draft and reply say Friday.",
    "The tool differs from both snapshots. Without a reliable version history, the point of failure is unresolved.",
    "Establish which record applied at dispatch, then compare it with the raw tool response.",
    [
        ("The backend stored a different date", "Delivery", "Read the raw record"),
        ("The lookup used a stale version", "Delivery", "Align versions"),
        ("Formatting changed the estimate", "Delivery", "Inspect the conversion"),
        ("Review checked only the tool date", "Review 1", "Inspect review inputs"),
        ("The references may be mislabeled", "Delivery", "Verify provenance"),
    ]),
"uncaptured_handoff": (
    "The draft input was not recorded",
    "The tool and reply both say Thursday. The trace omits the input received by generation.",
    "A matching answer cannot distinguish missing capture from a lost handoff or another date source.",
    "Capture the provider request and the consumer input for the same call.",
    [
        ("Tracing omitted a delivered input", "Input", "Compare capture points"),
        ("Generation used another source", "Draft 1", "Isolate prior context"),
        ("Routing lost the tool result", "Input", "Trace the handoff"),
        ("Review lacked the source", "Review 1", "Capture review inputs"),
        ("The tool used cached or sample data", "Delivery", "Trace the lookup source"),
    ]),
"empty_payload": (
    "The recorded input was empty",
    "The lookup returned Thursday. The captured input was empty, yet the answer matched Thursday.",
    "The recorded handoff shows a gap. The trace cannot tell whether delivery or capture lost the content.",
    "Compare serialized output, provider input and consumer lookup using the same call ID.",
    [
        ("The payload was dropped in transit", "Input", "Trace serialization"),
        ("Capture omitted delivered content", "Input", "Check the provider request"),
        ("The model used prior context", "Draft 1", "Isolate prior context"),
        ("Review also received empty input", "Review 1", "Capture reviewer input"),
        ("The consumer used the wrong key", "Input", "Trace lookup keys"),
    ]),
}
