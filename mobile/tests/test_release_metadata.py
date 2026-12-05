"""Keep preview version labels in sync across packaging configurations."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class ReleaseMetadataTests(unittest.TestCase):
    def test_mobile_versions_match_release_version(self):
        version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
        self.assertRegex(version, r'^\d+\.\d+\.\d+$')
        android = (ROOT / 'mobile/android/app/build.gradle').read_text(encoding='utf-8')
        ios = (ROOT / 'mobile/ios/project.yml').read_text(encoding='utf-8')
        self.assertIn("versionName '" + version + "-preview'", android)
        self.assertRegex(ios, r'(?m)^\s+MARKETING_VERSION: ' + re.escape(version) + r'$')


if __name__ == '__main__':
    unittest.main()
