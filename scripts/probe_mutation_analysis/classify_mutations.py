"""Byte-accurate structural classification of the 37-probe reference sample.

Independently parses TLS record framing directly from each probe's hex bytes
(not by scraping tree_view.bin's rendered text), so the categories are
unambiguous and reproducible. tree_view.bin was used to spot-check the
byte-level reading against its own rendering (record/handshake/ClientHello
version fields, multi-record structure, truncation behavior) before trusting
this parser to run at scale.

Categories (a probe may fall into several):
  - clienthello_version : ClientHello.version field not a known TLS version tag
  - record_version       : any top-level TLSRecord.version not a known TLS version tag
  - extra_records        : more than one top-level TLSRecord present
  - record_length        : a TLSRecord's declared length overruns the actual buffer
  - handshake_length     : HandshakeMessage's declared 3-byte length doesn't match
                            the bytes actually available for it within its record
  - trailing_bytes       : leftover bytes after the last record that don't form
                            a new record header (<5 bytes remaining, nonzero)
  - value_only           : none of the above apply (well-formed framing, single
                            handshake/client_hello record, only leaf field values
                            are anomalous)
"""
import re

KNOWN_VERSIONS = {b"\x03\x00", b"\x03\x01", b"\x03\x02", b"\x03\x03", b"\x03\x04"}

def parse_records(data):
    off = 0
    records = []
    trailing = b""
    while off < len(data):
        if len(data) - off < 5:
            trailing = data[off:]
            break
        rec_type = data[off]
        rec_version = data[off+1:off+3]
        rec_length = int.from_bytes(data[off+3:off+5], "big")
        payload_start = off + 5
        payload_end = payload_start + rec_length
        overrun = payload_end > len(data)
        payload = data[payload_start:min(payload_end, len(data))]
        records.append({
            "type": rec_type, "version": rec_version, "declared_length": rec_length,
            "payload": payload, "overrun": overrun,
        })
        if overrun:
            off = len(data)
        else:
            off = payload_end
    return records, trailing

def classify(hexstr):
    h = hexstr[2:] if hexstr.startswith("0x") else hexstr
    data = bytes.fromhex(h)
    records, trailing = parse_records(data)

    cats = set()
    if len(records) > 1:
        cats.add("extra_records")
    if trailing:
        cats.add("trailing_bytes")

    any_record_version_bad = False
    any_record_length_bad = False
    any_hs_length_bad = False
    any_ch_version_bad = False
    saw_clean_single_client_hello = False

    for r in records:
        if r["version"] not in KNOWN_VERSIONS:
            any_record_version_bad = True
        if r["overrun"]:
            any_record_length_bad = True
        if r["type"] == 0x16 and len(r["payload"]) >= 4:  # handshake record
            hs_type = r["payload"][0]
            hs_length = int.from_bytes(r["payload"][1:4], "big")
            hs_payload = r["payload"][4:]
            if hs_length != len(hs_payload):
                any_hs_length_bad = True
            if hs_type == 0x01 and len(hs_payload) >= 2:  # client_hello
                ch_version = hs_payload[0:2]
                if ch_version not in KNOWN_VERSIONS:
                    any_ch_version_bad = True
                if (r["version"] in KNOWN_VERSIONS and not r["overrun"]
                        and hs_length == len(hs_payload) and ch_version in KNOWN_VERSIONS
                        and len(records) == 1 and not trailing):
                    saw_clean_single_client_hello = True

    if any_record_version_bad:
        cats.add("record_version")
    if any_record_length_bad:
        cats.add("record_length")
    if any_hs_length_bad:
        cats.add("handshake_length")
    if any_ch_version_bad:
        cats.add("clienthello_version")

    if not cats and saw_clean_single_client_hello:
        cats.add("value_only")
    elif not cats:
        # single record, framing checks all passed, but never reached a
        # client_hello to positively confirm cleanliness (e.g. non-handshake
        # record type) -- still counts as value-only/no structural violation
        cats.add("value_only")

    return cats, records, trailing


if __name__ == "__main__":
    lines = [l.strip() for l in open("high_discriminatory_probe_messages.txt") if l.strip()]
    from collections import Counter
    cat_counts = Counter()
    per_probe = []
    for i, hexstr in enumerate(lines, 1):
        cats, records, trailing = classify(hexstr)
        per_probe.append((i, cats, len(records), len(trailing)))
        for c in cats:
            cat_counts[c] += 1
        print(f"probe {i:2d}: n_records={len(records)} trailing={len(trailing):3d}B  cats={sorted(cats)}")

    print("\n=== category totals (probe may count in several) ===")
    for c, n in cat_counts.most_common():
        print(f"  {c:20s} {n}")
    print(f"\ntotal probes: {len(lines)}")
    print(f"sum of category counts: {sum(cat_counts.values())}")
    avg_cats = sum(len(c) for _, c, _, _ in per_probe) / len(per_probe)
    print(f"mean categories/probe: {avg_cats:.2f}")
