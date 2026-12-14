from knowgraph.domain.models import Command, Parameter


class TldrParser:
    def parse(self, tldr_content: str) -> Command:
        lines = [line.rstrip() for line in tldr_content.splitlines()]
        lines = [line for line in lines if line.strip()]
        if not lines:
            return Command(name="", description="", usage="", source="tldr")

        header = lines[0].strip()
        if header.startswith("#"):
            header = header[1:].strip()

        parts = header.split(":", 1)
        name = parts[0].strip()
        description = parts[1].strip() if len(parts) > 1 else ""

        examples = []
        parameters = []

        for raw_line in lines[1:]:
            line = raw_line.strip()
            if line.startswith(">"):
                examples.append(line[1:].strip())
                continue

            if line.startswith("- --") or line.startswith("--") or line.startswith("- -"):
                normalized = line[1:].strip() if line.startswith("- ") else line
                param_parts = normalized.split(":", 1)
                if len(param_parts) == 2:
                    param_name = param_parts[0].strip()
                    param_desc = param_parts[1].strip()
                    parameters.append(
                        Parameter(
                            name=param_name,
                            description=param_desc,
                            is_required="required" in param_desc.lower(),
                        )
                    )
                    continue

            if line.startswith("-") and line.endswith(":"):
                continue

            if line and not line.startswith("-"):
                examples.append(line)

        return Command(
            name=name,
            description=description,
            usage="",
            parameters=parameters,
            examples=examples,
            source="tldr",
        )
