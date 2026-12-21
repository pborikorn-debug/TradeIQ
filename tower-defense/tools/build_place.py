#!/usr/bin/env python3
"""Builds build/TowerDefense.rbxlx (a place file Roblox Studio opens directly) and
sourcemap.json (for luau-lsp) from default.project.json, following Rojo's file rules.
No external dependencies."""
import json, os, sys
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = json.load(open(os.path.join(ROOT, "default.project.json")))
_ref = [0]


def ref():
    _ref[0] += 1
    return "RBX%08d" % _ref[0]


def node(name, cls, source=None, path=None, props=None):
    return {"name": name, "className": cls, "source": source, "filePaths": [path] if path else [],
            "children": [], "props": props or {}}


def script_kind(fname):
    for suffix, cls in ((".server.luau", "Script"), (".client.luau", "LocalScript"), (".luau", "ModuleScript")):
        if fname.endswith(suffix):
            return fname[: -len(suffix)], cls
    return None, None


def from_path(name, rel):
    full = os.path.join(ROOT, rel)
    if os.path.isfile(full):
        _, cls = script_kind(os.path.basename(full))
        return node(name, cls, open(full, encoding="utf-8").read(), rel)
    entries = sorted(os.listdir(full))
    me = node(name, "Folder")
    for e in entries:
        base, cls = script_kind(e)
        if base == "init":
            me = node(name, cls, open(os.path.join(full, e), encoding="utf-8").read(), os.path.join(rel, e))
    for e in entries:
        p = os.path.join(full, e)
        if os.path.isdir(p):
            me["children"].append(from_path(e, os.path.join(rel, e)))
        else:
            base, cls = script_kind(e)
            if cls and base != "init":
                me["children"].append(node(base, cls, open(p, encoding="utf-8").read(), os.path.join(rel, e)))
    return me


def from_tree(name, spec):
    if "$path" in spec:
        n = from_path(name, spec["$path"])
    else:
        n = node(name, spec.get("$className", name))
    n["props"].update(spec.get("$properties", {}))
    for k, v in spec.items():
        if not k.startswith("$"):
            n["children"].append(from_tree(k, v))
    return n


def cdata(s):
    return "<![CDATA[" + s.replace("]]>", "]]]]><![CDATA[>") + "]]>"


def emit(n, out, depth=1):
    pad = "  " * depth
    out.append('%s<Item class="%s" referent="%s">' % (pad, n["className"], ref()))
    out.append(pad + "  <Properties>")
    out.append('%s    <string name="Name">%s</string>' % (pad, escape(n["name"])))
    for k, v in n["props"].items():
        if isinstance(v, bool):
            out.append('%s    <bool name="%s">%s</bool>' % (pad, k, "true" if v else "false"))
        elif isinstance(v, (int, float)):
            out.append('%s    <float name="%s">%s</float>' % (pad, k, v))
        else:
            out.append('%s    <string name="%s">%s</string>' % (pad, k, escape(str(v))))
    if n["source"] is not None:
        out.append('%s    <ProtectedString name="Source">%s</ProtectedString>' % (pad, cdata(n["source"])))
    out.append(pad + "  </Properties>")
    for c in n["children"]:
        emit(c, out, depth + 1)
    out.append(pad + "</Item>")


def sourcemap(n):
    d = {"name": n["name"], "className": n["className"]}
    if n["filePaths"]:
        d["filePaths"] = n["filePaths"]
    if n["children"]:
        d["children"] = [sourcemap(c) for c in n["children"]]
    return d


def count(n):
    return (1 if n["source"] is not None else 0) + sum(count(c) for c in n["children"])


def main():
    tree = from_tree(PROJECT["name"], PROJECT["tree"])
    out = ['<roblox xmlns:xmime="http://www.w3.org/2005/05/xmlmime" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
           'xsi:noNamespaceSchemaLocation="http://www.roblox.com/roblox.xsd" version="4">']
    for service in tree["children"]:
        emit(service, out)
    out.append("</roblox>")
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    target = os.path.join(ROOT, "build", PROJECT["name"] + ".rbxlx")
    open(target, "w", encoding="utf-8").write("\n".join(out) + "\n")
    json.dump(sourcemap(tree), open(os.path.join(ROOT, "sourcemap.json"), "w"), indent=1)
    print("wrote %s (%d scripts, %.0f KB)" % (os.path.relpath(target, ROOT), count(tree), os.path.getsize(target) / 1024))


if __name__ == "__main__":
    main()
