"""Self-contained Draft 2020-12 schemas for each JSON resource under v1."""
from __future__ import annotations

from checks.catalog import ROOT, read, id_pattern
from checks.revisions import FACTS


def obj(**properties: dict) -> dict:
    return dict(type="object", required=list(properties), properties=properties, additionalProperties=False)


def array(items: dict, **constraints: int) -> dict:
    return dict(type="array", items=items, **constraints)


def mapping(value: dict, pattern: str = ".+") -> dict:
    return dict(type="object", propertyNames={"pattern":pattern}, additionalProperties=value)


def nullable(value: dict) -> dict:
    return {"anyOf":[value, {"type":"null"}]}


def contracts() -> dict:
    string = {"type":"string"}
    number = {"type":"integer","minimum":0}
    boolean = {"type":"boolean"}
    slug = {"type":"string","pattern":"^"+id_pattern("f")+"$","maxLength":10}
    revision = {"type":"integer","minimum":1}
    sha = {"type":"string","pattern":"^[a-f0-9]{64}$"}
    path = {"type":"string","pattern":"^specimens/"+id_pattern("f")+"/[a-z0-9-]+[.]png$"}
    missing = array({"type":"string","pattern":"^U[+][0-9A-F]{4,6}$"})
    sample = obj(text=string, missing=missing, image=nullable(path))
    script = "[A-Z][a-z]{3}"
    language = "[a-z]{2,3}(-[a-z]+)?"
    modes = obj(standard=sample, letters=sample, numerals=sample)
    modes["properties"]["partial"] = sample
    writing = dict(letters=number, samples=modes)
    registry = read(ROOT/"schema/writing.json")
    review = registry["properties"]["reviews"]["items"]
    review["properties"]["reviewer"] = registry["$defs"]["text"]
    review["properties"]["language"] = registry["$defs"]["key"]
    evidence = dict(sample=sample, missing=missing, review=nullable(review),
                    level={"enum":["partial","sample-verified","orthography-verified","human-reviewed"]})
    point = dict(number, maximum=0x10ffff)
    info = obj(ranges=array(array(point,minItems=2,maxItems=2)), languages=mapping(string),
               scripts=array(string), characters=number, axes=mapping(array({"type":"number"},minItems=3,maxItems=3)),
               writing=mapping(obj(**writing),f"^{script}$"), orthographies=mapping(obj(**evidence),f"^{language}$"),
               version=nullable(string), style=string, embedded_name=nullable(string), copyright=string,
               size=number, font_hash=sha, fsType=number, checked=number, notice=sha, host=string, media=string,
               status={"const":200})
    family, download, license_rule = [read(ROOT/f"schema/{name}.json") for name in ("families","downloads","licenses")]
    download["properties"]["publisher"] = string
    download["required"].append("publisher")
    availability = {"enum":["verified", "unconfirmed", "warning"]}
    record = obj(id=slug, revision=revision, rank=number, availability=availability, family=family, file=download, terms=license_rule, info=info)
    common = dict(schema={"const":1}, generated=number, expires=nullable(number), preview={"const":False},
                  engine=string, shaping=string, policy=sha, commit=string, registry_version=number,
                  samples=mapping(array(string,minItems=2,maxItems=2)))
    summary = dict(name=string, tag=string, count=number, verified=number, exemplar=nullable(path))
    ss = dict(**summary, key={"type":"string","pattern":f"^{script}$"}, standard=string, letters=string, numerals=string)
    ls = dict(**summary, key={"type":"string","pattern":f"^{language}$"}, text=string, repertoire=string,
              scripts=array({"type":"string","pattern":f"^{script}$"}))
    listing = obj(id=slug, revision=revision, name=string, aliases=array(string), category=string,
                  availability=availability, last_verified=number,
                  style=string, license=string, open=boolean,
                  metadata={"type":"string","pattern":"^"+id_pattern("f")+"[.]json$"},
                  script_samples=array({"type":"string","pattern":f"^{script}$"}),
                  language_samples=array({"type":"string","pattern":f"^{language}$"}))
    payloads = {
        "index":dict(families=array(listing)),
        "google-fonts":dict(as_of=string, families=array(obj(id=slug, name=string,
                            status={"enum":[*availability["enum"],"withheld"]}, reason=nullable(string)))),
        "catalog":dict(families=array(record)), "family":dict(record=record),
        "scripts":dict(scripts=array(obj(**ss))), "languages":dict(languages=array(obj(**ls))),
        "script":dict(script=obj(**ss, families=array(obj(id=slug, open=boolean, **writing)))),
        "language":dict(language=obj(**ls, families=array(obj(id=slug, open=boolean, **evidence)))),
        "licenses":dict(licenses=mapping(license_rule)),
        "specimens":dict(specimens=array(obj(id=slug, open=boolean, font_hash=sha, text=string, image=path,
            kind={"enum":["script","language"]}, key=string, mode={"enum":["standard","letters","numerals","partial"]})))
    }
    docs = {name:obj(**common, **fields) for name, fields in payloads.items()}
    frozen_file = read(ROOT/"schema/downloads.json")
    frozen_file["properties"].pop("url")
    frozen_file["required"].remove("url")
    frozen_file["properties"]["publisher"] = string
    frozen_file["required"].append("publisher")
    # Historical assessments predate editorial review dates. Never rewrite them.
    archived_rule = dict(license_rule, required=[k for k in license_rule["required"]
                                               if k not in ("assessment", "reviewed_on")])
    docs["revision"] = obj(schema={"const":1}, id=slug, revision=revision, family=family,
                           file=frozen_file, terms=archived_rule,
                           info=obj(**{k:info["properties"][k] for k in FACTS}))
    docs["lookup"] = obj(schema={"const":1}, font_sha256=sha, matches=array(docs["revision"],minItems=1))
    docs["history"] = obj(schema={"const":1}, id=slug, current=nullable(revision),
                          revisions=array(revision, minItems=1))
    docs["family"] = {"oneOf":[docs["family"], obj(schema={"const":1},id=slug,status={"const":"unavailable"})]}
    return {name:{"$schema":"https://json-schema.org/draft/2020-12/schema",
                  "title":"FontCommons v1 "+name, **spec} for name, spec in docs.items()}


def contract_name(resource: str) -> str:
    folder, sep, _ = resource.partition("/")
    if folder == "font_sha256":
        return "lookup"
    if folder.startswith("f-"):
        return "history" if sep else "revision" if "@" in folder else "family"
    if sep:
        return {"languages":"language", "scripts":"script"}[folder]
    return "catalog" if folder == "restricted" else folder
