from pathlib import Path

from knowgraph.application.service import CommandProcessingService
from knowgraph.infrastructure.translator import DescriptionTranslator


def test_description_translator_translates_tail_description():
    text = (
        "display the last part of a file\n\n"
        "The tail utility displays the contents of file or, by default, its standard input, "
        "to the standard output. The display begins at a byte, line or 512-byte block location "
        "in the input. Numbers having a leading plus ('+') sign are relative to the beginning of "
        "the input, for example, \"-c +2\" starts the display at the second byte of the input. "
        "Numbers having a leading minus ('-') sign or no explicit sign are relative to the end of "
        "the input, for example, \"-n 2\" displays the last two lines of the input. The default "
        "starting location is \"-n 10\", or the last 10 lines of the input."
    )

    translated = DescriptionTranslator().translate(text)

    assert "显示文件的末尾部分" in translated
    assert "`tail` 命令" in translated
    assert "`-n 10`" in translated


def test_service_persists_bilingual_description_metadata(tmp_path: Path):
    service = CommandProcessingService(db_path=str(tmp_path / "knowgraph.db"))
    source_path = tmp_path / "tail.c"
    source_path.write_text("int main(void) { return 0; }\n", encoding="utf-8")

    man_content = """
NAME
     tail - display the last part of a file

DESCRIPTION
     The tail utility displays the contents of file or, by default, its standard input, to the standard output.
    """

    document = service.ingest_source_file(str(source_path), man_content=man_content)

    assert document.command.metadata["description_original"].startswith("display the last part of a file")
    assert "显示文件的末尾部分" in document.command.metadata["description_zh"]
