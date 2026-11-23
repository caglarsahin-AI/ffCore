"""16-2: the Jira tool sample (`openapi/jira.yaml`) is a generator output like every other
sample file, so the committed tree stays byte-for-byte what `generate.py` writes (13a-8)."""

import re
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import generate  # noqa: E402


class Test162JiraSample(unittest.TestCase):
    def test_16_2_jira_sample_is_generated(self):
        with tempfile.TemporaryDirectory() as tmp:
            generate.main(["--seed", "13", "--out", tmp, "--only", "openapi"])
            path = Path(tmp) / "openapi" / "jira.yaml"
            self.assertTrue(path.is_file(), "the openapi generator must write openapi/jira.yaml")
            text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith('openapi: "3.0.3"\n'))
        ops = re.findall(r"^\s+operationId: (\S+)$", text, re.M)
        self.assertEqual(sorted(ops), ["addComment", "createIssue", "getIssue", "searchIssues"])
        # two reads, two writes (the writes are published with approval in 05)
        methods = re.findall(r"^    (get|post|put|delete):$", text, re.M)
        self.assertEqual(sorted(methods), ["get", "get", "post", "post"])
        self.assertNotRegex(text, r"https://|atlassian\.net")  # synthetic: no real Jira address


if __name__ == "__main__":
    unittest.main()
