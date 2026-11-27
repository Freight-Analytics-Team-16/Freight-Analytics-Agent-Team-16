"""Hosted review walkthrough using TP2's synthetic offline batch."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from freight_lineitems.review_ui import LABELS, RECOMMENDATION_ORDER  # noqa: E402
from scratch.demo.build_offline_demo import RUN_ID, main as build_demo  # noqa: E402


@st.cache_data
def sample_batch():
    with TemporaryDirectory() as folder:
        build_demo(["--runs-dir", folder])
        run = Path(folder) / RUN_ID
        shipments = [json.loads(line) for line in (run / "shipments.jsonl").read_text().splitlines()]
        records = [json.loads(line) for line in (run / "records.jsonl").read_text().splitlines()]
        return shipments, {r["record_id"]: r for r in records}, (run / "shipment_table.csv").read_bytes()


st.set_page_config(page_title="Freight dispute review", layout="wide")
st.title("Freight dispute review")
st.caption("Synthetic sample batch with scripted readings. All amounts are in USD.")
with st.spinner("Preparing the sample batch…"):
    shipments, records, export = sample_batch()

recommendations = LABELS["recommendation"]
shipments.sort(key=lambda row: (RECOMMENDATION_ORDER.index(row["recommendation"]), row["shipment_key"]))
statuses = st.multiselect("Filter by recommendation", RECOMMENDATION_ORDER, format_func=recommendations.get)
visible = [s for s in shipments if not statuses or s["recommendation"] in statuses]
st.download_button("Download shipment CSV", export, "shipment_table.csv", "text/csv")
st.dataframe([
    {"Shipment": s["shipment_key"], "Recommendation": recommendations[s["recommendation"]],
     "Original amount": s["original_amount"], "New total": s["new_total"], "Change": s["default_change"]}
    for s in visible
], hide_index=True)

shipment = st.selectbox("Open shipment", visible, format_func=lambda s: s["shipment_key"])
if shipment is None:
    st.stop()

st.subheader(shipment["shipment_key"])
st.write(recommendations[shipment["recommendation"]])
if shipment["lines"]:
    st.dataframe([
        {"Charge": line["client_name"] or line["label"], "Amount": line["amount"],
         "Tax": line["is_tax"], "Status": line["status"]}
        for line in shipment["lines"]
    ], hide_index=True)
else:
    st.write("No itemized charges for this shipment.")

for explanation in shipment["explanations"]:
    record = records[explanation["expl_id"]]
    facts = record["facts"]
    with st.expander(f"Carrier explanation · {facts['source']['carrier_invoice']} · {record['record_id']}", expanded=True):
        st.text(facts["text_redacted"] or "No explanation supplied.")
        for flag in record["judgment"]["flags"]:
            st.text(f"{flag['severity'].title()} · {flag['code']}")
            if flag.get("evidence"):
                st.json(flag["evidence"], expanded=False)

if shipment["flags"]:
    with st.expander("Shipment checks"):
        for flag in shipment["flags"]:
            st.text(f"{flag['severity'].title()} · {flag['code']}")
            if flag.get("evidence"):
                st.json(flag["evidence"], expanded=False)
