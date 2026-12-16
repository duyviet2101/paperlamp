import unittest
from unittest.mock import patch

from easyread import sources

PAGE = """Dataset link: https://doi.org/10.5281/zenodo.1
9375963
Disaster recovery modeling using generative
agents
https://doi.org/10.1016/j.ijdrr.2026.1
"""
PAPERS = {
    "DOI:10.5281/zenodo.1": {"title": "Children and kindergarten education", "authors": [{"name": "Wrong"}], "year": 2025},
    "DOI:10.1016/j.ijdrr.2026.1": {"title": "Disaster recovery modeling using generative agents",
                                   "authors": [{"name": "Right"}], "year": 2026},
}


class EnrichTest(unittest.TestCase):
    def enrich(self, title):
        with patch("easyread.sources.s2_lookup", side_effect=PAPERS.get):
            return sources.enrich(PAGE, {"title_en": title, "source": "19 My file.pdf"})

    def test_skips_doi_of_another_work(self):
        self.assertEqual(self.enrich("19 My file")["authors"], "Right")

    def test_replaces_file_name_and_template_titles(self):
        for title in ("19 My file", "TF_Template_Word_Windows_2016"):
            self.assertEqual(self.enrich(title)["title_en"], "Disaster recovery modeling using generative agents")

    def test_keeps_title_printed_on_the_page(self):
        self.assertNotIn("title_en", self.enrich("Disaster Recovery Modeling Using Generative Agents"))


if __name__ == "__main__":
    unittest.main()
