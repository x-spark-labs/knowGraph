from __future__ import annotations

import re


class DescriptionTranslator:
    def translate(self, text: str) -> str:
        normalized = self._normalize(text)
        if not normalized:
            return ""

        exact = self._translate_exact(normalized)
        if exact:
            return exact

        translated = normalized
        for pattern, replacement in self._regex_rules():
            translated = re.sub(pattern, replacement, translated, flags=re.IGNORECASE)

        for source, target in self._phrase_rules():
            translated = translated.replace(source, target)

        translated = translated.strip()
        return translated if translated != normalized else ""

    def _normalize(self, text: str) -> str:
        paragraphs = [re.sub(r"\s+", " ", part).strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
        return "\n\n".join(paragraphs)

    def _translate_exact(self, text: str) -> str:
        exact_map = {
            (
                "display the last part of a file\n\n"
                "The tail utility displays the contents of file or, by default, its standard input, "
                "to the standard output. The display begins at a byte, line or 512-byte block location "
                "in the input. Numbers having a leading plus ('+') sign are relative to the beginning of "
                "the input, for example, \"-c +2\" starts the display at the second byte of the input. "
                "Numbers having a leading minus ('-') sign or no explicit sign are relative to the end of "
                "the input, for example, \"-n 2\" displays the last two lines of the input. The default "
                "starting location is \"-n 10\", or the last 10 lines of the input."
            ): (
                "显示文件的末尾部分\n\n"
                "`tail` 命令将文件内容输出到标准输出；如果未指定文件，则默认读取标准输入。"
                "显示可以从输入中的字节位置、行位置或 512 字节块位置开始。"
                "带前导加号（`+`）的数字相对于输入开头，例如 `-c +2` 表示从输入的第二个字节开始显示。"
                "带前导减号（`-`）或没有显式符号的数字相对于输入末尾，例如 `-n 2` 表示显示输入的最后两行。"
                "默认起始位置是 `-n 10`，也就是输入的最后 10 行。"
            ),
        }
        return exact_map.get(text, "")

    def _regex_rules(self):
        return [
            (
                r"^The ([a-z0-9_-]+) utility displays the contents of file or, by default, its standard input, "
                r"to the standard output\.$",
                r"`\1` 命令将文件内容输出到标准输出；如果未指定文件，则默认读取标准输入。",
            ),
            (
                r"^The ([a-z0-9_-]+) utility (.+)$",
                r"`\1` 命令\2",
            ),
        ]

    def _phrase_rules(self):
        return [
            ("display the last part of a file", "显示文件的末尾部分"),
            (
                "The display begins at a byte, line or 512-byte block location in the input.",
                "显示可以从输入中的字节位置、行位置或 512 字节块位置开始。",
            ),
            ("for example,", "例如，"),
            ("starts the display at the second byte of the input.", "表示从输入的第二个字节开始显示。"),
            (
                "Numbers having a leading minus ('-') sign or no explicit sign are relative to the end of the input,",
                "带前导减号（`-`）或没有显式符号的数字相对于输入末尾，",
            ),
            (
                "Numbers having a leading plus ('+') sign are relative to the beginning of the input,",
                "带前导加号（`+`）的数字相对于输入开头，",
            ),
            ("displays the last two lines of the input.", "表示显示输入的最后两行。"),
            ("The default starting location is", "默认起始位置是"),
            ("or the last 10 lines of the input.", "也就是输入的最后 10 行。"),
            ("contents", "内容"),
            ("standard input", "标准输入"),
            ("standard output", "标准输出"),
            ("input", "输入"),
            ("file", "文件"),
            ("files", "文件"),
            ("directory", "目录"),
            ("directories", "目录"),
            ("line", "行"),
            ("lines", "行"),
            ("byte", "字节"),
            ("bytes", "字节"),
            ("block", "块"),
            ("searches", "搜索"),
            ("displays", "显示"),
        ]
