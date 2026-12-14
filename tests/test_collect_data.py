"""2026-10-30 위키백과 수집본에서 고른 사례로 수집·해석 함수를 네트워크 없이 검사한다."""
import csv
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import collect_data as collect


class ExtractionTests(unittest.TestCase):
    def test_activity_intervals(self):
        cases = {
            "2014–15": [(2014, 2015)],
            "{{hlist|2011|2015–2019}}": [(2011, 2011), (2015, 2019)],
            "{{hlist|2020|2025–present}}": [(2020, 2020), (2025, None)],
            "1994–2018; 2024": [(1994, 2018), (2024, 2024)],
            "1994–2005 (occasional reunions up to present)": [(1994, 2005)],
            "{{Start date|df=yes|2012}}–{{End date|2019}}": [(2012, 2019)],
            "2010–unclear, 2015–present": [],
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(collect.parse_activity_spans(value), expected)

    def test_infobox_stops_at_its_own_closing_braces(self):
        text = ("{{Infobox musical artist\n| label = {{flatlist|\n* [[A|Alpha]]\n* Beta\n}}\n"
                "| past_members =\n* One\n* Two}}\n\nBiography\n{{Infobox album|name=Elsewhere}}")
        fields = collect.musical_infobox(text)
        self.assertEqual(collect.clean_wikilinks(fields["label"]), "Alpha | Beta")
        self.assertEqual(collect.count_members(fields["past_members"]), 2)
        self.assertNotIn("name", fields)
        self.assertIsNone(collect.count_members("see [[#Members|Members]]"))
        self.assertEqual(collect.count_members("[[Kangta]], [[Vanness Wu]]"), 2)
        self.assertIsNone(collect.musical_infobox("{{Infobox television|genre=Reality}}"))

    def test_lead_paragraph_name_and_first_sentence(self):
        page = ("{{Short description|South Korean girl group}}\n"
                "{{Infobox musical artist\n| name = Lovelyz\n| years_active = {{hlist|2014–2021|2024–2025}}\n}}\n\n"
                "'''Lovelyz''' ({{Korean|러블리즈}}) is a South Korean [[girl group]] formed in 2014 by "
                "[[Woollim Entertainment]].<ref>source</ref> The group consists of eight members.\n\n"
                "==History==\n'''Other''' ({{Korean|hangul=다른이름}}) appears after the lead.")
        self.assertEqual(collect.hangul_name(page), "러블리즈")
        self.assertEqual(collect.lead_sentence(page),
                         "Lovelyz is a South Korean girl group formed in 2014 by Woollim Entertainment.")
        cases = {
            "'''A''' ({{Korean|hangul=에이|rr=Ei}}) is a band.": "에이",
            "'''B''' ({{Korean/auto|hangul=^비 그룹}}) is a band.": "비 그룹",       # ^는 로마자 대문자 표시
            "'''C''' ({{lang-ko|씨}}) is a band.": "씨",
            "'''D''' ({{langx|ko|디}}; stylized in all caps) is a band.": "디",
            "'''E''' (Korean: 이{{efn|note}}) is a band.": "이",
            "'''F''' ({{lang|ja|エフ}}) is a band.": None,
            "'''G''' is a band.\n==Name==\n{{Korean|hangul=지}}": None,                # 소개 문단 밖의 표기
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(collect.hangul_name(text), expected)
        # 약어의 마침표는 문장 끝이 아니고, 지운 틀이 남긴 "(; "는 정리한다.
        abbreviated = ("'''S.E.S.''' ({{Korean|에스이에스}}; acronym for Sea, Eugene, Shoo) were a trio. "
                       "They debuted in 1997.")
        self.assertEqual(collect.lead_sentence(abbreviated),
                         "S.E.S. (acronym for Sea, Eugene, Shoo) were a trio.")
        self.assertIsNone(collect.lead_sentence("{{Infobox musical artist|name=Only a box}}"))

    def test_hangul_name_prefers_group_over_members_and_aliases(self):
        cases = {
            ("{{Infobox musical artist|name=UN|current_members=Choi ({{lang|ko|최정원}})}}\n"
             "'''UN''' was a South Korean musical group."): None,
            ("{{Infobox musical artist|alias=JBJ{{efn-ua|{{korean|정말 바람직한 조합}}}}}}\n"
             "'''JBJ''' ({{korean|제이비제이}}) was a boy band."): "제이비제이",
            ("{{Infobox Chinese|hangul=초신성}}\n"
             "'''Supernova''' ({{Korean|hangul=슈퍼노바}}) is a boy band."): "슈퍼노바",
            "{{Infobox Korean name|hangul=퓨리티}}\n'''Puretty''' was a girl group.": "퓨리티",
            "'''Two Two''' (투투) was a group.": "투투",
            "'''&Team''' ({{CJKV|j=エンティーム|k=앤팀}}) is a boy band.": "앤팀",
            "{{Nihongo|'''Nexz'''|ネクスジ|lead=yes|{{Korean|넥스지}}}} is a band.": "넥스지",
            "'''Mind U''' ({{Korean|마인드유}}, formerly '''Acourve''' (어쿠루브)) is a duo.": "마인드유",
            "'''A''' is a band.\n\nTheir first song was {{Korean|노래}}.": None,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(collect.hangul_name(text), expected)

    def test_spinoff_parents_keep_link_targets(self):
        self.assertEqual(collect.link_targets("[[Girls' Generation]]"), "Girls' Generation")
        self.assertEqual(collect.link_targets("{{hlist|[[Exo (group)|Exo]]|[[SM Town#Units|SM Town]]}}"),
                         "Exo (group) | SM Town")
        self.assertEqual(collect.link_targets("Produce 101"), "Produce 101")
        self.assertIsNone(collect.link_targets(None))
        data = {"title": "Example-TTS", "pageid": 7, "categories": [], "wikitext": {"*": (
            "{{Infobox musical artist\n| years_active = 2012–present\n"
            "| spinoff_of = [[Example (group)|Example]]\n}}\n"
            "'''Example-TTS''' ({{Korean|예시-태티서}}) is the first sub-unit of Example.")}}
        row = collect.parse_group_page("Example-TTS", data)
        self.assertEqual(row["spinoff_of"], "Example (group)")
        self.assertEqual(row["hangul_name"], "예시-태티서")
        self.assertEqual(row["lead_sentence"], "Example-TTS is the first sub-unit of Example.")

    def test_category_names_and_list_sections(self):
        cats = [{"*": "Musical groups disestablished in 2012"}]
        self.assertIsNone(collect.parse_categories(cats)["cat_established"])
        cats.append({"*": "Musical groups established in 2005"})
        self.assertEqual(collect.parse_categories(cats)["cat_established"], 2005)
        listing = "== 2005 ==\n* [[Example]]\n==See also==\n* [[Music awards]]"
        self.assertEqual(collect.parse_list_page(listing), [(2005, "Example")])


class CollectionTests(unittest.TestCase):
    def test_blank_error_message_is_not_a_success(self):
        for message in ("", "   "):
            with self.subTest(message=message):
                row = collect.parse_group_page("Example", {"error": message})
                self.assertEqual(row["fetch_error"], "unknown error")

    def test_atomic_write_preserves_existing_permissions(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "groups_raw.csv"
            target.write_text("old")
            target.chmod(0o640)
            collect.write_atomic(target, "new")
            self.assertEqual(target.read_text(), "new")
            self.assertEqual(target.stat().st_mode & 0o777, 0o640)

    def test_continuation_and_title_redirects(self):
        responses = []
        for index in range(7):
            page = {"title": "Example", "categories": [{"title": f"Category:Tag {index}"}]}
            query = {"pages": {"42": page}}
            if index == 0:
                page["revisions"] = [{"slots": {"main": {"*": "article"}}}]
                query["normalized"] = [{"from": "old_name", "to": "Old name"}]
                query["redirects"] = [{"from": "Old name", "to": "Example"}]
            result = {"query": query}
            if index < 6:
                result["continue"] = {"clcontinue": str(index + 1)}
            responses.append(result)
        with patch.object(collect, "api_request", side_effect=responses) as request:
            data = collect.api_query_batch(["old_name"])["old_name"]
        self.assertEqual(request.call_count, 7)
        self.assertEqual(data["wikitext"]["*"], "article")
        self.assertEqual(len(data["categories"]), 7)

    def test_failed_run_and_sample_preserve_snapshot(self):
        with TemporaryDirectory() as tmp:
            raw = Path(tmp)
            archive = raw / "pages"
            archive.mkdir()
            snapshot = raw / "groups_raw.csv"
            snapshot.write_text("original")
            (raw / "List.wikitext").write_text("== 2005 ==\n* [[Example]]")
            with (patch.object(collect, "RAW_DIR", raw),
                  patch.object(collect, "PAGE_CACHE", archive),
                  patch.object(collect, "LIST_PAGES", ["List"]),
                  patch.object(collect, "api_query_batch", side_effect=RuntimeError("temporary")) as query,
                  redirect_stdout(io.StringIO())):      # 수집기의 진행 메시지는 검사 대상이 아니다
                with self.assertRaisesRegex(RuntimeError, "캐시"):
                    collect.main(None, offline=True)
                query.assert_not_called()
                with self.assertRaisesRegex(RuntimeError, "temporary"):
                    collect.main(None)
                self.assertFalse((archive / "Example.json").exists())
                (archive / "Example.json").write_text(json.dumps({
                    "pageid": 42, "title": "Example", "wikitext": {"*": (
                        "{{Infobox musical artist\n|years_active=2005–present}}")},
                }))
                collect.main(1, offline=True)
            self.assertEqual(snapshot.read_text(), "original")
            self.assertFalse((raw / "group_list.csv").exists())
            with (raw / "groups_sample.csv").open(encoding="utf-8") as sample:
                row, = csv.DictReader(sample)
            self.assertEqual(row["title"], "Example")
            self.assertEqual(row["fetch_error"], "")


if __name__ == "__main__":
    unittest.main()
