"""Strict parser for RecoveryGuard's supported QNX SLM XML subset.

This is not a complete QNX SLM schema validator. Unsupported constructs
are rejected rather than silently omitted from a recovery analysis.
"""
import json
import re
import xml.etree.ElementTree as ET


class _NoDoctypeBuilder(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError("DOCTYPE, XML entities and external includes are not supported.")


class SLMParser:
    MAX_BYTES = 2 * 1024 * 1024
    NS = "{SLM}"
    REPAIR_POLICIES = {"default", "none", "stop", "restart"}
    DEPENDENCY_STATES = {"session", "stateless"}

    def __init__(self, file_path):
        self.file_path = file_path
        self.namespace = {"SLM": "SLM"}
        self.components = {}

    @staticmethod
    def _attributes(element, allowed, where):
        unexpected = set(element.attrib) - allowed
        if unexpected:
            raise ValueError(f"Unsupported attributes in {where}: {', '.join(sorted(unexpected))}")

    @staticmethod
    def _text(element, where):
        if len(element):
            raise ValueError(f"Nested XML is not supported in {where}.")
        value = (element.text or "").strip()
        if not value:
            raise ValueError(f"Missing text in {where}.")
        return value

    @staticmethod
    def _container_text(element, where):
        if (element.text or "").strip() or any((child.tail or "").strip() for child in element):
            raise ValueError(f"Unexpected text in {where}.")

    def parse(self):
        self.components = {}
        if hasattr(self.file_path, "read"):
            data = self.file_path.read(self.MAX_BYTES + 1)
        else:
            with open(self.file_path, "rb") as file:
                data = file.read(self.MAX_BYTES + 1)
        if isinstance(data, str):
            data = data.encode("utf-8")
        if len(data) > self.MAX_BYTES:
            raise ValueError("XML exceeds the 2 MiB analysis limit.")
        parser = ET.XMLParser(target=_NoDoctypeBuilder())
        try:
            root = ET.fromstring(data, parser=parser)
        except ET.ParseError as error:
            raise ValueError(f"Malformed XML: {error}") from error
        if root.tag != self.NS + "system":
            raise ValueError('Expected <SLM:system xmlns:SLM="SLM">.')
        self._attributes(root, set(), "system")
        self._container_text(root, "system")
        components = {}
        for component in root:
            if component.tag != self.NS + "component":
                raise ValueError(f"Unsupported system element: {component.tag}. Only direct components are supported.")
            self._attributes(component, {"name"}, "component")
            name = component.get("name", "").strip()
            if not name:
                raise ValueError("Component name is missing.")
            if name in components:
                raise ValueError(f"Duplicate component: {name}")
            self._container_text(component, name)
            command = None
            repair_policy = "unspecified"
            backoff = None
            dependencies = []
            seen = set()
            targets = set()
            for child in component:
                if child.tag not in {self.NS + k for k in ("command", "depend", "repair")}:
                    raise ValueError(f"Unsupported component element in {name}: {child.tag}.")
                field = child.tag[len(self.NS):]
                where = f"{name}/{field}"
                if field != "depend" and field in seen:
                    raise ValueError(f"Duplicate element: {where}")
                seen.add(field)
                value = self._text(child, where)
                if field == "command":
                    # Includes rejection of launch=critical and builtin commands.
                    self._attributes(child, set(), where)
                    command = value
                elif field == "repair":
                    self._attributes(child, {"backoff"}, where)
                    if value not in self.REPAIR_POLICIES:
                        raise ValueError(f"Invalid repair policy in {name}: {value}")
                    repair_policy = value
                    backoff = child.get("backoff")
                    if backoff is not None and not re.fullmatch(r"[0-9]+", backoff):
                        raise ValueError(f"Invalid backoff in {name}: expected non-negative integer seconds.")
                else:
                    self._attributes(child, {"state"}, where)
                    state = child.get("state")
                    if state is not None and state not in self.DEPENDENCY_STATES:
                        raise ValueError(f"Invalid dependency state in {name}: {state}")
                    if value in targets:
                        raise ValueError(f"Duplicate dependency: {value} -> {name}")
                    targets.add(value)
                    dependencies.append({"target": value, "state": state if state is not None else "unspecified"})
            if command is None:
                raise ValueError(f"Missing command: {name}")
            components[name] = {"name": name, "command": command, "repair_policy": repair_policy,
                                "backoff": backoff, "dependencies": dependencies}
        if not components:
            raise ValueError("No components found.")
        self.components = components
        return components


if __name__ == "__main__":
    components = SLMParser("examples/underwater_system.xml").parse()
    print(json.dumps(components, indent=4))
    print(f"\nTotal components: {len(components)}")
    print(f"Total dependencies: {sum(len(c['dependencies']) for c in components.values())}")
