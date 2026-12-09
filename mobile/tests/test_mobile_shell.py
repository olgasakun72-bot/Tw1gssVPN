"""Guards the phone build: the capsule, the bundled catalogue and no PC files."""
import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ANDROID = ROOT / 'mobile/android/app/src/main'


class PhoneShellTests(unittest.TestCase):
    def test_capsule_has_region_time_and_speed(self):
        """The three cells of the desktop capsule must exist on the phone."""
        java = (ANDROID / 'java/com/tw1gss/mobile/MainActivity.java').read_text(encoding='utf-8')
        for identifier in ('capsule_region', 'capsule_time', 'capsule_speed'):
            self.assertIn(identifier, java)
            self.assertIn(identifier, (ANDROID / 'res/values/ids.xml').read_text(encoding='utf-8'))
        strings = ET.parse(ANDROID / 'res/values/strings.xml').getroot()
        keys = {item.attrib['name'] for item in strings.findall('string')}
        for key in ('cell_region', 'cell_time', 'cell_speed'):
            self.assertIn(key, keys)
        swift = (ROOT / 'mobile/ios/Tw1gss/Tw1gssMobileApp.swift').read_text(encoding='utf-8')
        for key in ('cell_region', 'cell_time', 'cell_speed'):
            self.assertIn(key, swift)

    def test_four_screens_exist_on_both_platforms(self):
        java = (ANDROID / 'java/com/tw1gss/mobile/MainActivity.java').read_text(encoding='utf-8')
        for page in ('home', 'servers', 'settings', 'help'):
            self.assertIn('"%s"' % page, java)
        swift = (ROOT / 'mobile/ios/Tw1gss/Tw1gssMobileApp.swift').read_text(encoding='utf-8')
        for label in ('tab_home', 'tab_servers', 'tab_settings', 'tab_help'):
            self.assertIn(label, swift)

    def test_catalogue_ships_with_the_app(self):
        assets = json.loads((ANDROID / 'assets/servers.json').read_text(encoding='utf-8'))
        bundled = json.loads((ROOT / 'ui/servers.json').read_text(encoding='utf-8'))
        self.assertEqual(len(assets), len(bundled))
        self.assertGreaterEqual(len(assets), 50)
        self.assertEqual(len({row['country'] for row in assets}), len(assets))
        ios = ROOT / 'mobile/ios/Tw1gss/Resources/servers.json'
        self.assertEqual(json.loads(ios.read_text(encoding='utf-8')), assets)

    def test_chosen_relay_is_used(self):
        """A listed server must carry the traffic, not decorate the screen."""
        core = (ROOT / 'mobile/shared/tw_proxy.c').read_text(encoding='utf-8')
        self.assertIn('tw_proxy_start_ex', core)
        self.assertIn('open_via_upstream', core)
        java = (ANDROID / 'java/com/tw1gss/mobile/ProxyService.java').read_text(encoding='utf-8')
        self.assertIn('startWithRelay', java)
        swift = (ROOT / 'mobile/ios/Tw1gss/Tw1gssMobileApp.swift').read_text(encoding='utf-8')
        self.assertIn('tw_proxy_start_ex', swift)

    def test_launcher_icon_ships_on_both_platforms(self):
        """The TK mark is the app icon on every platform and every density."""
        res = ANDROID / 'res'
        manifest = (ANDROID / 'AndroidManifest.xml').read_text(encoding='utf-8')
        self.assertIn('android:icon="@mipmap/ic_launcher"', manifest)
        self.assertIn('android:roundIcon="@mipmap/ic_launcher_round"', manifest)
        for density in ('mdpi', 'hdpi', 'xhdpi', 'xxhdpi', 'xxxhdpi'):
            folder = res / ('mipmap-' + density)
            self.assertTrue((folder / 'ic_launcher.png').is_file(), density)
            self.assertTrue((folder / 'ic_launcher_round.png').is_file(), density)
        self.assertTrue((res / 'mipmap-anydpi-v26' / 'ic_launcher.xml').is_file())
        self.assertTrue((res / 'drawable' / 'ic_launcher_foreground.png').is_file())
        ios_icon = (ROOT / 'mobile/ios/Tw1gss/Assets.xcassets/AppIcon.appiconset/app-icon.png')
        self.assertTrue(ios_icon.is_file())
        self.assertTrue((ROOT / 'assets' / 'tw1gss.ico').is_file())
        self.assertTrue((ROOT / 'assets' / 'twigs.ico').is_file())
        self.assertTrue((ROOT / 'ui' / 'icon.svg').is_file())

    def test_pet_is_not_shipped_on_phones(self):
        java = (ANDROID / 'java/com/tw1gss/mobile/MainActivity.java').read_text(encoding='utf-8')
        self.assertNotIn('twigs', java.lower())
        self.assertNotIn('pet_', java)
        drawables = [path.name for path in (ANDROID / 'res/drawable').glob('twigs*')]
        self.assertEqual(drawables, [])

    def test_phone_release_is_mobile_only(self):
        workflow = (ROOT / '.github/workflows/mobile-release.yml').read_text(encoding='utf-8')
        self.assertIn('[publish-mobile]', workflow)
        self.assertIn('-mobile', workflow)
        self.assertNotIn('Tw1gss-Setup', workflow)
        self.assertNotIn('Tw1gssDPI', workflow)
        desktop = (ROOT / '.github/workflows/versioned-release.yml').read_text(encoding='utf-8')
        self.assertNotIn('[publish-mobile]', desktop.split('jobs:', 1)[1].split('\n', 3)[0])
        readme = (ROOT / 'mobile/README.md').read_text(encoding='utf-8')
        self.assertIn('только телефонные', readme)


if __name__ == '__main__':
    unittest.main()
