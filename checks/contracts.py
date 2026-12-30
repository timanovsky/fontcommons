"""Self-contained Draft 2020-12 schemas for each JSON resource under v1."""
from __future__ import annotations

from checks.catalog import ROOT, read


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
    slug = {"type":"string","pattern":"^[a-z0-9][a-z0-9-]{0,63}$"}
    sha = {"type":"string","pattern":"^[a-f0-9]{64}$"}
    path = {"type":"string","pattern":"^specimens/[a-z0-9-]+/[a-z0-9-]+[.]png$"}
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
    record = obj(id=slug, rank=number, family=family, file=download, terms=license_rule, info=info)
    common = dict(schema={"const":1}, generated=number, expires=number, preview={"const":False},
                  engine=string, shaping=string, policy=sha, commit=string, registry_version=number,
                  samples=mapping(array(string,minItems=2,maxItems=2)))
    summary = dict(name=string, tag=string, count=number, verified=number, exemplar=nullable(path))
    ss = dict(**summary, key={"type":"string","pattern":f"^{script}$"}, standard=string, letters=string, numerals=string)
    ls = dict(**summary, key={"type":"string","pattern":f"^{language}$"}, text=string, repertoire=string,
              scripts=array({"type":"string","pattern":f"^{script}$"}))
    payloads = {
        "catalog":dict(families=array(record)), "family":dict(record=record),
        "scripts":dict(scripts=array(obj(**ss))), "languages":dict(languages=array(obj(**ls))),
        "script":dict(script=obj(**ss, families=array(obj(id=slug, open=boolean, **writing)))),
        "language":dict(language=obj(**ls, families=array(obj(id=slug, open=boolean, **evidence)))),
        "licenses":dict(licenses=mapping(license_rule)),
        "specimens":dict(specimens=array(obj(id=slug, open=boolean, font_hash=sha, text=string, image=path,
            kind={"enum":["script","language"]}, key=string, mode={"enum":["standard","letters","numerals","partial"]})))
    }
    return {name:{"$schema":"https://json-schema.org/draft/2020-12/schema",
                  "title":"FontCommons v1 "+name, **obj(**common, **fields)}
            for name,fields in payloads.items()}


def contract_name(resource: str) -> str:
    folder, sep, _ = resource.partition("/")
    if sep:
        return {"families":"family", "languages":"language", "scripts":"script"}[folder]
    return "catalog" if folder == "restricted" else folder
