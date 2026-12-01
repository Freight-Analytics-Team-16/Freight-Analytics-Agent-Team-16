"""Task L1b step 2, check 4: the prompt the Ollama server renders for one smoke explanation's first request
(`_debug_render_only`), checked for the whole system prompt, every property name and enum value of the submit
schema, and its token count against num_ctx. No generation. Prints counts only.
Usage: uv run python scratch/eval/l1b_render.py <model tag> [schema]"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scratch" / "eval")]
import l1_run  # noqa: E402

from freight_lineitems import features, skilltext  # noqa: E402
from freight_lineitems.agent import Session  # noqa: E402
from freight_lineitems.local_backend import FORMAT_NOTE, LocalClient, envelope_schema, to_ollama_messages, to_ollama_tools  # noqa: E402
from freight_lineitems.pipeline import prepare, system_prompt  # noqa: E402
from freight_lineitems import tools as T  # noqa: E402


def names_and_enums(schema, out):
    if isinstance(schema, dict):
        for k, v in (schema.get("properties") or {}).items():
            out["props"].add(k)
        for e in schema.get("enum") or []:
            out["enums"].add(str(e))
        for v in schema.values():
            names_and_enums(v, out)
    elif isinstance(schema, list):
        for v in schema:
            names_and_enums(v, out)
    return out


def anyof_props(schema, out):
    """Property names whose schema is an anyOf (the nullable fields)."""
    if isinstance(schema, dict):
        for k, v in (schema.get("properties") or {}).items():
            if isinstance(v, dict) and "anyOf" in v:
                out.add(k)
        for v in schema.values():
            anyof_props(v, out)
    elif isinstance(schema, list):
        for v in schema:
            anyof_props(v, out)
    return out


def typeless(rendered: str, names: set[str]) -> dict:
    """How each nullable property is rendered: occurrences with and without any type information inside its braces."""
    import re
    out = {}
    for n in sorted(names):
        with_t = without = 0
        for m in re.finditer(r'"?\b' + re.escape(n) + r'\b"?\s*:\s*\{', rendered):
            i, depth = m.end(), 1
            while i < len(rendered) and depth:
                depth += {"{": 1, "}": -1}.get(rendered[i], 0)
                i += 1
            body = rendered[m.end():i].lower()
            if "type" in body or "null" in body:
                with_t += 1
            else:
                without += 1
        out[n] = {"with_type": with_t, "without_type": without}
    return out


def main() -> None:
    model = sys.argv[1]
    mode = sys.argv[2] if len(sys.argv) > 2 else "tools"
    sel = json.loads(l1_run.SEL.read_text())
    rec = l1_run.load("smoke_dev", sel["smoke_dev"][:1])[0]
    prep = prepare(rec)
    lay = skilltext.layout()
    sp = system_prompt(None, lay)
    r = features.routing(prep["redacted"], prep["parse"].marked_text, features.example_library(), {rec.record_id}, rec.shipment_key)
    sess = Session(ctx=prep["ctx"], llm_input=prep["llm_input"])
    user = ("Here is one dispute record. Read it and submit your reading with submit_line_items.\n\n" + r["preamble"] +
            "<dispute_record>\n" + sess.llm_input.model_dump_json(indent=1) + "\n</dispute_record>")
    msgs = to_ollama_messages([{"type": "text", "text": sp}], [{"role": "user", "content": [{"type": "text", "text": user}]}])
    body = {"model": model, "messages": msgs, "tools": to_ollama_tools(T.TOOLS), "stream": False, "think": False,
            "options": {"num_ctx": 32768}, "_debug_render_only": True}
    if mode == "schema":           # L5 section 3.8: no tools field; FORMAT_NOTE and the generated description
        from freight_lineitems.local_backend import tool_catalog
        body.pop("tools")
        body["format"] = envelope_schema(T.TOOLS)
        msgs[0]["content"] += "\n\n" + FORMAT_NOTE + "\n\n" + tool_catalog(T.TOOLS)
    cl = LocalClient(model)
    if mode == "harmony":          # L5 deviation L5-3: rendered on this machine by openai-harmony, no server template
        from freight_lineitems.local_backend import tool_catalog
        from freight_lineitems.local_harmony import encoding, render_prompt
        from freight_lineitems.local_backend import to_schema_messages
        st = sp + "\n\n" + FORMAT_NOTE + "\n\n" + tool_catalog(T.TOOLS)
        rendered = render_prompt(st, to_schema_messages(None, [{"role": "user", "content": [{"type": "text", "text": user}]}]), False)
        j, dbg = {}, {}
    else:
        j = cl.http.post("/api/chat", json=body).json()
        dbg = j.get("_debug_info") or j.get("debug_info") or {}
        rendered = dbg.get("rendered_template") or j.get("rendered_template")
    if not rendered:
        print(json.dumps({"model": model, "supported": False, "answer_keys": sorted(j), "debug_keys": sorted(dbg),
                          "error": j.get("error")}))
        return
    want = names_and_enums(T.TOOLS[0]["input_schema"], {"props": set(), "enums": set()})
    # count tokens of the rendered prompt with a 1-token generation
    if mode == "harmony":
        g = {"prompt_eval_count": len(encoding().encode(rendered, allowed_special="all"))}
    else:
        g = cl.http.post("/api/generate", json={"model": model, "prompt": rendered, "raw": True, "stream": False,
                                                "options": {"num_ctx": 32768, "num_predict": 1}}).json()
    res = {"model": model, "mode": mode, "supported": True, "rendered_chars": len(rendered),
           "system_prompt_whole": sp in rendered,
           "tool_description_whole": (mode in ("schema", "harmony")) and __import__("freight_lineitems.local_backend", fromlist=["x"]).tool_catalog(T.TOOLS) in rendered, "system_prompt_whole_but_trailing_whitespace": sp.rstrip() in rendered,
           "user_message_whole": user in rendered or user.rstrip() in rendered,
           "submit_properties": len(want["props"]),
           "missing_properties": sorted(p for p in want["props"] if not re.search(r"\b" + re.escape(p) + r"\b", rendered)),
           "submit_enums": len(want["enums"]), "missing_enums": sorted(e for e in want["enums"] if e not in rendered),
           "all_tool_names": all(t["name"] in rendered for t in T.TOOLS),
           "required_lists_present": len(re.findall(r'"?\brequired\b"?\s*:', rendered)),
           "required_lists_in_schema": json.dumps(T.TOOLS[0]["input_schema"]).count('"required"'),
           "nullable_fields_rendering": typeless(rendered, anyof_props(T.TOOLS[0]["input_schema"], set())),
           "prompt_tokens": g.get("prompt_eval_count"), "num_ctx": 32768,
           "fits": (g.get("prompt_eval_count") or 0) + 8000 <= 32768}
    out = ROOT / "data" / "interim" / "eval" / "l1b"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"render_{model.replace(':', '_')}_{mode}.txt").write_text(rendered)
    (out / f"render_{model.replace(':', '_')}_{mode}.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
