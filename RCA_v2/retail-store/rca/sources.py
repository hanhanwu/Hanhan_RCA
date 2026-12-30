"""Verified span emission sites in Parlant 4.0.9, relative to the package root."""

SITES = {
    "http.request": ("api/app.py", "add_trace_id", 282),
    "session.create_event": ("core/app_modules/sessions.py", "create_event", 539),
    "compass.compacter.check": ("core/engines/compass/compacter.py", "needs_compaction", 123),
    "compass.engine.process": ("core/engines/compass/engine.py", "process", 183),
    "compass.loop.step": ("core/engines/compass/loop/base_loop.py", "_run", 1460),
    "compass.matcher.fill": ("core/engines/compass/matcher.py", "fill", 270),
    "compass.matcher.update": ("core/engines/compass/matcher.py", "update", 286),
    "compass.glossary_recaller.recall": ("core/engines/compass/matching/glossary_recaller.py", "recall", 116),
    "compass.glossary_recaller.recall_tool_results": ("core/engines/compass/matching/glossary_recaller.py", "recall_from_tool_results", 178),
    "compass.glossary_recaller.prune": ("core/engines/compass/matching/glossary_recaller.py", "prune", 249),
    "compass.rule_ranker.rank": ("core/engines/compass/matching/rule_ranker.py", "evaluate", 197),
    "compass.rule_ranker.prefill": ("core/engines/compass/matching/rule_ranker.py", "warm_up", 555),
    "compass.rule_recaller.recall": ("core/engines/compass/matching/rule_recaller.py", "discover", 183),
    "compass.relational_resolver.dependencies": ("core/engines/compass/relational_resolver.py", "filter_unmet_dependencies", 224),
    "compass.relational_resolver.priority": ("core/engines/compass/relational_resolver.py", "keep_highest_priority", 265),
    "compass.relational_resolver.relational_priority": ("core/engines/compass/relational_resolver.py", "resolve_priority_relationships", 293),
    "compass.relational_resolver.turn": ("core/engines/compass/relational_resolver.py", "resolve_turn_relationships", 483),
    "compass.relational_resolver.entailment": ("core/engines/compass/relational_resolver.py", "expand_entailment", 846),
    "compass.responder.respond": ("core/engines/compass/responder/responder.py", "respond", 254),
    "compass.reviewer.review_message": ("core/engines/compass/reviewer.py", "review_message", 298),
    "compass.tool_runner.run": ("core/engines/compass/tool_runner.py", "run_tool", 71),
    "compass.engine.load_components": ("core/engines/compass/tracing.py", "_components_loaded", 366),
    "persistence.find_similar_documents": ("core/persistence/vector_database.py", "find_similar_documents", 232),
}

RETAIL = {
    "retail.llm.completion": ("runtime_tracing.py", "traced", 149),
    "retail.retrieve_store_policies": ("domains/knowledge.py", "retrieve_store_policies", 18),
    "retail.recall_delivery_update_preference": ("domains/preferences.py", "recall_delivery_update_preference", 45),
    "check_order_status": ("domains/orders/tools.py", "check_order_status", 27),
    "save_delivery_update_preference": ("domains/preferences.py", "save_delivery_update_preference", 22),
}


def source(name):
    site = SITES.get(name) or RETAIL.get(name)
    if not site:
        return None
    file, function, line = site
    return {"component": "parlant" if name in SITES else "retail-store",
            "version": "4.0.9" if name in SITES else None,
            "file": file, "function": function, "line": line,
            "attribution_method": "source_inspection",
            "role": "span_emission" if name in SITES or name == "retail.llm.completion"
            else "application_handler"}
