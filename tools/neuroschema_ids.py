#!/usr/bin/env python3
"""Check, suggest and record the records' NeuroSchema ids.

A record of something NeuroSchema's ecosystem graph also shows carries that
node's id, as docs/metadata-curation.md ("An id in NeuroSchema") describes:

    identifiers:
    - creator: xyzrins:projects/neuroschema
      notation: neuroschema:bids
      schema_type: dlthings:Identifier

The ids are read from NeuroSchema's published listing,
https://neuroschema.org/ecosystem.json: every node of the graph, the
catalog's entries (data/catalog.json in sensein/neuroschema) and the
archives, formats and vocabularies that only the graph has.  A saved copy
can be given instead of the URL; so can catalog.json, which then fails the
ids that only the graph has.

Reports, in order:
  1. each recorded id, and whether the listing has it
  2. records without an id whose homepage or name a node of the listing
     shares: candidates to read, not to copy -- a shared name is not yet
     the same thing

With --add it first writes the id into each record named, then reports:

    tools/neuroschema_ids.py --add XYZProject/bids XYZInstrument/foo=bar

`XYZProject/bids` gives that record the id `bids`, its own name; `=bar`
names another.  Refused, and then nothing is written: an id the listing
lacks, a record that is not there or that carries a different id, and an id
another record has or is being given.  A record that has the id already is
left alone, so the command can be rerun.  The identifier goes in among the
record's sorted keys and the rest of the file is left as it was.  Which
records to name is the curation decision; run it under `datalad run`, so
the commit says what was asked for.

Recorded ids are looked for in every class; candidates only among projects
and instruments.  An identifier counts as a NeuroSchema id when its notation
starts with `neuroschema:` or its `creator` is the NeuroSchema project, so
that one written as a URL, or misspelt, fails instead of going unseen.

Exit status is non-zero when an --add is refused; when a recorded id is
malformed, repeated, lacks its `creator`, or is not in the listing; or when
the listing cannot be read.
"""
import argparse
import json
import pathlib
import re
import sys
import urllib.request

try:
    import yaml
except ImportError:
    sys.exit("PyYAML is required: pip install pyyaml")

HERE = pathlib.Path(__file__).resolve().parent.parent
RECORDS = HERE / "metadata/records"
LISTING = "https://neuroschema.org/ecosystem.json"
PREFIX = "neuroschema:"
CREATOR = "xyzrins:projects/neuroschema"
# the classes whose records can be a standard, an archive or a format:
# where candidates are looked for
CANDIDATES = ("XYZProject", "XYZInstrument")
NOTATION = re.compile(r"^neuroschema:[a-z0-9][a-z0-9-]*$")
# an --add argument, less its =ID: a record of this store and nothing else
SPEC = re.compile(r"^XYZ\w+/[\w.-]+$")


def read_listing(source):
    """{id: node} from ecosystem.json, catalog.json or data/catalog.json."""
    if re.match(r"^https?://", source):
        req = urllib.request.Request(source, headers={"User-Agent": "neuroschema-ids"})
        with urllib.request.urlopen(req, timeout=60) as r:
            doc = json.load(r)
    else:
        doc = json.loads(pathlib.Path(source).read_text())
    if isinstance(doc, dict):
        nodes = doc.get("nodes") or doc.get("entries")
    else:
        nodes = doc
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("no `nodes`, no `entries` and not a list of entries")
    return {n["id"]: n for n in nodes}


def recorded(doc):
    """The record's `neuroschema:` identifiers, as written."""
    return [i for i in doc.get("identifiers") or []
            if isinstance(i, dict)
            and (str(i.get("notation", "")).startswith(PREFIX)
                 or i.get("creator") == CREATOR)]


def add(spec, listing):
    """(file, new text, id) for one --add argument, or raise ValueError."""
    where, _, node = spec.partition("=")
    if not SPEC.match(where):
        raise ValueError(f"{spec}: not CLASS/RECORD[=ID], as XYZProject/bids")
    f = RECORDS / (where + ".yaml")
    node = node or f.stem
    if not f.is_file():
        raise ValueError(f"{spec}: no record {f.relative_to(HERE)}")
    if not NOTATION.match(PREFIX + node) or node not in listing:
        raise ValueError(f"{spec}: {PREFIX}{node} is not in the listing")
    text = f.read_text()
    doc = yaml.safe_load(text) or {}
    has = [i.get("notation") for i in recorded(doc)]
    if has == [PREFIX + node]:
        return f, text, node    # as asked already: a rerun changes nothing
    if has:
        raise ValueError(f"{spec}: already carries {has[0]}")
    for other in sorted(RECORDS.glob("XYZ*/*.yaml")):
        theirs = yaml.safe_load(other.read_text())
        if isinstance(theirs, dict) and any(
                i.get("notation") == PREFIX + node for i in recorded(theirs)):
            raise ValueError(f"{spec}: {PREFIX}{node} is already on "
                             f"{other.relative_to(HERE)}")
    entry = [f"- creator: {CREATOR}\n", f"  notation: {PREFIX}{node}\n",
             "  schema_type: dlthings:Identifier\n"]
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    keys = [(i, m.group(1)) for i, line in enumerate(lines)
            if (m := re.match(r"([A-Za-z_]+):", line))]
    at = next((i for i, k in keys if k == "identifiers"), None)
    if at is not None:
        # after the identifiers it has: the next top-level key, or the end
        end = next((i for i, _ in keys if i > at), len(lines))
        lines[end:end] = entry
    else:
        end = next((i for i, k in keys if k > "identifiers"), len(lines))
        lines[end:end] = ["identifiers:\n"] + entry
    new = "".join(lines)
    try:
        mine = recorded(yaml.safe_load(new))
    except yaml.YAMLError:      # `identifiers: []`, or a list written indented
        mine = []
    if len(mine) != 1 or mine[0].get("notation") != PREFIX + node:
        raise ValueError(f"{spec}: could not place the identifier in {f.name}")
    return f, new, node


def bare(url):
    return re.sub(r"^https?://(www\.)?", "", (url or "").strip().lower()).rstrip("/")


def names(doc, slug):
    found = {slug, doc.get("short_name"), doc.get("title"), doc.get("name"),
             doc.get("display_label")}
    found |= {a.get("value") for a in doc.get("attributes") or []
              if a.get("predicate") == "skos:altLabel"}
    return {str(n).lower() for n in found if n}


def homepages(doc):
    return {bare(a.get("value")) for a in doc.get("attributes") or []
            if a.get("predicate") == "foaf:homepage" and a.get("value")}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("listing", nargs="?", default=LISTING,
                    help="URL or file of ecosystem.json or catalog.json "
                         "(default: %(default)s)")
    ap.add_argument("--add", nargs="+", metavar="CLASS/RECORD[=ID]", default=[],
                    help="give these records their id (the record's own name "
                         "unless =ID), then report")
    a = ap.parse_args()
    try:
        listing = read_listing(a.listing)
    # a URL or a file (OSError), JSON (ValueError) or its shape: all one answer
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"cannot read the listing {a.listing}: {exc}", file=sys.stderr)
        return 2
    try:
        # all of them or none: a refused one leaves the store as it was
        todo = [add(spec, listing) for spec in a.add]
        # each is checked against the store; here against one another
        for what, seen in (("record", [str(f.relative_to(RECORDS)) for f, _, _ in todo]),
                           ("id", [node for _, _, node in todo])):
            twice = sorted({x for x in seen if seen.count(x) > 1})
            if twice:
                raise ValueError(f"{what} named twice: {', '.join(twice)}")
        for f, new, _ in todo:
            f.write_text(new)
    except ValueError as exc:
        print(f"FAIL --add {exc}; nothing written", file=sys.stderr)
        return 1

    failures, claimed, candidates = [], {}, []
    for cls_dir in sorted(RECORDS.glob("XYZ*")):
        for f in sorted(cls_dir.glob("*.yaml")):
            doc = yaml.safe_load(f.read_text()) or {}
            if not isinstance(doc, dict):
                continue
            where = f.relative_to(HERE)
            mine = recorded(doc)
            if len(mine) > 1:
                failures.append(f"{where}: more than one {PREFIX} identifier")
            for ident in mine:
                notation = str(ident.get("notation", ""))
                node = notation[len(PREFIX):]
                if not NOTATION.match(notation):
                    failures.append(f"{where}: {notation!r} is not {PREFIX}<id>")
                elif node not in listing:
                    failures.append(f"{where}: {notation} is not in the listing")
                else:
                    kind = listing[node].get("layer") or listing[node].get("kind")
                    print(f"ok   {notation:28s} {where}  ({kind})")
                if ident.get("creator") != CREATOR:
                    failures.append(f"{where}: {notation} needs `creator: {CREATOR}`")
                if node in claimed:
                    failures.append(f"{where}: {notation} is also on {claimed[node]}")
                claimed.setdefault(node, where)
            if mine or cls_dir.name not in CANDIDATES:
                continue
            mine_names, mine_homes = names(doc, f.stem), homepages(doc)
            for node_id, node in listing.items():
                why = []
                if node_id in mine_names or {str(node.get(k, "")).lower() for k in
                                             ("label", "acronym", "name")} & mine_names:
                    why.append("name")
                if node.get("homepage") and bare(node["homepage"]) in mine_homes:
                    why.append("homepage")
                if why:
                    candidates.append((where, node_id, " and ".join(why)))

    if candidates:
        print("\nwithout an id, but sharing something with a node of the listing:")
        for where, node_id, why in candidates:
            taken = f"  (recorded on {claimed[node_id]})" if node_id in claimed else ""
            print(f"  {PREFIX}{node_id:24s} {where}  same {why}{taken}")
    for line in failures:
        print(f"FAIL {line}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
