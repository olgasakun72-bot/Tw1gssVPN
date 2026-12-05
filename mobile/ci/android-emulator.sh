#!/usr/bin/env bash
set -e
if ! bash ../ci/run_with_annotations.sh gradle --no-daemon :app:connectedDebugAndroidTest; then
  python3 - <<'PY'
import glob
import xml.etree.ElementTree as ET
for path in glob.glob('app/build/outputs/androidTest-results/connected/**/*.xml', recursive=True):
    try:
        root = ET.parse(path).getroot()
        for item in root.iter('failure'):
            message = (item.get('message', '') + '\n' + (item.text or ''))[-8000:]
            for line in message.splitlines()[-30:]:
                print('::error::' + line.replace('%', '%25'))
    except (OSError, ET.ParseError):
        pass
PY
  exit 1
fi
bash ../ci/run_with_annotations.sh adb install -r app/build/outputs/apk/debug/app-debug.apk
bash ../ci/run_with_annotations.sh adb shell am start -n com.tw1gss.mobile/.MainActivity
